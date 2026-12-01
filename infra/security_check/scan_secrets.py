"""Security auditor for API keys, private keys, frontend exposure, and TLS bypasses.

Verifies Acceptance Criterion T13 and Group 5 checklist item #6:
  1. No API keys or hardcoded credentials in source, docs, or evidence files.
  2. No private keys (*.key, *.pem, *.p12, PEM headers) or .env files tracked in Git.
  3. No API keys referenced or exposed in `services/frontend/`.
  4. No TLS certificate verification bypasses in application code.

Never prints raw secret values; all findings are masked.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SKIP_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "dist",
    "logs",
}

TEXT_EXTENSIONS = {
    ".py",
    ".js",
    ".cjs",
    ".mjs",
    ".ts",
    ".tsx",
    ".html",
    ".css",
    ".json",
    ".yaml",
    ".yml",
    ".md",
    ".txt",
    ".env",
    ".example",
    ".ps1",
    ".sh",
    ".cnf",
    ".toml",
    ".ini",
    "",
}

FORBIDDEN_GIT_PATTERNS = (
    re.compile(r"(?:^|/)\.env(?:\..+)?$"),
    re.compile(r"\.(?:key|pem|p12|pfx)$", re.IGNORECASE),
)

ALLOWED_GIT_FILES = {
    ".env.example",
}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("PEM_PRIVATE_KEY", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("GOOGLE_GEMINI_API_KEY", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("OPENAI_API_KEY", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9\-_]{20,}\b")),
    ("GITHUB_TOKEN", re.compile(r"\b(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (
        "HARDCODED_SECRET_ASSIGNMENT",
        re.compile(
            r"(?i)\b(?:LLM_API_KEY|GEMINI_API_KEY|OPENAI_API_KEY|API_KEY|SECRET_KEY)\s*[:=]\s*['\"](?!\s*$|your[_-]|changeme|placeholder|dummy|fake|test|example|\$\{)[A-Za-z0-9_\-]{12,}['\"]"
        ),
    ),
]

FRONTEND_FORBIDDEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "FRONTEND_API_KEY_REFERENCE",
        re.compile(r"\b(?:LLM_API_KEY|GEMINI_API_KEY|OPENAI_API_KEY|ANTHROPIC_API_KEY)\b"),
    ),
]

TLS_BYPASS_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("TLS_VERIFY_DISABLED", re.compile(r"\bverify\s*=\s*False\b")),
    ("SSL_CERT_NONE", re.compile(r"\bCERT_NONE\b")),
    ("SSL_CHECK_HOSTNAME_DISABLED", re.compile(r"\bcheck_hostname\s*=\s*False\b")),
    ("NODE_TLS_REJECT_UNAUTHORIZED_FALSE", re.compile(r"\brejectUnauthorized\s*:\s*false\b")),
]


@dataclass
class Finding:
    severity: str
    category: str
    file: str
    line: int
    preview: str


def mask_match(value: str) -> str:
    """Redact matched text so sensitive tokens are never echoed into logs."""
    if len(value) <= 8:
        return "****"
    return f"{value[:4]}...{value[-2:]} (len={len(value)})"


def _is_git_repo(repo_root: Path) -> bool:
    return (repo_root / ".git").exists()


def _list_git_tracked_files(repo_root: Path) -> list[str]:
    if not _is_git_repo(repo_root):
        return []
    proc = subprocess.run(
        ["git", "ls-files"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def _should_skip_path(rel_parts: tuple[str, ...]) -> bool:
    if any(part in SKIP_DIRS for part in rel_parts):
        return True
    # Local gitignored test certs directory is excluded from working-tree scan
    # (Git-tracked file audit still enforces that certs/keys are never tracked).
    if len(rel_parts) >= 3 and rel_parts[:3] == ("infra", "tls_demo", "certs"):
        return True
    return False


def scan_repository(repo_root: Path = ROOT, include_git_tracked_check: bool = True) -> list[Finding]:
    """Scan a repository directory for secret leaks, private keys, and TLS bypasses."""
    findings: list[Finding] = []
    self_rel = "infra/security_check/scan_secrets.py"

    # Check 1: Forbidden files tracked in Git index.
    if include_git_tracked_check:
        for tracked in _list_git_tracked_files(repo_root):
            normalized = tracked.replace("\\", "/")
            if normalized in ALLOWED_GIT_FILES or Path(normalized).name == ".env.example":
                continue
            for pat in FORBIDDEN_GIT_PATTERNS:
                if pat.search(normalized):
                    findings.append(
                        Finding(
                            severity="CRITICAL",
                            category="TRACKED_SECRET_FILE",
                            file=normalized,
                            line=0,
                            preview=f"Forbidden secret/key/env file tracked in Git: {normalized}",
                        )
                    )
                    break

    # Check 2: Scan source, config, and documentation files in working tree.
    for path in sorted(repo_root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(repo_root)
        rel_posix = rel.as_posix()
        if _should_skip_path(rel.parts):
            continue
        if path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        if rel_posix == self_rel:
            # Skip scanner's own regex pattern definitions.
            continue

        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        lines = content.splitlines()
        is_frontend = len(rel.parts) >= 2 and rel.parts[0] == "services" and rel.parts[1] == "frontend"
        is_code_file = path.suffix.lower() in {".py", ".js", ".cjs", ".mjs", ".ts", ".tsx"}
        is_g5_test_file = rel_posix.startswith("infra/tests/")

        for idx, line in enumerate(lines, start=1):
            # Secret patterns across all files (skip synthetic test strings in G5 unit tests).
            if not is_g5_test_file:
                for cat, regex in SECRET_PATTERNS:
                    match = regex.search(line)
                    if match:
                        findings.append(
                            Finding(
                                severity="CRITICAL",
                                category=cat,
                                file=rel_posix,
                                line=idx,
                                preview=mask_match(match.group(0)),
                            )
                        )

            # Frontend must never contain backend API keys.
            if is_frontend:
                for cat, regex in FRONTEND_FORBIDDEN_PATTERNS:
                    match = regex.search(line)
                    if match:
                        findings.append(
                            Finding(
                                severity="HIGH",
                                category=cat,
                                file=rel_posix,
                                line=idx,
                                preview=match.group(0),
                            )
                        )

            # Application code must not disable TLS certificate verification.
            if is_code_file and not is_g5_test_file:
                for cat, regex in TLS_BYPASS_PATTERNS:
                    match = regex.search(line)
                    if match:
                        findings.append(
                            Finding(
                                severity="HIGH",
                                category=cat,
                                file=rel_posix,
                                line=idx,
                                preview=match.group(0),
                            )
                        )

    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit repository for API keys, private keys, and TLS bypasses.")
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root to scan.")
    parser.add_argument(
        "--skip-git-check",
        action="store_true",
        help="Skip `git ls-files` check for tracked key/env files.",
    )
    args = parser.parse_args()

    findings = scan_repository(
        repo_root=args.root.resolve(),
        include_git_tracked_check=not args.skip_git_check,
    )

    print(f"=== GROUP 5 SECURITY & SECRET AUDIT ({args.root.resolve().name}) ===")
    if not findings:
        print("[PASS] T13 | No hardcoded API keys, tracked private keys, frontend key leaks, or TLS bypasses found.")
        return 0

    print(f"[FAIL] Found {len(findings)} security issue(s):")
    for f in findings:
        loc = f"{f.file}:{f.line}" if f.line else f.file
        print(f"  - [{f.severity}] {f.category} at {loc} -> {f.preview}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
