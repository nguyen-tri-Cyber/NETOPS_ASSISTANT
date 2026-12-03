"""Local product build and PostgreSQL backup/restore without shell pipelines or secret output."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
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
    p = commands.add_parser('export-check-logs')
    p.add_argument('--container', required=True)
    p.add_argument('--output', default=str(ROOT / 'data' / 'device-logs'))
    p.set_defaults(run=export_check_logs)
    args = parser.parse_args()
    args.run(args)


if __name__ == '__main__':
    main()
