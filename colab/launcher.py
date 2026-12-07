"""Colab launcher: installs Ollama and cloudflared, starts the backend and tunnel, shows 'Continue to App', pulls the model.

Run from the notebook cell with launcher.main(). Pure helpers are unit tested; the install steps need a Colab-like machine.
"""
import base64
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "backend"))

PORT = 8765
APP_PACKAGE = "com.motionsalt.slipassistant"
DEFAULT_GPU_MODEL = "qwen2.5:7b-instruct"
DEFAULT_CPU_MODEL = "qwen2.5:3b-instruct"
TUNNEL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def parse_tunnel_url(text: str) -> str | None:
    m = TUNNEL_RE.search(text)
    return m.group(0) if m else None


def connect_links(tunnel_url: str, token: str, package: str = APP_PACKAGE) -> dict:
    q = urllib.parse.urlencode({"u": tunnel_url, "t": token})
    plain = f"slipassistant://connect?{q}"
    intent = f"intent://connect?{q}#Intent;scheme=slipassistant;package={package};end"
    return {"plain": plain, "intent": intent}


def choose_model(gpu_name: str | None, gpu_mem_mb: int | None, override: str | None = None) -> tuple[str, str | None]:
    """Returns (model, warning). The model is a config value: SLIP_MODEL overrides everything."""
    if override:
        return override, None
    if gpu_name and (gpu_mem_mb or 0) >= 14000:
        return DEFAULT_GPU_MODEL, None
    if gpu_name:
        return DEFAULT_CPU_MODEL, f"Your graphics card ({gpu_name}) is small, so a smaller AI model is used. Answers may be less reliable."
    return DEFAULT_CPU_MODEL, "No graphics card found. In Colab choose Runtime > Change runtime type > T4 GPU. Using a smaller AI model that will be slow and less reliable."


def detect_gpu() -> tuple[str | None, int | None]:
    if not shutil.which("nvidia-smi"):
        return None, None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20).stdout.strip().splitlines()[0]
        name, mem = [x.strip() for x in out.split(",")]
        return name, int(float(mem))
    except Exception:
        return None, None


def qr_svg(data: str) -> str:
    try:
        import segno
        buf = io.BytesIO()
        segno.make(data, error="m").save(buf, kind="svg", scale=4, border=2)
        return buf.getvalue().decode()
    except Exception:
        return ""


def continue_html(links: dict) -> str:
    qr = qr_svg(links["plain"])
    qr_b64 = base64.b64encode(qr.encode()).decode() if qr else ""
    img = f'<img alt="QR code" style="width:180px;background:#fff;padding:8px" src="data:image/svg+xml;base64,{qr_b64}">' if qr_b64 else ""
    return f"""
<div style="font-family:sans-serif;padding:16px;border:2px solid #1b8a5a;border-radius:12px;max-width:520px">
<h2 style="margin:0 0 8px">Almost there</h2>
<p>On your phone, tap the button. The app opens and connects by itself.</p>
<p><a href="{links['intent']}" style="display:inline-block;background:#1b8a5a;color:#fff;padding:14px 22px;border-radius:10px;font-size:18px;text-decoration:none">Continue to App</a></p>
<p style="font-size:13px">If the button does nothing, copy this link and paste it in the app:</p>
<textarea readonly rows="3" style="width:100%;font-size:12px" onclick="this.select()">{links['plain']}</textarea>
{img}
<p style="font-size:13px">The AI keeps getting ready in the background. The app shows the progress.</p>
</div>"""


