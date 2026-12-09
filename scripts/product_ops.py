"""Local product build and PostgreSQL backup/restore without shell pipelines or secret output."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]


def docker(*args, **kwargs):
    return subprocess.run(['docker', *args], check=True, cwd=ROOT, **kwargs)




def backup(args):
    target = Path(args.output).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise SystemExit('Backup already exists; choose a new output path.')
    # Binary streams remain binary on Windows; no PowerShell redirection corruption.
    with target.open('xb') as stream:
        docker('exec', args.container, 'pg_dump', '-U', 'netops', '-d', 'netops', '-Fc', stdout=stream)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix(target.suffix + '.json').write_text(json.dumps({
        'source': args.container, 'sha256': digest, 'bytes': target.stat().st_size}, indent=2), encoding='utf-8')
    print(json.dumps({'backup': str(target), 'sha256': digest, 'bytes': target.stat().st_size}))


def restore(args):
    source = Path(args.input).resolve()
    manifest = json.loads(source.with_suffix(source.suffix + '.json').read_text(encoding='utf-8'))
    if hashlib.sha256(source.read_bytes()).hexdigest() != manifest['sha256']:
        raise SystemExit('Backup checksum mismatch.')
    count = docker('exec', args.container, 'psql', '-U', 'netops', '-d', 'netops', '-Atc',
        "select count(*) from information_schema.tables where table_schema='public'",
        capture_output=True, text=True).stdout.strip()
    if count != '0':
        raise SystemExit('Restore requires an empty target database; existing data will not be overwritten.')
    with source.open('rb') as stream:
        docker('exec', '-i', args.container, 'pg_restore', '-U', 'netops', '-d', 'netops',
               '--single-transaction', '--exit-on-error', '--no-owner', '--no-privileges', stdin=stream)
    print('Restored verified backup into empty database.')


def provision_tools_token(args):
    target = Path(args.env_file)
    if target.is_symlink() or not target.is_file():
        raise SystemExit('Provide an existing regular .env file.')
    if os.name == 'posix' and target.stat().st_mode & 0o077:
        raise SystemExit('Set the .env permissions to 600 before provisioning.')
    original = target.read_bytes()
    pattern = re.compile(rb'^[ \t]*(?:export[ \t]+)?NETOPS_TOOLS_TOKEN[ \t]*=([^\r\n]*)', re.MULTILINE)
    entries = list(pattern.finditer(original))
    if len(entries) > 1:
        raise SystemExit('Resolve duplicate NETOPS_TOOLS_TOKEN entries before provisioning.')
    existing = entries[0].group(1).strip() if entries else b''
    if existing and not existing.startswith(b'#'):
        if not re.fullmatch(rb'[0-9a-f]{64}', existing):
            raise SystemExit('The existing token needs a coordinated rotation.')
        print('NETOPS_TOOLS_TOKEN is already configured.')
        return

    line = b'NETOPS_TOOLS_TOKEN=' + secrets.token_hex(32).encode('ascii')
    if entries:
        updated = pattern.sub(line, original, count=1)
    else:
        newline = b'\r\n' if b'\r\n' in original else b'\n'
        separator = newline if original and not original.endswith(b'\n') else b''
        updated = original + separator + line + newline
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix='.env.', dir=target.parent, delete=False) as tmp:
            temporary = Path(tmp.name)
            tmp.write(updated)
        os.replace(temporary, target)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
    print('NETOPS_TOOLS_TOKEN was provisioned.')


def export_check_logs(args):
    """Export dated snapshots of real checks, without device hosts or secrets."""
    query = """SELECT COALESCE(json_agg(row_to_json(t)), '[]'::json) FROM (
        SELECT c.device_id,c.id,c.checked_at,c.ok,c.latency_ms,c.http_status,c.error_code
        FROM devices d JOIN LATERAL (
            SELECT * FROM check_results WHERE device_id=d.id ORDER BY id DESC LIMIT 10
        ) c ON TRUE WHERE d.enabled AND d.authorized ORDER BY c.device_id,c.id DESC
    ) t"""
    result = docker('exec', args.container, 'psql', '-U', 'netops', '-d', 'netops',
                    '-Atc', query, capture_output=True, text=True)
    rows = json.loads(result.stdout)
    grouped = {}
    for row in rows:
        grouped.setdefault(str(row['device_id']), []).append(row)
    target = Path(args.output).resolve()
    target.mkdir(parents=True, exist_ok=True)
    mapping = {}
    for device_id, checks in grouped.items():
        log_id = f'measurement-{int(device_id)}'
        metadata = {'source': 'postgresql.check_results', 'kind': 'snapshot',
                    'exported_at': datetime.now(timezone.utc).isoformat()}
        lines = [json.dumps(metadata), *(json.dumps(row) for row in checks)]
        (target / f'{log_id}.log').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        mapping[device_id] = log_id
    print(json.dumps({'device_log_sources': mapping, 'kind': 'measured snapshots'}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('backup')
    p.add_argument('--container', required=True)
    p.add_argument('--output', required=True)
    p.set_defaults(run=backup)
    p = commands.add_parser('restore-empty')
    p.add_argument('--container', required=True)
    p.add_argument('--input', required=True)
    p.set_defaults(run=restore)
    p = commands.add_parser('provision-tools-token')
    p.add_argument('--env-file', default=str(ROOT / '.env'))
    p.set_defaults(run=provision_tools_token)
    p = commands.add_parser('export-check-logs')
    p.add_argument('--container', required=True)
    p.add_argument('--output', default=str(ROOT / 'data' / 'device-logs'))
    p.set_defaults(run=export_check_logs)
    args = parser.parse_args()
    args.run(args)


if __name__ == '__main__':
    main()
