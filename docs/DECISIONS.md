# Decisions log

Assumptions and choices made without asking, newest last.

1. **Repo creation and secrets**: created `vjumbo264/slip-assistant` (public) with the PAT supplied in the build prompt. Credentials are never committed; `docs/BUILD_PROMPT.md` is redacted.
2. **Public route limits**: `sporty-tools` public routes use a per-isolate sliding window (30 requests/minute/IP). Workers can run several isolates, so this is a best-effort brake; D1 is read-only by rule so it cannot hold counters.
3. **Builder cannot read Actions logs** (blob host blocked, see sporty-tools D2). Workflows write result summaries to the `ci-results` branch and the builder reads them with git or the contents API; job and step conclusions are read from the Actions API.
4. **Working slip kept by the backend**: tools take tiny arguments (a code, a list of edit operations) and UI tools take no numbers, so a small model cannot corrupt or invent slip data. Slip is mirrored to the app (`slip.state`) and echoed back in `chat.send` for reconnects. 12 tools (the prompt's own list) instead of 8 to 10.
