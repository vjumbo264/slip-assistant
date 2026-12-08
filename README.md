# Slip Assistant

An AI betting-slip assistant for Android. You talk to it in plain language ("check my code", "remove the games that already started", "trim this to about 10 odds"). It works through the steps by itself and answers with slip cards, code cards and buttons.

**Honest framing:** our Premier League model has no proven edge over bookmaker odds (about 50 to 55 percent on match results). High odds mean a low chance of winning, and the chance that every pick wins is small for long slips. The app never logs in to SportyBet and never places bets. Nothing is guaranteed.

## How it works
1. **Android app** (`app/`, Kotlin, Compose, Material 3). Install the APK from the Releases page. Tap **Start AI**.
2. **Colab notebook** (`colab/SlipAssistant.ipynb`) opens. Press play once. It installs Ollama and `cloudflared`, downloads the model, starts the FastAPI backend and a Cloudflare quick tunnel, then shows **Continue to App**. Tapping it opens the app already connected (`slipassistant://connect`, with a copyable link and QR as fallbacks). First setup takes a few minutes.
3. The **backend** (`colab/backend/`) is the AI's brain: it runs the agent loop (up to 12 steps per message), calls the keyless public routes of the `sporty-tools` Worker for ratings and slip editing, and asks the **phone** to run the two SportyBet requests (load a code, build a code). SportyBet blocks cloud servers, so those requests come from the friend's own phone and connection.
4. The AI answers with `ui.v1` blocks (slip card, code card, compare, choices, warnings, steps). See `docs/PROTOCOL.md`.

Colab free sessions end after a few hours (up to about 12). The app shows a timer, warns at 8 and 10 hours, and has a Disconnect button that releases the GPU. The backend also releases it after 30 minutes with no chat.

## Where things are
| Thing | Location |
|---|---|
| Notebook (open in Colab) | https://colab.research.google.com/github/vjumbo264/slip-assistant/blob/main/colab/SlipAssistant.ipynb |
| Backend, agent, evals | `colab/backend/` |
| Protocol and JSON schemas | `docs/PROTOCOL.md`, `docs/schemas/`, `docs/fixtures/` |
| Decisions, findings, evals | `docs/DECISIONS.md`, `docs/FINDINGS.md`, `docs/MODEL_EVAL.md`, `docs/AGENT_EVAL.md`, `docs/REPORT.md` |
| Build state for a resuming builder | `BUILD_STATE.json` |

## Changing the model
The model is one value: `SLIP_MODEL` (default `qwen3:8b`), also set in the notebook's model cell. Any Ollama model with tool calling works. If the first real session shows poor tool use, try `qwen2.5:7b-instruct` or `llama3.1:8b`. Without a GPU the notebook falls back to a small model and says so.

## When SportyBet changes something
Loading and building codes is in `app/src/main/java/com/motionsalt/slipassistant/device/Sporty.kt` (two small requests plus normalisation). The request shape comes from the Unlicense project `sacsbrainz/betconverter`. If SportyBet changes the response, update the parsing there and the recorded fixtures in the app tests. If it blocks the phone's requests (403 or a challenge), the app stops trying for 10 minutes and tells the user; it never tries to get around protection.

## Secrets (names only, never values)
GitHub Actions: `KEYSTORE_B64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD` (one stable release key; never regenerate it or new builds will not install over old ones). The Colab notebook and the app hold no API keys; the per-session token is created by the notebook.

## CI
`ci` (state file, fixtures against schemas, no credentials committed), `backend` (unit tests with a mocked Ollama, live public-route tests), `android` (unit tests, signed APKs, same-key check, release), `live-agent` (manual: real Ollama with a small CPU model through the real agent loop).
