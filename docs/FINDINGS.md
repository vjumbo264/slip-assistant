# Findings

Running notes: what was verified, what could not be, and evidence.

- A1: `sporty-tools` v0.3.0 deployed by CI (run 47940907085). The deploy smoke test called the live Worker keylessly (edit, analyze with a real D1 prediction, predictions list) and triggered the rate limit (429) within 70 calls. 38 unit tests pass. Direct curl from the builder sandbox is not possible (workers.dev is not on the sandbox allowlist), so CI is the evidence.
- Session note: `BUILD_STATE.json` had fallen behind the commits (it still said A0 in progress). It was reconciled from the git history, CI runs and releases; nothing was redone.
- A10 public routes: `colab/backend/tests/test_live_public.py` runs in the `backend` workflow against the deployed Worker with the real `CloudClient`: predictions, analyze, edit and the no-CORS / Origin refusal all pass (4 passed).
- Not verifiable by the builder: SportyBet from a Nigerian phone connection, the `list_games` feed, a Colab GPU session, a real cloudflared quick tunnel, and the 7 to 8B models.
