#!/usr/bin/env bash
# Run from the VPS. The registry and release identity are verified before rollout.
set -euo pipefail
umask 077

[[ $# -ge 3 ]] || {
  printf 'Usage: %s OWNER/REPO PROJECT_DIR STATE_DIR [COMPOSE_OVERLAY ...]\n' "$0" >&2
  exit 2
}
repo=$1
project_dir=$2
state_dir=$(realpath -e -- "$3")
shift 3
[[ "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]
package="ghcr.io/${repo,,}"

exec 8>"$state_dir/pull.lock"
flock -n 8 || exit 0
scratch=$(mktemp -d "$state_dir/pull-XXXXXXXX")
trap 'rm -f -- "$scratch/api-error" "$scratch/release.json" "$scratch/attempt"; rmdir -- "$scratch"' EXIT

main_commit() {
  gh api "repos/$repo/git/ref/heads/main" --jq .object.sha
}

commit=$(main_commit)
[[ "$commit" =~ ^[0-9a-f]{40}$ ]]
version="build-$commit"
if ! release=$(gh api "repos/$repo/releases/tags/$version" 2>"$scratch/api-error"); then
  if grep -Fq '(HTTP 404)' "$scratch/api-error"; then
    exit 0
  fi
  cat "$scratch/api-error" >&2
  exit 1
fi
jq -e '.draft == false and .prerelease == false' <<<"$release" >/dev/null
gh release download "$version" --repo "$repo" --pattern release.json --dir "$scratch"
image=$(jq -er --arg version "$version" --arg commit "$commit" --arg prefix "$package@" '
  select(.version == $version and .commit == $commit)
  | .image | select(startswith($prefix) and (ltrimstr($prefix) | test("^sha256:[0-9a-f]{64}$")))
' "$scratch/release.json")

if [[ -f "$state_dir/current.env" ]] && grep -Fxq "NETOPS_IMAGE=$image" "$state_dir/current.env"; then
  exit 0
fi
if [[ -f "$state_dir/auto-attempted" ]] && grep -Fxq "$image" "$state_dir/auto-attempted"; then
  exit 0
fi
gh attestation verify "oci://$image" --repo "$repo" \
  --signer-workflow "$repo/.github/workflows/release.yml" \
  --source-ref refs/heads/main --source-digest "$commit" --deny-self-hosted-runners
[[ "$(main_commit)" == "$commit" ]] || exit 0

# Record an attempt before rollout. A failed image is retried by an operator
# or superseded by a new release, avoiding a recurring failed rollout.
printf '%s\n' "$image" > "$scratch/attempt"
mv -f -- "$scratch/attempt" "$state_dir/auto-attempted"
SSH_ORIGINAL_COMMAND=${image##*@} /usr/local/sbin/netops-release "$project_dir" "$state_dir" "$package" "$@"
