#!/usr/bin/env bash
# One-time GitHub repository configuration (idempotent). Needs: gh auth login (repo admin).
#   bash scripts/github_setup.sh owner/name
set -euo pipefail
REPO="${1:?usage: github_setup.sh owner/name}"
ME=$(gh api user --jq .login)
MY_ID=$(gh api user --jq .id)

echo "== Actions: GITHUB_TOKEN read-only by default, may open PRs (CT release PRs)"
gh api -X PUT "repos/$REPO/actions/permissions/workflow" \
  -f default_workflow_permissions=read -F can_approve_pull_request_reviews=true >/dev/null

echo "== Environment 'production' with required reviewer $ME (gates the release branch update)"
gh api -X PUT "repos/$REPO/environments/production" --input - >/dev/null <<EOF
{"reviewers":[{"type":"User","id":$MY_ID}],"deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}
EOF
gh api -X POST "repos/$REPO/environments/production/deployment-branch-policies" \
  -f name=main -f type=branch >/dev/null 2>&1 || true

echo "== Branch protection on main: PR required, status check ci-ok required"
gh api -X PUT "repos/$REPO/branches/main/protection" --input - >/dev/null <<'EOF'
{
  "required_status_checks": {"strict": true, "checks": [{"context": "ci-ok"}]},
  "enforce_admins": true,
  "required_pull_request_reviews": {"required_approving_review_count": 0, "dismiss_stale_reviews": true},
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "required_conversation_resolution": false
}
EOF
echo "done. Remaining manual step: make the GHCR package public after the first image push"
echo "  https://github.com/users/$ME/packages/container/package/$(basename "$REPO" | tr '[:upper:]' '[:lower:]') -> Package settings -> Change visibility"
