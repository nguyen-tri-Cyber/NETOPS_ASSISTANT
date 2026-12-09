#!/usr/bin/env bash
# Forced SSH command for an existing NetOps Compose installation.
set -euo pipefail
umask 077

fail() {
  printf 'Deployment failed: %s\n' "$*" >&2
  exit 1
}

[[ $# -ge 3 ]] || fail 'Required: project directory, state directory, GHCR package, and optional Compose overlays.'
project_dir=$(realpath -e -- "$1")
state_dir=$(realpath -e -- "$2")
package=$3
shift 3
digest=${SSH_ORIGINAL_COMMAND:-}
[[ "$package" =~ ^ghcr\.io/[a-z0-9][a-z0-9_.-]*/[a-z0-9][a-z0-9_.-]*$ ]] || fail 'Invalid configured package.'
[[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || fail 'Expected one sha256 digest.'
candidate="$package@$digest"

exec 9>"$state_dir/deploy.lock"
flock -n 9 || fail 'Another deployment is running.'

compose_file=${NETOPS_COMPOSE_FILE:-"$project_dir/compose.yaml"}
compose=(docker compose -p netops-product --project-directory "$project_dir"
  --env-file "$project_dir/.env" -f "$compose_file")
for overlay in "$@"; do
  compose+=(-f "$overlay")
done

stack() {
  local image=$1
  shift
  NETOPS_IMAGE="$image" "${compose[@]}" "$@"
}

dependencies=(llm tools agent)
workers=(monitor-worker monitor-notify monitor-mcp)
for service in chatgpt-mcp tls-edge; do
  active=$(stack "$candidate" ps --status running --quiet "$service" 2>/dev/null) || continue
  if [[ -n "$active" ]]; then
    workers+=("$service")
  fi
done
services=("${dependencies[@]}" monitor-api "${workers[@]}")

# Keep host-managed overrides, and require every active application service
# to take its image from NETOPS_IMAGE.
stack "$candidate" config --format json | python3 -c '
import json
import sys
services = json.load(sys.stdin)["services"]
image, *names = sys.argv[1:]
for name in names:
    if services.get(name, {}).get("image") != image:
        sys.exit(f"{name} must use the deployment image via NETOPS_IMAGE")
' "$candidate" "${services[@]}"

running_container() {
  local id
  id=$(stack "$candidate" ps --status running --quiet "$1") || return 1
  [[ "$id" =~ ^[0-9a-f]{12,64}$ ]] || {
    printf 'Expected one running container for %s.\n' "$1" >&2
    return 1
  }
  printf '%s\n' "$id"
}

db=$(running_container monitor-db)
previous_id=
for service in "${services[@]}"; do
  container=$(running_container "$service")
  service_image=$(docker inspect --format '{{.Image}}' "$container")
  [[ -z "$previous_id" || "$service_image" == "$previous_id" ]] || fail 'Running application images differ.'
  previous_id=$service_image
done

db_revision() {
  docker exec "$db" psql -X -U netops -d netops -At -v ON_ERROR_STOP=1 \
    -c 'SELECT version_num FROM alembic_version'
}

previous_revision=$(db_revision)
[[ "$previous_revision" =~ ^[A-Za-z0-9_-]+$ ]] || fail 'Expected a single PostgreSQL migration revision.'
docker image pull "$candidate"
candidate_revision=$(docker run --rm --network none --entrypoint python "$candidate" -c '
import sys
from alembic.config import Config
from alembic.script import ScriptDirectory
scripts = ScriptDirectory.from_config(Config("/app/alembic.ini"))
head = scripts.get_current_head()
if sys.argv[1] not in {revision.revision for revision in scripts.walk_revisions()}:
    sys.exit("The image does not support the current database revision")
print(head)
' "$previous_revision")
[[ "$candidate_revision" =~ ^[A-Za-z0-9_-]+$ ]] || fail 'Expected a single image migration head.'

backup=$(mktemp -d "$state_dir/backup-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")
rollback_image="netops-product:${backup##*/}"
rollback_image=${rollback_image,,}
docker image tag "$previous_id" "$rollback_image"
docker exec "$db" pg_dump -U netops -d netops -Fc > "$backup/netops.dump"
[[ -s "$backup/netops.dump" ]]
(cd "$backup" && sha256sum netops.dump > netops.dump.sha256)
docker exec -i "$db" pg_restore --list < "$backup/netops.dump" > "$backup/restore.toc"
printf 'NETOPS_IMAGE=%s\n' "$rollback_image" > "$backup/previous.env"
printf 'NETOPS_IMAGE=%s\n' "$candidate" > "$backup/image.env"
printf 'Database backup verified at %s\n' "$backup"

rollout() {
  local image=$1
  local up=(up -d --no-deps --no-build --pull never --wait --wait-timeout 150)
  stack "$image" "${up[@]}" "${dependencies[@]}" \
    && stack "$image" "${up[@]}" monitor-api \
    && stack "$image" "${up[@]}" "${workers[@]}" \
    && stack "$image" exec -T monitor-api python -c \
      "import httpx; r = httpx.get('http://127.0.0.1:8010/health', timeout=5, trust_env=False); r.raise_for_status(); assert r.json()['status'] == 'ok'"
}

if rollout "$candidate" && [[ "$(db_revision)" == "$candidate_revision" ]] \
  && mv -f -- "$backup/image.env" "$state_dir/current.env"; then
  printf 'Deployed %s at migration %s\n' "$candidate" "$candidate_revision"
  exit 0
fi

if [[ "$candidate_revision" == "$previous_revision" && "$(db_revision)" == "$previous_revision" ]]; then
  if rollout "$rollback_image"; then
    install -m 600 -- "$backup/previous.env" "$backup/image.env"
    mv -f -- "$backup/image.env" "$state_dir/current.env"
    fail "Previous image restored. Backup: $backup"
  fi
fi

fail "Operator recovery required. Database backup and previous image reference: $backup"
