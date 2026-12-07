# Findings

Running notes: what was verified, what could not be, and evidence.

- A1: `sporty-tools` v0.3.0 deployed by CI (run 47940907085). The deploy smoke test called the live Worker keylessly (edit, analyze with a real D1 prediction, predictions list) and triggered the rate limit (429) within 70 calls. 38 unit tests pass. Direct curl from the builder sandbox is not possible (workers.dev is not on the sandbox allowlist), so CI is the evidence.
