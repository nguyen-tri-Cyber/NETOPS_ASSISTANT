"""Generate test PKI certificates for Group 5 TLS security demonstrations.

Creates a self-contained test CA and four server certificate profiles under
`infra/tls_demo/certs/` (gitignored so private keys are never committed):
  1. valid            - Signed by test CA with SAN DNS:localhost, DNS:netops.local, IP:127.0.0.1
  2. wrong_host       - Signed by test CA with SAN DNS:wrong.example.local (hostname mismatch)
  3. untrusted_server - Signed by an untrusted rogue CA with valid localhost SAN (untrusted CA)
  4. expired_server   - Signed by test CA with validity window in the past (expired cert)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CERTS_DIR = BASE_DIR / "certs"


def find_openssl() -> str:
    """Locate the OpenSSL binary on PATH or standard Windows install paths."""
    env_bin = os.environ.get("OPENSSL_BIN")
    if env_bin and Path(env_bin).is_file():
        return env_bin

    found = shutil.which("openssl")
    if found:
        return found

    windows_candidates = [
        Path(r"C:\Program Files\Git\usr\bin\openssl.exe"),
        Path(r"C:\Program Files (x86)\Git\usr\bin\openssl.exe"),
        Path(r"C:\Program Files\OpenSSL-Win64\bin\openssl.exe"),
        Path(r"C:\Program Files\OpenSSL\bin\openssl.exe"),
    ]
    for candidate in windows_candidates:
        if candidate.is_file():
            return str(candidate)

    raise FileNotFoundError(
        "OpenSSL executable not found. Install OpenSSL or Git for Windows, "
        "or set OPENSSL_BIN=/path/to/openssl."
    )


def run_openssl(openssl_bin: str, args: list[str], cwd: Path) -> str:
    """Run an OpenSSL subcommand and return stdout, raising on failure."""
    # Prevent Git Bash MSYS path conversion when passing /CN=... subjects on Windows.
    env = {**os.environ, "MSYS_NO_PATHCONV": "1", "MSYS2_ARG_CONV_EXCL": "*"}
    proc = subprocess.run(
        [openssl_bin, *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"OpenSSL failed (exit {proc.returncode}): {' '.join(args)}\n"
            f"stderr: {proc.stderr.strip()}"
        )
    return proc.stdout.strip()


def _write_ext_file(path: Path, san_entries: str) -> None:
    content = (
        "basicConstraints = CA:FALSE\n"
        "keyUsage = critical, digitalSignature, keyEncipherment\n"
        "extendedKeyUsage = serverAuth\n"
        f"subjectAltName = {san_entries}\n"
    )
    path.write_text(content, encoding="utf-8")


def _write_ca_config(path: Path, certs_dir: Path) -> None:
    ca_dir = certs_dir / "_ca_state"
    ca_dir.mkdir(parents=True, exist_ok=True)
    newcerts_dir = ca_dir / "newcerts"
    newcerts_dir.mkdir(parents=True, exist_ok=True)
    index_file = ca_dir / "index.txt"
    serial_file = ca_dir / "serial"
    index_file.write_text("", encoding="utf-8")
    serial_file.write_text("1000\n", encoding="utf-8")

    # OpenSSL config expects forward slashes on Windows.
    def posix(p: Path) -> str:
        return p.resolve().as_posix()

    config = f"""[ca]
default_ca = CA_default

[CA_default]
dir               = {posix(ca_dir)}
certs             = {posix(ca_dir)}
new_certs_dir     = {posix(newcerts_dir)}
database          = {posix(index_file)}
serial            = {posix(serial_file)}
private_key       = {posix(certs_dir / 'ca.key')}
certificate       = {posix(certs_dir / 'ca.crt')}
default_md        = sha256
preserve          = no
policy            = policy_loose
unique_subject    = no

[policy_loose]
commonName              = supplied
organizationName        = optional
organizationalUnitName  = optional

