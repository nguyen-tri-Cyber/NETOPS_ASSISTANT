#!/usr/bin/env bash
# One-time setup on the Compose host. Run as root from the delivery bundle.
set -euo pipefail
umask 077

fail() {
  printf 'Setup failed: %s\n' "$*" >&2
  exit 1
}

[[ $# == 1 && $EUID == 0 ]] || fail 'Usage: sudo bash install-pull-release.sh OWNER/REPO'
repo=$1
[[ "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || fail 'Use OWNER/REPO.'
for tool in docker gh jq python3 flock systemctl; do
  command -v "$tool" >/dev/null || fail "Install $tool before continuing."
done
gh_help=$(gh attestation verify --help) || fail 'Install GitHub CLI with attestation verification.'
[[ "$gh_help" == *--source-digest* && "$gh_help" == *--deny-self-hosted-runners* ]] \
  || fail 'Update GitHub CLI to a version that verifies the source commit and runner.'

container=$(docker ps --quiet --filter label=com.docker.compose.project=netops-product \
  --filter label=com.docker.compose.service=monitor-api)
[[ "$container" =~ ^[a-f0-9]{12,64}$ ]] || fail 'Expected one running netops-product monitor-api.'
project_dir=$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$container")
config_files=$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.config_files"}}' "$container")
IFS=, read -r -a files <<<"$config_files"
[[ -f "$project_dir/.env" && ${#files[@]} -gt 0 ]] || fail 'Could not locate the live Compose files and .env.'
compose=(docker compose -p netops-product --project-directory "$project_dir" --env-file "$project_dir/.env")
for file in "$project_dir" "${files[@]}"; do
  [[ "$file" =~ ^/[A-Za-z0-9_./-]+$ ]] || fail "Use absolute Compose paths with letters, digits, dots, dashes or underscores."
done
for file in "${files[@]}"; do
  [[ -f "$file" ]] || fail "Missing live Compose file: $file"
  compose+=(-f "$file")
done
"${compose[@]}" config --quiet
[[ ! -e /etc/systemd/system/netops-release-pull.service ]] || fail 'A pull deployment service is already installed.'
bundle=$(dirname -- "$(realpath -e -- "$0")")
for file in release.sh pull-release.sh netops-release-pull.timer; do
  [[ -f "$bundle/$file" ]] || fail "Missing installer companion: $file"
done

read -r -s -p 'GitHub token with read:packages: ' token
printf '\n'
[[ "$token" =~ ^[A-Za-z0-9_]+$ ]] || fail 'Token input is invalid.'
GH_TOKEN="$token" gh api "repos/$repo" --jq .full_name >/dev/null
username=$(GH_TOKEN="$token" gh api user --jq .login)
printf '%s' "$token" | docker login ghcr.io --username "$username" --password-stdin

install -d -m 0700 /var/lib/netops-release /etc/netops-release
printf 'GH_TOKEN=%s\nNETOPS_COMPOSE_FILE=%s\n' "$token" "${files[0]}" > /etc/netops-release/github.env
unset token
install -m 0755 "$bundle/release.sh" /usr/local/sbin/netops-release
install -m 0755 "$bundle/pull-release.sh" /usr/local/sbin/netops-pull-release
install -m 0644 "$bundle/netops-release-pull.timer" /etc/systemd/system/netops-release-pull.timer
{
  cat <<'UNIT'
[Unit]
Description=Pull a verified NETOPS_ASSISTANT release
After=network-online.target docker.service
Wants=network-online.target
Requires=docker.service

[Service]
Type=oneshot
EnvironmentFile=/etc/netops-release/github.env
TimeoutStartSec=30min
UNIT
  printf 'ExecStart=/usr/local/sbin/netops-pull-release %s %s /var/lib/netops-release' "$repo" "$project_dir"
  if [[ ${#files[@]} -gt 1 ]]; then
    printf ' %s' "${files[@]:1}"
  fi
  printf '\n'
} > /etc/systemd/system/netops-release-pull.service
chmod 0644 /etc/systemd/system/netops-release-pull.service
systemctl daemon-reload
systemctl enable --now netops-release-pull.timer
printf 'VPS pull timer enabled. Inspect with: journalctl -u netops-release-pull.service\n'
