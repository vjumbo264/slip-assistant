# Model evaluation

## What was measured, and where
The tool-calling benchmark (`colab/backend/benchmark.py`, 17 scripted requests, each checks the right tool, valid arguments against the JSON schema and correct arguments) was run in GitHub Actions on a **CPU runner** with real Ollama (workflow `live-agent`, run 48003371293, raw data on branch `ci-results`).

| Model | Right tool | Valid arguments | Fully correct | Score | Time |
|---|---|---|---|---|---|
| qwen2.5:1.5b | 12 / 17 | 17 / 17 | 12 / 17 | 0.71 | 105 s |
| qwen2.5:3b | 11 / 17 | 17 / 17 | 11 / 17 | 0.65 | 327 s |
| llama3.2:3b | 11 / 17 | 12 / 17 | 7 / 17 | 0.41 | 605 s |

## What could NOT be measured
The prompt asks to compare 7 to 8B models (Qwen 2.5 7B, Llama 3.1 8B and newer options) on a free T4 GPU. A CI runner has no GPU and about 16 GB of RAM, and an 8B model on CPU is far too slow to run 17 cases plus 26 conversations inside a workflow. **No 7 to 8B model was benchmarked by this build.** Nothing in this document is a measured result for the default model.

## Choice and reasoning
- **Default: `qwen3:8b` with thinking switched off.** It fits a 16 GB T4 at the default 4-bit quantisation, supports native tool calling in Ollama, and Qwen3 is published as clearly stronger than Qwen2.5 and Llama 3.1 at function calling at the same size. This is a choice from published evidence, not from our own GPU run.
- The model is one config value (`SLIP_MODEL`, also the notebook model cell). If the first real session shows poor tool calling, switch to `qwen2.5:7b-instruct` or `llama3.1:8b` without any code change.
- **No GPU fallback:** the notebook says so clearly and falls back to a small model with a warning.
- The small-model results above are why the backend has deterministic helpers (typed codes are loaded before the model starts, cards are shown from state if the model forgets; see `DECISIONS.md` #7). They make the pipeline reliable even when the model is weak; they do not make a weak model smart.

## Findings from the CPU runs
- Argument validity was perfect for the Qwen models (17 / 17): schema-checked, tiny tool arguments work.
- The common error is not calling a tool at all for a request that mentions a code in a roundabout way ("What is slip Z7Q8W9 about?").
- Llama 3.2 3B gave invalid arguments in 5 of 17 cases and was the slowest; it is not recommended.