[v3_server_localhost]
basicConstraints = CA:FALSE
keyUsage = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = DNS:localhost,DNS:netops.local,DNS:lab-tls,IP:127.0.0.1
"""
    path.write_text(config, encoding="utf-8")


def generate_all_certs(certs_dir: Path = DEFAULT_CERTS_DIR, quiet: bool = False) -> dict[str, Path]:
    """Generate test CA and valid/invalid server certificate profiles."""
    # Step 1: Locate OpenSSL and prepare output directory.
    openssl_bin = find_openssl()
    certs_dir.mkdir(parents=True, exist_ok=True)

    # Step 2: Generate Trusted Demo Root CA.
    ca_addext = [
        "-addext",
        "basicConstraints=critical,CA:TRUE,pathlen:0",
        "-addext",
        "keyUsage=critical,keyCertSign,cRLSign",
        "-addext",
        "subjectKeyIdentifier=hash",
    ]
    run_openssl(openssl_bin, ["genrsa", "-out", "ca.key", "2048"], certs_dir)
    run_openssl(
        openssl_bin,
        [
            "req",
            "-x509",
            "-new",
            "-nodes",
            "-key",
            "ca.key",
            "-sha256",
            "-days",
            "365",
            "-subj",
            "/O=NetOps Assistant Lab/OU=Group 5 Security/CN=NetOps-Demo-Root-CA",
            *ca_addext,
            "-out",
            "ca.crt",
        ],
        certs_dir,
    )

    # Step 3: Generate Valid Server Certificate (localhost / 127.0.0.1 / netops.local).
    valid_ext = certs_dir / "_valid.ext"
    _write_ext_file(valid_ext, "DNS:localhost,DNS:netops.local,DNS:lab-tls,IP:127.0.0.1")
    run_openssl(openssl_bin, ["genrsa", "-out", "server.key", "2048"], certs_dir)
    run_openssl(
        openssl_bin,
        [
            "req",
            "-new",
            "-key",
            "server.key",
            "-subj",
            "/O=NetOps Assistant Lab/OU=Group 5 Security/CN=localhost",
            "-out",
            "server.csr",
        ],
        certs_dir,
    )
    run_openssl(
        openssl_bin,
        [
            "x509",
            "-req",
            "-in",
            "server.csr",
            "-CA",
            "ca.crt",
            "-CAkey",
            "ca.key",
            "-CAcreateserial",
            "-out",
            "server.crt",
            "-days",
            "30",
            "-sha256",
            "-extfile",
            valid_ext.name,
        ],
        certs_dir,
    )

    # Step 4: Generate Wrong-Hostname Server Certificate (signed by trusted CA, SAN mismatch).
    wrong_ext = certs_dir / "_wrong_host.ext"
    _write_ext_file(wrong_ext, "DNS:wrong.example.local")
    run_openssl(openssl_bin, ["genrsa", "-out", "wrong_host.key", "2048"], certs_dir)
    run_openssl(
        openssl_bin,
        [
            "req",
            "-new",
            "-key",
            "wrong_host.key",
            "-subj",
            "/O=NetOps Assistant Lab/OU=Group 5 Security/CN=wrong.example.local",
            "-out",
            "wrong_host.csr",
        ],
        certs_dir,
    )
    run_openssl(
        openssl_bin,
        [
            "x509",
            "-req",
            "-in",
            "wrong_host.csr",
            "-CA",
            "ca.crt",
            "-CAkey",
            "ca.key",
            "-CAcreateserial",
            "-out",
            "wrong_host.crt",
            "-days",
            "30",
            "-sha256",
            "-extfile",
            wrong_ext.name,
        ],
        certs_dir,
    )

    # Step 5: Generate Untrusted (Rogue CA) Server Certificate (valid SAN, unknown issuer).
    run_openssl(openssl_bin, ["genrsa", "-out", "untrusted_ca.key", "2048"], certs_dir)
    run_openssl(
        openssl_bin,
        [
            "req",
            "-x509",
            "-new",
            "-nodes",
            "-key",
            "untrusted_ca.key",
            "-sha256",
            "-days",
            "365",
            "-subj",
            "/O=Untrusted Rogue Org/CN=Rogue-Demo-CA",
            *ca_addext,
            "-out",
            "untrusted_ca.crt",
        ],
        certs_dir,
    )
    run_openssl(openssl_bin, ["genrsa", "-out", "untrusted_server.key", "2048"], certs_dir)
    run_openssl(
        openssl_bin,
        [
            "req",
            "-new",
            "-key",
            "untrusted_server.key",
            "-subj",
            "/O=Untrusted Rogue Org/CN=localhost",
            "-out",
            "untrusted_server.csr",
        ],
        certs_dir,
    )
    run_openssl(
        openssl_bin,
        [
            "x509",
            "-req",
            "-in",
            "untrusted_server.csr",
            "-CA",
            "untrusted_ca.crt",
            "-CAkey",
            "untrusted_ca.key",
            "-CAcreateserial",
            "-out",
            "untrusted_server.crt",
            "-days",
            "30",
            "-sha256",
            "-extfile",
            valid_ext.name,
        ],
        certs_dir,
    )

    # Step 6: Generate Expired Server Certificate (signed by trusted CA, expired in 2020).
    ca_cnf = certs_dir / "_openssl_ca.cnf"
    _write_ca_config(ca_cnf, certs_dir)
    run_openssl(openssl_bin, ["genrsa", "-out", "expired_server.key", "2048"], certs_dir)
    run_openssl(
        openssl_bin,
        [
            "req",
            "-new",
            "-key",
            "expired_server.key",
            "-subj",
            "/O=NetOps Assistant Lab/OU=Group 5 Security/CN=localhost",
            "-out",
            "expired_server.csr",
        ],
        certs_dir,
    )
    run_openssl(
        openssl_bin,
        [
            "ca",
            "-batch",
            "-config",
            ca_cnf.name,
            "-extensions",
            "v3_server_localhost",
            "-startdate",
            "20200101000000Z",
            "-enddate",
            "20200102000000Z",
            "-in",
            "expired_server.csr",
            "-out",
            "expired_server.crt",
        ],
        certs_dir,
    )

    # Clean up temporary CSR/config helpers to keep certs_dir tidy.
    for pattern in ("*.csr", "_*.ext", "_openssl_ca.cnf", "*.srl"):
        for tmp_file in certs_dir.glob(pattern):
            tmp_file.unlink(missing_ok=True)
    ca_state_dir = certs_dir / "_ca_state"
    if ca_state_dir.exists():
        shutil.rmtree(ca_state_dir, ignore_errors=True)

    outputs = {
        "ca_cert": certs_dir / "ca.crt",
        "ca_key": certs_dir / "ca.key",
        "server_cert": certs_dir / "server.crt",
        "server_key": certs_dir / "server.key",
        "wrong_host_cert": certs_dir / "wrong_host.crt",
        "wrong_host_key": certs_dir / "wrong_host.key",
        "untrusted_cert": certs_dir / "untrusted_server.crt",
        "untrusted_key": certs_dir / "untrusted_server.key",
        "expired_cert": certs_dir / "expired_server.crt",
        "expired_key": certs_dir / "expired_server.key",
    }

    if not quiet:
        version = run_openssl(openssl_bin, ["version"], certs_dir)
        print(f"OpenSSL: {version}")
        print(f"Generated test PKI in: {certs_dir}")
        for label, cert_name in [
            ("Trusted Root CA", "ca.crt"),
            ("Valid Server Cert", "server.crt"),
            ("Wrong-Hostname Cert", "wrong_host.crt"),
            ("Untrusted CA Server Cert", "untrusted_server.crt"),
            ("Expired Server Cert", "expired_server.crt"),
        ]:
            info = run_openssl(
                openssl_bin,
                [
                    "x509",
                    "-in",
                    cert_name,
                    "-noout",
                    "-subject",
                    "-issuer",
                    "-dates",
                    "-ext",
                    "subjectAltName",
                ],
                certs_dir,
            )
            print(f"\n--- {label} ({cert_name}) ---")
            print(info)

    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Group 5 TLS demo certificates with OpenSSL.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_CERTS_DIR,
        help="Output directory for generated certificates (default: infra/tls_demo/certs).",
    )
    parser.add_argument("--quiet", action="store_true", help="Suppress certificate inspection printout.")
    args = parser.parse_args()
    generate_all_certs(certs_dir=args.out_dir, quiet=args.quiet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
