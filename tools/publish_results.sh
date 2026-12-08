#!/usr/bin/env bash
# Usage: tools/publish_results.sh <name> <file...>   Pushes files to branch ci-results under <name>/ (builder cannot download logs).
set -u
name="$1"; shift
tmp=$(mktemp -d); for f in "$@"; do [ -f "$f" ] && cp "$f" "$tmp/"; done
git config user.name ci; git config user.email ci@users.noreply.github.com
git fetch -q origin ci-results 2>/dev/null
if git rev-parse -q --verify origin/ci-results >/dev/null; then git checkout -q -B ci-results origin/ci-results; else git checkout -q --orphan ci-results; git rm -rfq . 2>/dev/null || true; fi
mkdir -p "$name" && cp "$tmp"/* "$name/" 2>/dev/null
git add -A "$name" && git commit -qm "results $name" && git push -q origin ci-results || echo "publish failed"