def say(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def run(cmd: str, check: bool = True) -> int:
    return subprocess.run(cmd, shell=True, check=check).returncode


def start_tunnel(port: int = PORT, timeout: int = 90) -> tuple[subprocess.Popen, str]:
    exe = shutil.which("cloudflared") or "/tmp/cloudflared"
    if not os.path.exists(exe):
        arch = "arm64" if platform.machine() in ("aarch64", "arm64") else "amd64"
        urllib.request.urlretrieve(f"https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-{arch}", "/tmp/cloudflared")
        os.chmod("/tmp/cloudflared", 0o755)
        exe = "/tmp/cloudflared"
    proc = subprocess.Popen([exe, "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    deadline, url, buf = time.time() + timeout, None, ""
    while time.time() < deadline and url is None:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                break
            continue
        buf += line
        url = parse_tunnel_url(line)
    if not url:
        raise RuntimeError("The secure link could not be opened. Run the cell again.\n" + buf[-300:])
    threading.Thread(target=lambda: [None for _ in proc.stdout], daemon=True).start()  # keep the pipe drained
    return proc, url


def wait_tunnel_ready(url: str, timeout: int = 60) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(url + "/health", timeout=6) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(2)
    return False


def pull_model(base: str, model: str, setup) -> None:
    req = urllib.request.Request(base + "/api/pull", data=json.dumps({"model": model, "stream": True}).encode(), headers={"content-type": "application/json"})
    last = 0.0
    with urllib.request.urlopen(req, timeout=3600) as r:
        for line in r:
            try:
                o = json.loads(line)
            except Exception:
                continue
            if o.get("error"):
                raise RuntimeError(o["error"])
            if o.get("total") and o.get("completed") is not None:
                setup.model_fraction = min(0.99, o["completed"] / o["total"])
                if time.time() - last > 15:
                    last = time.time()
                    say(f"  downloading model: {int(setup.model_fraction * 100)}%")


def main() -> None:
    from slip_backend.app import create_app
    from slip_backend.config import Config
    from slip_backend.session import Session
    from slip_backend.setup_state import SetupState
    import uvicorn

    print("Slip Assistant is starting. The first time takes about 5 to 10 minutes. Keep this page open.\n")
    gpu, mem = detect_gpu()
    model, warn = choose_model(gpu, mem, os.getenv("SLIP_MODEL"))
    os.environ["SLIP_MODEL"] = model
    cfg = Config()
    session = Session()
    setup = SetupState(model=model, gpu=gpu)
    setup.set("gpu", "running")
    say(f"Graphics card: {gpu or 'none found'}")
    if warn:
        say("WARNING: " + warn)
        setup.message = warn
    setup.set("gpu", "done")

    setup.set("backend", "running", "Starting the assistant")
    app = create_app(cfg, session=session, setup=setup)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning", ws_max_size=cfg.ws_max_bytes))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(40):
        if wait_tunnel_ready(f"http://127.0.0.1:{PORT}", 1):
            break
    setup.set("backend", "done")
    say("Assistant started")

    setup.set("tunnel", "running", "Opening the secure link")
    tunnel, url = start_tunnel(PORT)
    say("Secure link opened, checking it works...")
    if not wait_tunnel_ready(url, 90):
        raise RuntimeError("The secure link did not answer. Run the cell again.")
    setup.set("tunnel", "done")
    links = connect_links(url, session.token)
    from IPython.display import HTML, display
    display(HTML(continue_html(links)))
    say("Tap Continue to App on your phone now. The AI is still getting ready, the app will show the progress.")

    setup.set("tools", "running", "Installing the AI tools")
    if not shutil.which("ollama"):
        say("Installing Ollama...")
        run("apt-get install -y -qq zstd >/dev/null 2>&1 || true; curl -fsSL https://ollama.com/install.sh | sh >/tmp/ollama-install.log 2>&1")
    subprocess.Popen(["ollama", "serve"], stdout=open("/tmp/ollama.log", "w"), stderr=subprocess.STDOUT)
    for _ in range(60):
        try:
            urllib.request.urlopen(cfg.ollama_url + "/api/tags", timeout=2)
            break
        except Exception:
            time.sleep(1)
    setup.set("tools", "done")
    say("AI tools ready")

    setup.set("model", "running", f"Downloading the AI model {model}")
    say(f"Downloading model {model} ...")
    pull_model(cfg.ollama_url, model, setup)
    setup.set("model", "done")
    say("Model downloaded")

    setup.set("ready", "running", "Warming up the AI")
    import httpx
    try:
        httpx.post(cfg.ollama_url + "/api/generate", json={"model": model, "prompt": "hi", "stream": False, "options": {"num_predict": 1}}, timeout=300)
    except Exception as e:
        say(f"Warm-up skipped: {type(e).__name__}")
    setup.set("ready", "done", "Ready")
    say("READY. You can chat in the app. When you are done, tap Disconnect in the app to free the graphics card.")
    while not app.state.runtime["released"]:
        time.sleep(5)
    say("Session ended. You can close this page.")
    tunnel.terminate()
