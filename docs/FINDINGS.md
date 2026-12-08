# Findings

Running notes: what was verified, what could not be, and evidence.

- A1: `sporty-tools` v0.3.0 deployed by CI (run 47940907085). The deploy smoke test called the live Worker keylessly (edit, analyze with a real D1 prediction, predictions list) and triggered the rate limit (429) within 70 calls. 38 unit tests pass. Direct curl from the builder sandbox is not possible (workers.dev is not on the sandbox allowlist), so CI is the evidence.
- Session note: `BUILD_STATE.json` had fallen behind the commits (it still said A0 in progress). It was reconciled from the git history, CI runs and releases; nothing was redone.
- A10 public routes: `colab/backend/tests/test_live_public.py` runs in the `backend` workflow against the deployed Worker with the real `CloudClient`: predictions, analyze, edit and the no-CORS / Origin refusal all pass (4 passed).
- Not verifiable by the builder: SportyBet from a Nigerian phone connection, the `list_games` feed, a Colab GPU session, a real cloudflared quick tunnel, and the 7 to 8B models.
- A9 prompt/guard/eval: `docs/AGENT_EVAL.md` records the 26-scenario `qwen2.5:3b` CPU evaluation (`48012858436`, 19/26 = 0.731, 2 guard hits) and the `5cfe4b4` prompt, tool-description, and honesty-guard improvements (`48131664745` dispatched).
- A10 end-to-end & UI tests: `test_full_chain_ws_agent_phone_and_real_sporty_tools` in `test_live_public.py` passes in `backend` CI (`48131587907`, 5 passed), verifying WebSocket + Agent + fake phone + real `sporty-tools` public routes. `ScreensRenderTest.kt` passes in `android` CI (`48131950375`), verifying onboarding, How to use, About, and chat message UI.
