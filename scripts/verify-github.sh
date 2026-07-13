#!/usr/bin/env bash
set -euo pipefail

repo="${GITHUB_REPOSITORY:-1-Xenon/aws-capstone}"
branch="${GITHUB_BRANCH:-main}"

protection="$(gh api "repos/$repo/branches/$branch/protection")"
rg -q '"enabled":true' <<<"$protection" || {
  echo "Branch protection response did not contain an enabled control" >&2
  exit 1
}
gh api "repos/$repo/branches/$branch" --jq \
  '{branch:.name, protected:.protected, sha:.commit.sha}'

