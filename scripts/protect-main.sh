#!/usr/bin/env bash
# Require the independent checks and one human approval on main. Usage: scripts/protect-main.sh owner/repo
set -euo pipefail
repo="${1:?owner/repo}"
gh api -X PUT "repos/$repo/branches/main/protection" --input - >/dev/null <<JSON
{
  "required_status_checks": { "strict": false, "contexts": ["scope-guard", "workboard-checks", "acceptance"] },
  "enforce_admins": false,
  "required_pull_request_reviews": { "required_approving_review_count": 1 },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
echo "main on $repo now requires scope-guard, workboard-checks, acceptance and one approving review."
