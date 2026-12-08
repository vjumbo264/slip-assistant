# Slip Assistant — Build Report

## What was built

1. **Android app (`app/`, `com.motionsalt.slipassistant`)**
   - Kotlin, Jetpack Compose, Material 3 (dark default, light & system theme), edge-to-edge layout, adaptive launcher icon, Room local chat persistence, OkHttp WebSocket + device tools, Foreground Service notification with live timer and Disconnect action.
   - Connect flow via Colab deep link (`slipassistant://connect`), pasted-link fallback, and QR scanner; live step-by-step setup progress; session timer with 8h/10h warnings and 30-minute idle auto-release notice; `Session ended` reconnect flow preserving chat history.
   - `ui.v1` generative UI renderer (`text`, `choices`, `slip_card`, `code_card`, `matches_list`, `compare`, `warning`, `steps`, `confirm`, plus safe fallback for unknown/malformed blocks).
   - First-run 3-screen onboarding help, "How to use" examples screen, Settings, and About screen showing version and build number.
   - Device tools (`Sporty.kt`, `DeviceTools.kt`) for `load_code`, `build_code`, and `list_games` using the Unlicense `sacsbrainz/betconverter` request shape, with short caching, backoff only on network errors, and no circumvention on 403/WAF challenges.
   - Signed universal and per-ABI (`arm64-v8a`, `armeabi-v7a`) APKs built by GitHub Actions with signing-key continuity verified against the previous release.

2. **Colab notebook & AI backend (`colab/`)**
   - `colab/SlipAssistant.ipynb`: single-cell T4 GPU launcher that installs Ollama + `cloudflared`, starts the FastAPI backend with a random per-session Bearer token, opens a quick tunnel, and shows **Continue to App**, a copyable link, and a QR code.
   - `colab/backend/`: FastAPI + WebSocket agent loop (up to 12 steps), schema-validated 12-tool catalogue (`docs/schemas/tools.json`), deterministic code preload & card fallback, `StreamGuard` + `NumberLedger` honesty filter, `/status`, `/disconnect` (`google.colab.runtime.unassign()`), 30-minute idle watchdog, and per-minute rate limits.
   - Default model: `qwen3:8b` (`think=false`) on T4 GPU, configurable via `SLIP_MODEL`, with automatic fallback warning to `qwen2.5:1.5b` when no GPU is present.

3. **Public keyless routes in `vjumbo264/sporty-tools` (`v0.3.0`)**
   - Added `POST /public/v1/slip/edit`, `POST /public/v1/slip/analyze`, and `GET /public/v1/predictions` at `https://sporty-tools.vjumbo264.workers.dev`.
   - Protected by per-IP rate limiting (30 req/min), 64 KB body limit, no CORS headers, and browser `Origin` refusal. No API key in the Android app or Colab notebook.

## Verification status

- **Verified in CI**:
  - `ci` workflow: `BUILD_STATE.json` JSON validity, all 46 valid/invalid protocol & `ui.v1` fixtures against the 6 JSON schemas (`tools/validate_fixtures.py`), and credential-leak grep check.
  - `backend` workflow: 46+ Python unit tests (mocked Ollama, honesty guard, launcher, eval harness) + `test_live_public.py` (5 live tests including the full-chain WebSocket + Agent + fake phone + real `sporty-tools` `/public/v1/*` routes).
  - `android` workflow: Kotlin `FixturesTest`, `CoreTests`, `SessionClientTest`, `SportyTests`, Robolectric `BlocksRenderTest` & `ScreensRenderTest`, release APK signing, and SHA-256 signing-certificate match against previous GitHub Releases.
  - `live-agent` workflow: real Ollama CPU runs (`docs/MODEL_EVAL.md`, `docs/AGENT_EVAL.md`).
- **Could NOT be verified by the builder (requires Victor's real test)**:
  - Live SportyBet `load_code` and `build_code` from a Nigerian mobile phone connection (cloud servers and Workers are blocked/challenged by SportyBet).
  - Live `list_games` feed (`factsCenter/pcUpcomingEvents`) availability and payload shape.
  - Real Google Colab T4 GPU session, `qwen3:8b` GPU tool-calling reliability, `cloudflared` quick tunnel, and `google.colab.runtime.unassign()`.

## Honest caveats

- Our prediction engine covers **English Premier League 1X2 match results only** (~50–55% historical accuracy) and has **no proven edge** over bookmaker odds.
- Other leagues/markets always show **"no rating"**; high odds always mean a low probability that every pick wins.
- Colab free-tier sessions end after several hours (up to ~12 hours) and auto-release after 30 minutes of chat inactivity.
