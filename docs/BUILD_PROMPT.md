# BUILD PROMPT: Slip Assistant (Android app + Colab AI backend)

## STEP 0: CREDENTIALS (read first)

```
GITHUB_OWNER          = vjumbo264
GITHUB_PAT = <GITHUB_PAT_REDACTED>
CLOUDFLARE_API_TOKEN = <CLOUDFLARE_API_TOKEN_REDACTED>
CLOUDFLARE_ACCOUNT_ID = <CLOUDFLARE_ACCOUNT_ID_REDACTED>
```

- Use the PAT to create the repo, push, set Actions secrets, create Releases, and to read and change the existing repos `vjumbo264/sporty-tools` (private) and `vjumbo264/football-predictor` where this prompt says so.
- Store every secret only as a GitHub Actions secret and/or a Cloudflare Worker secret. Never commit credentials, never write them into BUILD_STATE.json (names only), never print them in logs. **The new repo is public**, so a copy of this prompt kept in the repo must have all real credential values replaced by placeholders before it is committed.
- If a value is a placeholder, do everything that does not need it first, and ask Victor once at the end only if the work genuinely cannot continue.
- There are deliberately no SportyBet account credentials anywhere in this project (see section 4).

## HARD RULE: NO APPLET WORK. USE THE PREBUILT HOST FRONT-END FROM THE REPO

This whole task happens in the GitHub repository. Some host environments (Google AI Studio in particular) insist on a runnable web front-end and time out or crash after about 12 to 13 minutes if none exists. Victor never looks at that front-end (he installs APKs from GitHub Releases), so you must never spend effort designing one.

