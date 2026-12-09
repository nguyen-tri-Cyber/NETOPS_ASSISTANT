#!/usr/bin/env bash
set -euo pipefail

fail() {
  printf 'Auto PR: %s\n' "$*" >&2
  exit 1
}

[[ -n "${GH_TOKEN:-}" ]] || fail 'Configure NETOPS_PR_TOKEN in the automation environment.'
[[ "$BRANCH" =~ ^(feature|fix|security)/[A-Za-z0-9._/-]+$ ]]
[[ "$COMMIT" =~ ^[0-9a-f]{40}$ ]]
git check-ref-format "refs/heads/$BRANCH"
repo="$GITHUB_REPOSITORY"

branch_head=$(gh api "repos/$repo/git/ref/heads/$BRANCH" --jq .object.sha)
if [[ "$branch_head" != "$COMMIT" ]]; then
  printf 'Superseded push. The later commit runs its own CI.\n'
  exit 0
fi

pr=$(gh pr list --repo "$repo" --base main --head "$BRANCH" --state open \
  --json number,isCrossRepository --jq '[.[] | select(.isCrossRepository == false)] | first | .number // empty')
if [[ -z "$pr" ]]; then
  title=$(gh api "repos/$repo/commits/$COMMIT" --jq '.commit.message | split("\n")[0]')
  url=$(gh pr create --repo "$repo" --base main --head "$BRANCH" --title "$title" \
    --body 'Created automatically after branch CI passed.')
  pr=${url##*/}
fi
[[ "$pr" =~ ^[1-9][0-9]*$ ]]
printf 'PR #%s\n' "$pr"

details=$(gh pr view "$pr" --repo "$repo" --json headRefOid,isDraft,changedFiles)
if ! jq -e --arg commit "$COMMIT" '.headRefOid == $commit and .isDraft == false' <<<"$details" >/dev/null; then
  printf 'The PR is a draft or the head has moved.\n'
  exit 0
fi

# GitHub caps the list of PR files. Leave larger changes and changes to
# CI or deployment automation for a maintainer to review.
if ! jq -e '.changedFiles < 3000' <<<"$details" >/dev/null; then
  printf 'PR exceeds the automatic review scope.\n'
  exit 0
fi
files=$(gh api --paginate "repos/$repo/pulls/$pr/files" --jq '.[].filename')
if grep -Eq '^(\.github/|deploy/|scripts/(auto_pr\.sh|ci_smoke\.py|lock_ci_dependencies\.py|pull_release\.sh)$)' <<<"$files"; then
  printf 'PR changes release or CI automation. A maintainer can review and merge it.\n'
  exit 0
fi

for ((attempt = 1; attempt <= 36; attempt++)); do
  head=$(gh pr view "$pr" --repo "$repo" --json headRefOid,state --jq 'select(.state == "OPEN") | .headRefOid')
  if [[ "$head" != "$COMMIT" ]]; then
    printf 'The PR closed or the head moved.\n'
    exit 0
  fi

  ci=$(gh api -X GET "repos/$repo/actions/workflows/ci.yml/runs" \
    -f event=pull_request -f "head_sha=$COMMIT" \
    | jq -r --arg title "PR #$pr" --arg branch "$BRANCH" --arg repo "$repo" '
      [.workflow_runs[] | select(.display_title == $title and .head_branch == $branch and .head_repository.full_name == $repo)]
      | first | .conclusion // "pending"')
  sonar=$(gh api "repos/$repo/commits/$COMMIT/check-runs" \
    | jq -r --arg pr "$pr" '
      [.check_runs[] | select(.app.id == 12526 and .name == "SonarCloud Code Analysis"
        and (.details_url // "" | test("(^|[?&])pullRequest=" + $pr + "(&|$)")))]
      | first | .conclusion // "pending"')
  printf 'PR #%s — CI: %s, SonarCloud: %s\n' "$pr" "$ci" "$sonar"
  if [[ "$ci" == success && "$sonar" == success ]]; then
    gh pr merge "$pr" --repo "$repo" --squash --match-head-commit "$COMMIT"
    exit 0
  fi
  [[ "$ci" == pending || "$ci" == success ]] || fail 'PR CI failed.'
  [[ "$sonar" == pending || "$sonar" == success ]] || fail 'SonarCloud quality gate failed.'
  sleep 15
done

fail 'Timed out waiting for CI and SonarCloud. The PR remains open.'
