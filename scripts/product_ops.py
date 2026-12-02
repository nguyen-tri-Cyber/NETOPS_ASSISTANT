"""Local product build and PostgreSQL backup/restore without shell pipelines or secret output."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def docker(*args, **kwargs):
    return subprocess.run(['docker', *args], check=True, cwd=ROOT, **kwargs)


def build(args):
    # Dependency installation cannot be silently skipped when requirements changed.
    expected = hashlib.sha256((ROOT / 'requirements.txt').read_bytes()).hexdigest()
    actual = docker('run', '--rm', '--network', 'none', '--pull=never', args.cached_base,
        'python', '-c', "import hashlib;print(hashlib.sha256(open('/app/requirements.txt','rb').read()).hexdigest())",
        capture_output=True, text=True).stdout.strip()
    if actual != expected:
        raise SystemExit('Cached image dependencies differ: build infra/Dockerfile with network access first.')
    docker('build', '--pull=false', '--network=none', '-f', 'infra/Dockerfile.cached',
           '--build-arg', 'NETOPS_CACHED_BASE=' + args.cached_base, '-t', args.image, '.')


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('build-cached')
    p.add_argument('--cached-base', required=True)
    p.add_argument('--image', default='netops-product:local')
    p.set_defaults(run=build)
    p = commands.add_parser('backup')
    p.add_argument('--container', required=True)
    p.add_argument('--output', required=True)
    p.set_defaults(run=backup)
    p = commands.add_parser('restore-empty')
    p.add_argument('--container', required=True)
    p.add_argument('--input', required=True)
    p.set_defaults(run=restore)
    args = parser.parse_args()
    args.run(args)


if __name__ == '__main__':
    main()