- The front-end lives in the repo folder `host-frontend/` (entry file `host-frontend/index.html`).
- Only if your host requires a front-end (for example Google AI Studio): as your very first step after reading BUILD_STATE.json, check whether `host-frontend/` exists in the repo. If it exists, pull it and use it exactly as it is (copy its files into the host's app slot). Do not redesign, extend or improve it.
- If it does not exist, create this minimal placeholder in seconds, commit it to `host-frontend/index.html` immediately, and use it (every later session then pulls it instead of creating one):

```html
<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Slip Assistant</title></head><body style="font-family:sans-serif;padding:24px"><h1>Build in progress</h1><p>Work happens in the GitHub repository. Releases are on the repo's Releases page.</p></body></html>
```

- Hosts that do not require a front-end: do nothing here. Do not create it.
- Never add features to it, never use it to preview or mock the work, and never add other files whose only purpose is previewing. The only deliverables are commits in the repository and GitHub Releases. Screenshots of the real Android app saved for verification are fine.
- If a host default conflicts with this rule, this rule wins, but never leave the host without a front-end.

## 1. ROLE AND AUTONOMY

You have full autonomy. This prompt describes outcomes and constraints, not step-by-step instructions; you choose the implementation. **Do not stop to ask Victor for anything, including clarification, confirmation or choices, unless the work genuinely cannot continue.** When something is ambiguous, pick the most sensible default, proceed, and log it in `decisions` in BUILD_STATE.json and `docs/DECISIONS.md`.

## 2. PROJECT BACKGROUND

Victor (solo developer, brand MOTIONSALT, Nigeria, works only from an Android phone, free tiers only, no money for paid AI or APIs) is building an **AI betting-slip assistant app for a friend** who bets on SportyBet and is **not technical**. The friend talks to an AI in plain language: "here is my code, check it", "remove the games that already started and give me a new code", "trim this to about 10 odds", "build me a safer slip from today's Premier League matches", "what are the weak picks in this slip?". The AI works **autonomously through several steps by itself** (load the code, analyse it, decide what to change, build a new code, explain the result) and replies with **interactive UI built from its own answers** (buttons, slip cards, code cards, choice chips) in the style of ChatGPT-like generative UI. Victor explicitly does not want artificial limitations on what the AI can analyse or edit within its tools.

### How the system fits together (decided, follow it)
1. **Android app** (Kotlin, Jetpack Compose, Material 3), installed from GitHub Releases. The friend opens it, taps "Start AI", it opens a **Google Colab notebook**, he runs it once, and the notebook shows **"Continue to App"**, which returns him to the app already connected.
2. **Colab notebook + backend** (in this repo, `colab/`): installs and runs a **local LLM with Ollama** on the Colab GPU, starts a **FastAPI backend**, and exposes it through a **Cloudflare Tunnel** (`cloudflared` quick tunnel). This is the same connection pattern Victor already uses for his upscaler app: Colab starts the tunnel, "Continue to App" deep-links back, and the app then drives setup and everything else. **Do not use a periodic ping/keep-alive hack to hold the session; the tunnel is the mechanism.** (Colab sessions still end on their own limits; see the session-limit requirements.)
3. **The Colab backend is the AI's brain and orchestrator.** It runs the agent loop (the LLM chooses tool calls and loops until done), calls cloud tools itself, and asks the app to run **device tools** when needed.
4. **Device tools run on the friend's phone, not in the cloud.** SportyBet blocks requests coming from cloud servers (verified: SportyBet returned 403 or challenged both a Cloudflare Worker and GitHub runners), so loading and creating SportyBet booking codes is done **by the app on the friend's own phone and Nigerian mobile connection**, exactly like him using SportyBet himself. When the LLM calls `load_code` or `build_code`, the backend sends a tool request to the app over the open connection, the app performs the small HTTP request locally, and returns the result; the backend feeds it to the LLM and the loop continues. To the user it feels like the AI is in full control; the phone just carries two small requests.
5. **Cloud tools** (pure computation and our predictions) are served by Victor's existing Cloudflare Worker `sporty-tools` (see section 3), reached by the Colab backend over normal HTTPS.

### Honest framing that must run through the whole product
- Phase 1 of Victor's football project proved that our statistical models do **not** beat bookmaker odds. There is no edge. Never use "sure bet", "banker", "guaranteed", "lock", "can't lose" or similar language anywhere (UI text, prompts, field names, docs).
- High odds mean a low chance of winning. The chance that **all** picks of a slip win is the product of the individual chances and is small for long slips. The AI must always show the combined chance next to the total odds when it has the data.
- Our engine only rates **Premier League** match results (win/draw/loss) today. For any other game the AI must say it has **no rating** and can still inspect, edit and rebuild the slip. It must never invent odds, probabilities, kickoff times, scores or booking codes: every number it states must come from a tool result.
- Long-run accuracy of the engine is about 50 to 55 percent for match results; draws are rarely the top pick.

## 3. EXISTING SYSTEMS YOU BUILD ON

Read their `docs/`, `BUILD_STATE.json` and code first.

- **`vjumbo264/sporty-tools`** (private repo; Cloudflare Worker `https://sporty-tools.vjumbo264.workers.dev`, release v0.2.0). Provides: normalized slip JSON schema, slip editing logic (remove, keep, trim toward target odds, split, combine, totals), read-only Premier League 1X2 analysis from the D1 database `football-predictor-db`, OpenAPI and seven LLM tool definitions in `docs/TOOLS.md`, and a booking-code adapter that uses the request format of the open-source `sacsbrainz/betconverter` project (`docs/EVALUATION.md` has the license finding; **respect it**). Its load/build/games routes return `503 upstream_blocked` from the cloud, which is expected. Its protected routes need an `X-API-Key`; **do not put that key in the Android app or the Colab notebook** (this repo is public).
- **`vjumbo264/football-predictor`**: the Premier League prediction engine and Telegram bot. Predictions are locked and insert-only in D1. **Do not change this repo or its database.**

## 4. GUARDRAILS (non-negotiable)

- The app and the AI **never log in to SportyBet, never ask for or store SportyBet credentials, and never place bets or automate betting.** They only read public booking-code data and create booking codes, the same anonymous actions the public website allows.
- Low volume: one request per code action, cache results briefly, no polling loops against SportyBet.
- If SportyBet blocks or challenges the app's requests (captcha, 403, bot protection), **do not try to circumvent it** (no proxies, fingerprint spoofing or captcha solving). Show the friend a calm message, log the evidence, and carry on with what still works.
- No analytics, no tracking, no accounts, no servers storing user slips. Chat history stays on the phone.
- The Android app's network use: only the Colab tunnel, SportyBet (device tools), and GitHub (for update checks if you add them). Nothing else.

## 5. ENVIRONMENT AND CONSTRAINTS

- Victor has no local CLI. GitHub Actions builds, tests and signs everything. The repo is **public** (unlimited Actions minutes, and Colab can open notebooks straight from a public repo).
- **Repo: `vjumbo264/slip-assistant`** (public). If it exists, continue in it. Layout: `app/` (Android), `colab/` (notebook and Python backend), `docs/`, `.github/workflows/`, `host-frontend/` (placeholder from the HARD RULE).
- Android: Kotlin, Jetpack Compose, Material 3, kotlinx.serialization, OkHttp (HTTP and WebSocket), Room for local chat history. `applicationId` `com.motionsalt.slipassistant`, app name "Slip Assistant" (Victor may rename it later, so keep the display name in one string resource). minSdk 26 unless you find a strong reason otherwise; record the choice and why.
- Backend: Python 3.10+, FastAPI, uvicorn, `httpx`, the Ollama HTTP API.
- The friend's phone network can be unreliable: every network call must have timeouts, retries with backoff for the small device requests, and clear states ("Reconnecting...", "Couldn't reach SportyBet, try again"). Chat history persists locally so a dropped session never loses the conversation.

## 6. STATE AND RESUME PROTOCOL

You may die midway and a fresh AI may continue. The repo is the memory.
- **On start: read `BUILD_STATE.json` first** (if it exists) and continue from the first queue item not marked `done`. Never redo finished work.
- Schema (adapt as needed, keep it valid JSON): `project`, `repo`, `goal`, `status` (not_started, in_progress, blocked, complete), `current_phase`, `queue` (items with `id`, `title`, `status` pending/in_progress/done/blocked, `notes` = what changed and how it was verified), `completed`, `next_steps`, `decisions`, `known_issues`, `deployment` (release tag, notebook URL, secret NAMES only), `last_updated`, `last_session_note`.
- Update it after every meaningful step and commit it with the code. Keep `docs/DECISIONS.md` as a running log of assumptions. Keep a copy of this prompt at `docs/BUILD_PROMPT.md` **with credential values removed**.

## 7. COMMIT AND PUSH DISCIPLINE

Builders often die before committing. **Commit and push after every file or small unit of work**, never at the end of a phase. Commit the scaffold and BUILD_STATE.json before any real code and push immediately. Meaningful commit messages. Never start something new with uncommitted work. Every push must leave the repo understandable from BUILD_STATE.json alone.

## 8. ANDROID STANDING REQUIREMENTS

- **Unique, increasing version for every release**: `versionCode` from the CI run number (or a counter), readable `versionName` such as `1.0.<build>`, shown on the About screen. Every release gets a **unique tag**; the workflow must **never overwrite or delete earlier releases or their assets**.
- **One stable release keystore** for all builds, generated once and stored as GitHub Actions secrets, never committed, never regenerated, same `applicationId` always, so a newer build installs over the old one.
- GitHub Actions builds the APK on every push to main and publishes a universal APK plus per-ABI APKs (arm64-v8a, armeabi-v7a; x86_64 only if native code is present) as release assets. Use path filters so Colab-only or docs-only commits do not rebuild the APK.
- No emoji in the UI. Material Symbols icons. A proper adaptive launcher icon (original design, no betting-brand logos or club crests). Edge-to-edge handled with correct window insets. Light, dark and system themes, dark by default.
- **Get a first installable APK released as early as item A4**, before the features, so Victor can install and test it while the rest is built.

## 9. QUEUE (one item at a time)

**Two rules, in plain words:** (1) Finish each item completely before starting the next; related items touching the same files may be done together, but each is verified individually. (2) No skimming: every item gets full work, understood, implemented thoroughly, and verified against its acceptance criteria before it is marked `done`; the last item gets the same depth as the first. Only a truly blocked item (missing credential, an external service blocking you) is recorded as `blocked` with the exact reason and skipped. Difficulty or ambiguity alone is never a reason to skip: pick a sensible default and log it. Only mark `done` after verification, and record in `notes` what changed and how it was checked.

**A0. Repo scaffold.** Create the public repo and first commit: README stub, `.gitignore`, `host-frontend/index.html`, `BUILD_STATE.json`, `docs/BUILD_PROMPT.md` (redacted), folder layout, and a CI skeleton. *Done when:* the repo exists, CI is green, state file committed.

**A1. Public, keyless, rate-limited tool routes in `sporty-tools`.** In the existing `sporty-tools` repo, add routes under `/public/v1/` that expose only **pure computation and public prediction data** without an API key: `POST /public/v1/slip/edit` (the existing editing operations on a normalized slip, no SportyBet contact), `POST /public/v1/slip/analyze` (input: normalized selections; output: our probabilities for covered Premier League picks, "not covered" for others, total odds, approximate chance that all rated picks win, warnings), and `GET /public/v1/predictions` (upcoming locked Premier League predictions only; no user data). Add per-IP rate limiting and input size limits, CORS closed (server-to-server use), tests, deploy with the Cloudflare secrets, and document in `docs/TOOLS.md` and the OpenAPI file. The protected `/v1/` routes and their API key stay as they are. Do not touch `football-predictor`. *Done when:* tests pass, the Worker is deployed, a real keyless call returns real data, and abuse limits are demonstrated.

**A2. Protocol and schemas.** Write `docs/PROTOCOL.md` plus JSON Schemas in `docs/schemas/` and shared fixtures for: (a) the **normalized slip and selection** shape (reuse sporty-tools' schema exactly), (b) the **app to backend** messages (`chat.send` with conversation history, `tool.result`, `session.disconnect`, `ping`), (c) the **backend to app** event stream over WebSocket (`status` with named setup steps and progress, `message.delta`, `message.end`, `tool.start` and `tool.end` for visible progress chips such as "Loading your code", `tool.request` for device tools with a request id and timeout, `ui.block`, `error`), (d) the **UI block catalogue** `ui.v1` (see A7), (e) the **tool definitions** the LLM sees. Every message carries a protocol version, and unknown fields and unknown block types must be tolerated. Auth: a random per-session token created by the notebook, required as a bearer token on every call. *Done when:* schemas validate the fixtures in CI on both the Python and Kotlin sides.

**A3. Colab backend and notebook.**
- Backend: session token, `/status` (setup steps, GPU info, model, session start time), WebSocket chat endpoint, the **agent loop** (Ollama chat with tool calling; the LLM may take up to about 12 steps per user message and should keep going until the task is done; stream text to the app; run cloud tools by calling the `sporty-tools` public routes; relay device tools to the app and wait for `tool.result` with timeout and a graceful failure message; UI tools produce `ui.block` events), **session management** (`/disconnect` releases the GPU using `google.colab.runtime.unassign()` or the closest working equivalent, automatic release after about 30 minutes with no chat activity, session start time exposed so the app can show a timer), request size and rate limits, structured logs sent to the app as status events.
- **Model choice:** on a free Colab T4 (about 16 GB), benchmark small instruction-tuned models that support tool calling in Ollama (for example Qwen 2.5 7B Instruct and Llama 3.1 8B, and any better current option you find) on a scripted tool-calling test set; pick the most reliable, record the evidence in `docs/MODEL_EVAL.md`, and make the model a config value. If no GPU is available the notebook must say so clearly and fall back to a smaller model with a warning. Keep the number of tools small (about 8 to 10) and their descriptions short and simple, validate every tool call against its JSON schema, and on an invalid call feed the error back to the model and retry up to twice before telling the user honestly that it could not complete a step.
- Notebook `colab/SlipAssistant.ipynb`: set the accelerator metadata to GPU; a short markdown intro for a non-technical person; **one code cell** the user runs once. It installs Ollama and `cloudflared`, pulls the model, starts the backend, starts the tunnel, reads the public URL, and displays a clear **"Continue to App"** button (an Android intent link for the custom scheme `slipassistant://connect` carrying the tunnel URL and session token in the fragment or query, a plain copyable link, and a QR code as fallbacks) plus a visible status log with no silent gaps. Tell the user (in the notebook and in status events) the setup takes a few minutes the first time. Provide the "Open in Colab" URL pointing at this repo's notebook for the app to use.
*Done when:* backend unit tests pass with a mocked Ollama, a real run in GitHub Actions with a **small CPU model** (for example a 0.5B to 1.5B Ollama model) proves the agent loop, tool calling, device-tool relay (with a Python test client playing the app) and UI block events work end to end, and the notebook's cell logic is verified as far as possible without a Colab GPU. Document honestly what could not be verified.

**A4. Android project, CI, signing, first release.** Compose and Material 3 theme (dark default, light and system), navigation shell, About screen with version, the persistent foreground-service notification skeleton, signing, versioning, the release workflow described in section 8. *Done when:* a signed universal APK and per-ABI APKs are published as a GitHub Release and the workflow is green. Record this early release in BUILD_STATE.json.

**A5. Connect flow and session handling.**
- Start screen with one big "Start AI" button and 3 short plain-language steps (open Colab, tap run, tap Continue to App). The button opens the notebook URL in the browser (or the Colab app if installed). Handle the `slipassistant://connect` deep link (and the QR and pasted-link fallbacks), validate the URL and token, and connect.
- After connecting, show the **step-by-step setup progress** from `status` events until the AI is ready, then open the chat.
- **Session limit awareness (required):** on connect, show a clear short notice: "Colab sessions end after a few hours (up to about 12 hours on the free plan). When you're done, tap Disconnect to free the GPU." Show the session timer in the chat top bar, warn at about 8 hours and again at about 10 hours, offer a **Disconnect** action that tells the backend to release the GPU, and mention the 30-minute idle auto-release. A persistent notification shows "Connected, time so far" with a Disconnect action while a session is live.
- **Tunnel drop or session end:** detect it, show "Session ended" with a one-tap reconnect that returns to the start screen, and keep the chat history.
*Done when:* tests cover deep link parsing, invalid links, connect and reconnect states, the timer and warning thresholds, and disconnect.

**A6. Chat and protocol client.** Streaming messages, visible tool-progress chips ("Loading your code", "Checking the games", "Building your new code") fed by `tool.start` and `tool.end`, send/cancel, retry on failure, local history in Room, a "New chat" action, and calm error states. *Done when:* tests feed recorded event streams (including malformed and out-of-order events) and verify the UI state.

**A7. Generative UI renderer (`ui.v1`).** Native Compose components, driven only by validated `ui.block` JSON the LLM produced through UI tools. Small, solid catalogue: `text` (markdown-lite), `choices` (quick-reply buttons that send a message or trigger an app action), `slip_card` (list of selections with teams, league, kickoff in WAT, market and pick, odds, status chip for not started, live, ended or suspended, our probability when rated or "not rated", total odds, and **chance all rated picks win**), `code_card` (booking code in large text with **Copy** and **Open in SportyBet** actions via standard intents), `matches_list` (games with our probabilities), `compare` (before and after of an edited slip: removed games, kept games, odds change), `warning` (plain-language caution banner), `steps` (what the AI did), `confirm` (two-button question). Unknown block types render a safe plain-text fallback. Tapping an action sends a structured `ui.action` that becomes a normal chat message so the AI stays in control. Wording rules from section 2 apply to every built-in string. Build clean, compact Material 3 screens; no separate polish pass is part of this task. *Done when:* JVM or Robolectric Compose tests render every block type with realistic fixtures, plus unknown-type and malformed-block cases.

**A8. Device tools: SportyBet on the phone.**
- Implement in the app, with OkHttp and timeouts, `load_code` (booking code in, normalized slip out) and `build_code` (normalized selections in, new code, share URL if present, expiry if present, unbookable selections out), using the request format used by `sporty-tools` and its evaluated open-source source (**check the license before copying or porting any code**; re-implement from observed behaviour if it does not allow reuse, and log the decision in `docs/DECISIONS.md`). Also implement `list_games` (upcoming matches with markets and odds, same normalized selection shape) if a public feed can be reached the same way; if it cannot, make that item's status `blocked` with the evidence and have the AI explain honestly that it cannot browse games and can only work on codes the user gives it and on matches from our Premier League list.
- Execute these only when the backend sends a `tool.request`; one request per action, cached for a few minutes, retried with backoff for network errors only (never hammer on 403s or challenges).
- Map errors to calm, specific results the LLM can explain: invalid or expired code, empty slip, SportyBet unreachable, SportyBet blocked this request.
- **Do a real test of the SportyBet calls from the CI runner only as far as is allowed and honest** (they will likely be blocked from the cloud); rely on recorded, sanitised fixtures for tests, and state clearly in the report that the live behaviour on a Nigerian phone connection could not be verified by you and needs Victor's first real test.
*Done when:* tests with fixtures cover load, build, error mapping and the relay round trip with the backend test client; the live-verification limitation is documented.

**A9. AI behaviour, prompts and evaluation.**
- Write the system prompt and tool descriptions so a small local model behaves reliably: plain language for a non-technical user, **autonomous multi-step work** (it does not ask permission for each step; it loads the code, analyses it, decides what to change using the user's goal, builds the new code, and then explains what it did and shows the result), concise answers, and the honesty rules from section 2 (numbers only from tool results, say "no rating" for uncovered games, always show chance all win and total odds, never certainty language, short responsible-betting reminder only when relevant and never preachy). The AI may recommend which games look weakest or strongest **using only the ratings available**, and when the user asks for "high odds", it must state the low probability plainly.
- Tool set (about 8 to 10): `load_code`, `build_code`, `edit_slip`, `analyze_slip`, `get_ratings` (our upcoming Premier League predictions), `list_games` (if available), and the UI tools `show_slip`, `show_code`, `show_matches`, `show_compare`, `show_choices`, `show_warning`. Keep schemas tiny.
- **Evaluation:** write at least 20 scripted conversations covering the flows above (check a code; remove started or ended games; trim to a target; split; combine; swap-less rebuild; "make this safer"; "build me something from today's Premier League matches"; a code with no rated games; an expired code; a tool failure mid-way; a user asking for a guaranteed win). Run them against the chosen model through the real agent loop with fixtures (a small CPU model in CI for pipeline correctness; record separately what could not be run on a real GPU model), and document pass rates and failure patterns in `docs/AGENT_EVAL.md`. Fix what you can with prompt and schema changes.
*Done when:* the evaluation is committed, honesty rules have explicit tests (for example the AI never produces a probability that did not come from a tool result, and never uses forbidden phrases).

**A10. End-to-end check, in-app help, docs, Release.**
- Run the whole chain with a Python harness that plays the phone (fake SportyBet fixtures) against the real backend and real `sporty-tools` public routes, and verify the final answer and UI blocks.
- In-app first-run help for a non-technical user: three short screens (what it does, how to connect, what to expect, including the Colab session note and the honesty note) and a "How to use" screen with example things to type.
- README for Victor: how it works, the connection flow, how to update the model, what to do when SportyBet changes something, where the notebook lives, the secrets by NAME.
- Publish a GitHub Release (unique tag) with the APKs and a short `docs/REPORT.md`.
*Done when:* everything above is verified and recorded in BUILD_STATE.json notes, CI is green, and the release assets install over a previous build (same keystore).

## 10. OUT OF SCOPE

Placing bets or any SportyBet login or account feature, converting codes between bookmakers, predictions for leagues other than the Premier League, changing the football-predictor repo or its database, paid APIs or hosted LLM APIs, an iOS or web version, user accounts or a backend that stores slips, and **any UI refinement or polish pass beyond what each item above asks for** (a separate task for a fresh session; any session that reaches such a step must stop and report back instead).

## 11. DEFINITION OF DONE AND FINAL REPORT

Done when A0 to A10 are `done` or honestly `blocked` with evidence, the APKs and the notebook are published, and BUILD_STATE.json says `complete`. Final report to Victor, about 15 lines, plain language: the release link, the notebook link, how to connect step by step, which model was chosen and how reliable tool calling was, what works and what could not be verified (especially the live SportyBet calls on a Nigerian phone connection, the Colab GPU run, and `list_games`), any SportyBet blocking you saw, the new public routes added to `sporty-tools`, and the honest caveats (the engine rates Premier League only, no betting edge, Colab session limits). No hype. If something could not be proven, say so directly.
