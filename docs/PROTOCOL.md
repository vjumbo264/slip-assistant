# Slip Assistant protocol v1

Transport: HTTPS + one WebSocket over the Cloudflare quick tunnel. Every message is a JSON object with `"v": 1` and a `"type"`. Receivers ignore unknown fields and unknown types (forward compatible). Schemas: `docs/schemas/`. Fixtures: `docs/fixtures/` (listed in `manifest.json`, checked in CI by `tools/validate_fixtures.py` and by the Kotlin unit tests).

## Auth
The notebook creates a random session token (32 bytes, url-safe). Every HTTP call sends `Authorization: Bearer <token>`; the WebSocket handshake does the same. The token travels from the notebook to the app in the `slipassistant://connect?u=<tunnel url>&t=<token>` link only.

## HTTP
- `GET /status`: same payload as a `status` event (steps, progress, ready, model, gpu, session_started_ms).
- `POST /disconnect`: releases the GPU (`google.colab.runtime.unassign()` when running in Colab) and stops the backend.
- `GET /ws` (upgrade): the chat socket.

## App to backend
| type | fields |
|---|---|
| `chat.send` | `id`, `text`, optional `history` (last turns), optional `working_slip` (last `slip.state` the app saw, restores state after reconnect), optional `action` (structured tap, also sent as `text`) |
| `tool.result` | `request_id`, `ok`, `result` (normalized slip or build result) or `error {code, message}` |
| `chat.new` | none. Clears the working slip and ratings (New chat). The backend answers with `slip.state` null |
| `chat.cancel` | optional `id` |
| `session.disconnect` | none |
| `ping` | none |

Error codes the phone may return: `invalid_code`, `expired_code`, `empty_slip`, `unreachable`, `blocked`, `not_available`, `internal`.

## Backend to app
| type | fields |
|---|---|
| `status` | `steps[{id,label,state}]`, `progress` 0..1, `ready`, `model`, `gpu`, `session_started_ms`, `message` |
| `message.delta` / `message.end` | `id`, `text` (delta) |
| `tool.start` / `tool.end` | `id`, `name`, `label` (start) / `ok` (end). Drives progress chips |
| `tool.request` | `request_id`, `name` (`load_code`, `build_code`, `list_games`), `args`, `timeout_s`. App answers with `tool.result` |
| `ui.block` | `id`, `block` (ui.v1) |
| `slip.state` | `slip` (normalized, or null). Latest working slip |
| `error` | `code`, `message` |
| `pong` | none |

## Device tools
Run on the phone because SportyBet blocks cloud servers. `build_code` args carry only rebuild keys (`eventId`, `marketId`, `specifier`, `outcomeId`). The backend gives up on a request after `timeout_s` and tells the model the phone did not answer.

## Working slip
The backend keeps one working slip per connection. Tools take tiny arguments (a code, a list of operations) and never the full slip, so a small model cannot corrupt it. `slip.state` mirrors the slip to the app; the app echoes it in `chat.send.working_slip` so a reconnect does not lose it.

## Honesty rule enforced by design
UI tools (`show_slip`, `show_code`, `show_matches`, `show_compare`) take no numbers from the model. The backend fills probabilities, odds, totals and codes only from tool results. `show_warning` and `show_choices` carry free text only and are screened for forbidden phrases.

## ui.v1 blocks
`text`, `choices`, `slip_card`, `code_card`, `matches_list`, `compare`, `warning`, `steps`, `confirm`. See `ui-blocks.schema.json`. Unknown types render as plain text. A tap becomes a normal `chat.send` so the AI stays in control. `code_card` actions `copy_code` and `open_sportybet` are handled in the app.

## LLM tools
`docs/schemas/tools.json` (12 tools: 6 working tools and 6 UI tools; the build prompt names all of them). Schemas are tiny on purpose.

## Message ids and rejected sends
The `id` of a `chat.send` is reused as the `id` of the assistant reply (`message.delta`, `message.end`), so the app can match a reply to its question. A `chat.send` that is rejected (`invalid_message`, `session_ended`, `busy`, `rate_limited`, `not_ready`) gets an `error` event followed by `message.end` with the same id. A turn always ends with exactly one `message.end`.
