#!/usr/bin/env bash
# usage: tools/commit_state.sh "commit message" BRANCH
# Commits state/processed.json; on a push race it re-merges the ledger on top of the latest branch and retries.
set -u
MSG="$1"; BRANCH="$2"
git config user.name "shorts-bot"
git config user.email "shorts-bot@users.noreply.github.com"
cp state/processed.json /tmp/mine.json
for i in 1 2 3 4 5; do
  git fetch -q origin "$BRANCH"
  git reset -q --hard "origin/$BRANCH"
  python tools/merge_state.py /tmp/mine.json state/processed.json
  git add state/processed.json
  git diff --cached --quiet && { echo "ledger already up to date"; exit 0; }
  git commit -q -m "$MSG"
  git push -q origin "HEAD:$BRANCH" && { echo "ledger pushed"; exit 0; }
  echo "push failed (try $i), retrying"; sleep $((i*3))
done
echo "could not push ledger" >&2
exit 1
