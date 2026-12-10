"""Lock runtime and CI dependencies to their CPython 3.13 Linux amd64 wheels."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
LOCK_TARGETS = (
    ("Runtime", "requirements-runtime.lock", ("requirements.txt",)),
    ("CI", "requirements-ci.lock", ("requirements.txt", "requirements-dev.txt")),
)


def lock_header(label, inputs):
    lines = [f"# {label} wheel lock for CPython 3.13 on Linux amd64."]
    for filename in inputs:
        text = (ROOT / filename).read_text(encoding="utf-8")
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        lines.append(f"# {filename} sha256: {digest}")
    return "\n".join(lines) + "\n"


def resolve_wheels(requirements_file):
    if sys.version_info[:2] != (3, 13) or sys.platform != "linux" or platform.machine() != "x86_64":
        raise SystemExit("Generate the lock on CPython 3.13 Linux amd64.")
    with TemporaryDirectory(prefix="netops-wheel-lock-") as temporary:
        report = Path(temporary) / "report.json"
        subprocess.run(
            [
                sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed",
                "--only-binary", ":all:", "--quiet", "--report", str(report),
                "-r", requirements_file,
            ],
            cwd=ROOT,
            check=True,
        )
        packages = json.loads(report.read_text(encoding="utf-8"))["install"]

    pins = []
    for package in packages:
        metadata = package["metadata"]
        name = re.sub(r"[-_.]+", "-", metadata["name"]).lower()
        extras = sorted(package.get("requested_extras", ()))
        if extras:
            name += f"[{','.join(extras)}]"
        digest = package["download_info"]["archive_info"]["hashes"]["sha256"]
        pins.append(f"{name}=={metadata['version']} --hash=sha256:{digest}")
    return "\n".join(sorted(pins)) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check the input file fingerprints")
    args = parser.parse_args()
    for label, lock_filename, inputs in LOCK_TARGETS:
        lock = ROOT / lock_filename
        header = lock_header(label, inputs)
        if args.check:
            if not lock.is_file() or not lock.read_text(encoding="utf-8").startswith(header):
                raise SystemExit(f"{lock_filename} is missing or out of date. See docs/CI_CD.md.")
        else:
            lock.write_text(header + resolve_wheels(inputs[-1]), encoding="utf-8", newline="\n")
