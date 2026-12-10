#!/usr/bin/env bash
# A read-only inventory. Run on the VPS as its existing administrator.
set -euo pipefail

if (( EUID != 0 )); then
    echo 'Run via sudo using the existing administrator account.' >&2
    exit 1
fi
project=${1:-netops-product}
connection=${2:-}
printf '\n== Effective SSH policy ==\n'
/usr/sbin/sshd -T | grep -E '^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication|usedns) '
if [[ -n $connection ]]; then
    read -r src _ dst port <<< "$connection"
    /usr/sbin/sshd -T -C "user=root,host=$src,addr=$src,laddr=$dst,lport=$port" |
        grep -E '^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication) ' |
        sed 's/^/root for current connection: /'
fi

printf '\n== Docker runtime and image digests ==\n'
mapfile -t containers < <(docker ps -q --filter "label=com.docker.compose.project=$project")
if (( ${#containers[@]} == 0 )); then
    echo "No running containers for project $project." >&2
    exit 1
fi
docker inspect "${containers[@]}" | python3 -c '
import json, re, sys
for c in json.load(sys.stdin):
    s = c["Config"]["Labels"].get("com.docker.compose.service")
    h = c["HostConfig"]
    print(s, "image_ref=", c["Config"]["Image"], "image_id=", c["Image"],
          "cpus=", h["NanoCpus"] / 1e9, "memory_bytes=", h["Memory"], "pids=", h["PidsLimit"],
          "oom=", c["State"]["OOMKilled"], "restarts=", c["RestartCount"],
          "logging=", h["LogConfig"]["Type"],
          {k:v for k,v in h["LogConfig"]["Config"].items() if k in ("max-size", "max-file")})
    if s == "monitor-api":
        command = " ".join(c["Config"].get("Cmd") or [])
        flag = re.search(r"--forwarded-allow-ips(?:=|\s+)([\w:.*,/-]+)", command)
        print("forwarded_allow_ips=", flag.group(1) if flag else "flag absent",
              "network_gateways=", {n: v["Gateway"] for n, v in c["NetworkSettings"]["Networks"].items()})
'
mapfile -t images < <(docker inspect -f '{{.Image}}' "${containers[@]}" | sort -u)
docker image inspect -f '{{.Id}} {{.Os}}/{{.Architecture}} {{json .RepoDigests}}' "${images[@]}"

printf '\n== Python packages of running application image ==\n'
api=$(docker ps -q --filter "label=com.docker.compose.project=$project" --filter label=com.docker.compose.service=monitor-api)
if [[ $api && $api != *$'\n'* ]]; then
    docker exec "$api" python -c 'import importlib.metadata as m; print(*sorted("{}=={}".format(d.metadata["Name"], d.version) for d in m.distributions()), sep="\n")'
    docker exec "$api" dpkg-query -W -f='${Package} ${Version}\n' libc6 openssl libssl3t64 || true
fi

printf '\n== Caddy active proxy settings ==\n'
if ! curl --fail --silent --max-time 3 http://127.0.0.1:2019/config/ | python3 -c '
import json, sys

def visit(value):
    if isinstance(value, dict):
        if value.get("handler") == "reverse_proxy":
            print("reverse_proxy", [x.get("dial") for x in value.get("upstreams", [])],
                  "request_header_operations", sorted(value.get("headers", {}).get("request", {})))
        if "trusted_proxies" in value:
            proxies = value["trusted_proxies"]
            print("trusted_proxies", proxies.get("source"), proxies.get("ranges", []))
        for child in value.values():
            visit(child)
    if isinstance(value, list):
        for child in value:
            visit(child)

visit(json.load(sys.stdin))
'; then
    echo 'Caddy admin API could not be read.'
fi

printf '\n== Backup and database inventory ==\n'
db=$(docker ps -q --filter "label=com.docker.compose.project=$project" --filter label=com.docker.compose.service=monitor-db)
if [[ ! $db || $db == *$'\n'* ]]; then
    echo 'Could not identify a single production PostgreSQL container.' >&2
    exit 1
fi
systemctl show netops-backup.timer -p LastTriggerUSec -p NextElapseUSecRealtime
if [[ -r /usr/local/sbin/netops-backup ]]; then
    bash -n /usr/local/sbin/netops-backup && echo 'backup_script_syntax=ok'
fi
latest=$(find /var/backups/netops -maxdepth 1 -type f -printf '%T@ %p\n' |
    sort -nr | awk '!found && /\.(dump|backup|sql|sql\.gz|pgdump)$/ {sub(/^[^ ]+ /, ""); print; found=1}')
if [[ -n $latest && -s $latest ]]; then
    stat -c 'mode=%a owner=%U bytes=%s modified=%y file=%n' "$latest"
    sha256sum -- "$latest"
    if toc=$(docker exec -i "$db" pg_restore --list < "$latest" 2>/dev/null); then
        printf '%s\n' "$toc" | awk '/ TABLE / && !/ TABLE DATA / {n++} END {print "archive_tables=" n+0}'
    else
        echo 'pg_restore could not read the archive TOC. Check format before marking verification passed.'
    fi
else
    echo 'No nonempty PostgreSQL dump matched the backup directory.'
fi
docker exec -e PGOPTIONS='-c default_transaction_read_only=on' "$db" \
    psql -X -v ON_ERROR_STOP=1 -U netops -d netops -Atc "
    SELECT 'server=' || current_setting('server_version');
    SELECT 'migration=' || version_num FROM alembic_version;
    SELECT 'non_template_databases=' || count(*) FROM pg_database WHERE NOT datistemplate;
    SELECT 'extra_database=' || datname FROM pg_database
    WHERE NOT datistemplate AND datname NOT IN ('netops','postgres') ORDER BY datname;"
