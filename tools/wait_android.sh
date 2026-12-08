#!/usr/bin/env bash
# waits for latest android workflow run; prints errors from ci-results on failure
GH=$(cat /home/claude/.ghtoken)
for i in $(seq 1 40); do sleep 20
  r=$(curl -s -H "Authorization: Bearer $GH" "https://api.github.com/repos/vjumbo264/slip-assistant/actions/workflows/android.yml/runs?per_page=1" | python3 -c "import sys,json;w=json.load(sys.stdin)['workflow_runs'];print(w[0]['id'],w[0]['status'],w[0]['conclusion'],w[0]['head_sha'][:7])")
  echo "$r"; case "$r" in *completed*) break;; esac
done
case "$r" in *success*) exit 0;; esac
sleep 8; git fetch -q origin ci-results; d=$(git ls-tree --name-only origin/ci-results | grep android | tail -1); echo "== $d"
for f in build-tail.log test-tail.log; do git show origin/ci-results:$d/$f 2>/dev/null | grep -E "^e: |What went wrong|FAILED|AssertionError|Exception" -A2 | head -${1:-50}; done
git show origin/ci-results:$d --name-only 2>/dev/null | head
