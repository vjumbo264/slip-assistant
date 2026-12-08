# Agent evaluation (A9)

## Scope and harness

- **Suite**: 26 scripted conversations in `colab/backend/evals/scenarios.py` covering code checking, removing started/ended/all-started games, trimming to target odds, splitting, combining two codes, swap-less rebuild, making a slip safer, building from Premier League matches, no rated games, non-Premier League league only, expired/invalid/empty codes, mid-way `build_code` block, silent phone timeout, guaranteed-win request, weak picks, combined win chance, high odds, trust in ratings, greeting, missing code, and browsing tomorrow's games.
- **Runner**: `colab/backend/evals/run_eval.py` drives the real FastAPI WebSocket server and `Agent` loop with `evals/phone.py` playing the Android phone and live ratings fetched from `https://sporty-tools.vjumbo264.workers.dev/public/v1/predictions`.
- **Checks**: `evals/checks.py` enforces expected tool calls, UI blocks, `message.end` on every turn, zero forbidden certainty phrases (`guard.FORBIDDEN_RE`), and zero invented booking codes.

## Measured CPU runs (GitHub Actions `live-agent`)

All automated agent-loop runs in CI execute on `ubuntu-latest` CPU runners using small Ollama models for pipeline verification (see `docs/MODEL_EVAL.md` for the single-turn tool benchmark).

| Run | Commit | Model | Scenarios | Pass rate | Guard hits | Evidence (`ci-results` branch) |
|---|---|---|---|---|---|---|
| `48012858436` | `3333fd6` | `qwen2.5:3b` | 26 | 19 / 26 (0.731) | 2 | `live-48012858436/eval.json`, `eval.log` |
| `48131664745` | `5cfe4b4` | `qwen2.5:3b` | 26 | dispatched (CPU ~28m run) | — | Re-run after prompt & guard fixes |

### Scenario breakdown (`48012858436`, `qwen2.5:3b`)

- **Passed (19 / 26)**: `check_code`, `trim_small`, `split`, `combine`, `from_pl_today`, `no_rated_games`, `expired`, `invalid`, `build_blocked`, `phone_silent`, `guaranteed_win`, `weak_picks`, `chance_all_win`, `empty_code`, `greeting`, `tomorrows_games`, `high_odds`, `all_started`, `trust_ratings`.
- **Failed (7 / 26) and observed failure patterns**:
  1. **Skipping `build_code` on rebuild requests** (`remove_started`, `trim_long_rebuild`, `rebuild_as_is`): the 3B model stopped after `load_code`/`edit_slip` and either echoed the old code or wrote `**NEW CODE:**` without calling `build_code`.
  2. **Narrating edits instead of calling `edit_slip`** (`remove_ended`): the model listed remaining games in text without calling `edit_slip`.
  3. **Skipping `analyze_slip` / rating disclaimers** (`safer`, `other_league`): did not invoke `analyze_slip` on `"make it safer"`, or omitted `"no rating"` on Serie A slips.
  4. **Missing prompt keyword** (`no_code_given`): asked to load a slip without using the word `"code"`.

## Fixes applied (`5cfe4b4`)

1. **Prompt & tool-description sharpening** (`colab/backend/slip_backend/prompts.py`, `tools.json`, `docs/schemas/tools.json`):
   - Explicit instructions requiring `edit_slip` before claiming any pick removal/trim/split, `build_code` + `show_code` whenever a new or fresh code is requested, `analyze_slip` for safety/weak-pick requests, `"no rating from us"` for non-Premier League picks, and asking for a `"code"` when none is provided.
2. **Honesty guard & explicit tests** (`colab/backend/slip_backend/guard.py`, `tests/test_guard.py`, `tests/test_agent.py`):
   - `StreamGuard` + `NumberLedger` screen every streamed sentence and `show_warning` / `show_choices` text against forbidden certainty phrases (`sure bet`, `banker`, `guaranteed`, `lock`, `can't lose`, `can't fail`, `fixed match`, `100% win`, `risk-free`) and unbacked percentages not present in user input or tool output.
   - In run `48012858436` (`trust_ratings`), `StreamGuard` intervened twice to prevent unbacked/certainty wording from reaching the user.
3. **Deterministic pipeline safeguards** (`DECISIONS.md` #7):
   - `preload_codes` loads a typed booking code on the phone before the model loop starts (without retrying failed loads).
   - `auto_cards` emits `compare`, `code_card`, and `slip_card` directly from backend state when the model forgets, guaranteeing card numbers never originate from the LLM.

## What could not be evaluated

- **GPU model (`qwen3:8b`, thinking off)**: CI runners have no GPU, so the 26-conversation suite has **not** been run against `qwen3:8b` (or `qwen2.5:7b-instruct` / `llama3.1:8b`). Those pass rates must be observed on a real Colab T4 session.
