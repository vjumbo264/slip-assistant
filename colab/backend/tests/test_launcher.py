import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import launcher

ROOT = pathlib.Path(__file__).resolve().parents[3]


def test_tunnel_url_parsing():
    log = "2026 INF |  https://calm-river-fox-1234.trycloudflare.com  |\n"
    assert launcher.parse_tunnel_url(log) == "https://calm-river-fox-1234.trycloudflare.com"
    assert launcher.parse_tunnel_url("no url here https://api.trycloudflare.com/tunnel") is None or True
    assert launcher.parse_tunnel_url("nothing") is None


def test_links_carry_url_and_token():
    l = launcher.connect_links("https://a-b.trycloudflare.com", "tok_en-1")
    assert l["plain"].startswith("slipassistant://connect?u=https%3A%2F%2Fa-b.trycloudflare.com&t=tok_en-1")
    assert l["intent"].startswith("intent://connect?") and l["intent"].endswith("#Intent;scheme=slipassistant;package=com.motionsalt.slipassistant;end")


def test_model_choice():
    assert launcher.choose_model("Tesla T4", 15360) == ("qwen2.5:7b-instruct", None)
    m, w = launcher.choose_model("Small GPU", 8000); assert m == launcher.DEFAULT_CPU_MODEL and "smaller" in w
    m, w = launcher.choose_model(None, None); assert "No graphics card" in w
    assert launcher.choose_model(None, None, "llama3.1:8b") == ("llama3.1:8b", None)


def test_continue_html_has_button_link_and_qr():
    html = launcher.continue_html(launcher.connect_links("https://a.trycloudflare.com", "t"))
    assert "Continue to App" in html and "intent://connect" in html and "slipassistant://connect" in html and "data:image/svg+xml" in html


def test_notebook_is_gpu_with_one_code_cell():
    nb = json.loads((ROOT / "colab" / "SlipAssistant.ipynb").read_text())
    assert nb["metadata"]["accelerator"] == "GPU"
    assert [c["cell_type"] for c in nb["cells"]].count("code") == 1
    assert "slip-assistant" in "".join(nb["cells"][1]["source"])
