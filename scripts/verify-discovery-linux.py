"""Run isolated simulator regression on the production image and sample its resources."""
import importlib.metadata
import json
from pathlib import Path
import subprocess
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]


def main():
    packages=['pytest','snmpsim','pysmi','iniconfig','packaging','pluggy','pygments','ply','Jinja2',
        'MarkupSafe','requests','urllib3','charset-normalizer','certifi','idna']
    pinned=[name+'=='+importlib.metadata.version(name) for name in packages]
    container='netops-discovery-test-'+uuid.uuid4().hex
    output=ROOT/'backups'/'discovery-linux-verification.log'
    output.parent.mkdir(exist_ok=True)
    code="""import subprocess,sys,pathlib
subprocess.run([sys.executable,'-m','pip','install','--quiet','--disable-pip-version-check','--no-deps','--target','/tmp/testdeps',*PACKAGES],check=True)
pathlib.Path('/tmp/discovery-tests-started').touch()
# Use a fresh interpreter: Python may cache the previously missing target directory.
sys.exit(subprocess.call([sys.executable,'-m','pytest','-q','-p','no:cacheprovider',
 'tests/test_discovery.py','tests/test_discovery_simulator.py','tests/test_discovery_migration.py','tests/test_snmp_simulator.py']))
""".replace('PACKAGES',repr(pinned))
    samples=[];started=time.monotonic()
    with output.open('w',encoding='utf-8') as log:
        process=subprocess.Popen(['docker','run','--rm','--name',container,
            '--mount',f'type=bind,source={ROOT / "tests"},target=/app/tests,readonly',
            '-e','PYTHONPATH=/tmp/testdeps:/app','netops-product:latest','python','-c',code],
            cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        while process.poll() is None:
            phase=subprocess.run(['docker','exec',container,'test','-f','/tmp/discovery-tests-started'],
                capture_output=True).returncode==0
            stat=subprocess.run(['docker','stats','--no-stream','--format','{{json .}}',container],capture_output=True,text=True)
            if stat.returncode==0 and stat.stdout.strip():
                try:samples.append({'phase':'tests' if phase else 'dependency_setup',
                    'elapsed_seconds':round(time.monotonic()-started,2),**json.loads(stat.stdout.strip())})
                except json.JSONDecodeError:pass
            time.sleep(1)
        code=process.wait()
    report={'exit_code':code,'elapsed_seconds':round(time.monotonic()-started,2),'test_dependencies':pinned,
        'samples':samples,'log':str(output),'isolated':True,'network':'loopback only; no production database mounted',
        'note':'Samples include Python, pytest and simulator processes; dependency setup is labelled separately. Not a campus-load benchmark.'}
    (ROOT/'backups'/'discovery-linux-resources.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(output.read_text(encoding='utf-8'))
    print(json.dumps({'exit_code':code,'samples':len(samples),'test_samples':sum(s['phase']=='tests' for s in samples)}))
    raise SystemExit(code)


if __name__=='__main__':main()
