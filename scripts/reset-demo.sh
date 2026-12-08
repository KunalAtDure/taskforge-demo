#!/usr/bin/env bash
# Between rehearsals: close factory PRs, delete factory branches, put the demo issue back to To Do.
# Needs the GitHub CLI (gh auth login). Usage: scripts/reset-demo.sh <issue-number> [owner/repo]
set -euo pipefail
issue="${1:?Usage: scripts/reset-demo.sh <issue-number> [owner/repo]}"
repo="${2:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}"
for pr in $(gh pr list -R "$repo" --state open --json number,headRefName --jq '.[] | select(.headRefName | startswith("factory/")) | .number'); do
  gh pr close "$pr" -R "$repo" --comment "Closed by reset-demo.sh (rehearsal)" --delete-branch
done
for br in $(gh api "repos/$repo/branches" --paginate --jq '.[].name | select(startswith("factory/"))'); do
  gh api -X DELETE "repos/$repo/git/refs/heads/$br" >/dev/null
done
gh issue reopen "$issue" -R "$repo" >/dev/null 2>&1 || true
for l in factory:in-progress factory:review factory:failed status:in-progress status:done; do
  gh issue edit "$issue" -R "$repo" --remove-label "$l" >/dev/null 2>&1 || true
done
gh issue edit "$issue" -R "$repo" --add-label factory:ready --add-label status:todo >/dev/null
git worktree prune
echo "Issue #$issue is back in To Do with factory:ready; no factory branches or PRs remain."
