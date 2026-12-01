"""Unit & integration tests for Group 5 (TLS Security, Secret Scanner, HTTPS SSE Proxy)."""

from __future__ import annotations

import ssl
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from infra.https_proxy.https_sse_proxy import create_proxy_app
from infra.security_check.scan_secrets import scan_git_history, scan_repository
from infra.tls_demo.generate_certs import generate_all_certs
from infra.tls_demo.verify_tls_scenarios import run_all_scenarios


class Group5TlsTests(unittest.TestCase):
    """Verify certificate generation, plaintext vs TLS wire confidentiality, and invalid cert rejection."""

    def test_generate_and_verify_all_tls_scenarios(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            certs_dir = Path(tmp_dir) / "certs"
            outputs = generate_all_certs(certs_dir=certs_dir, quiet=True)
            for key_name, path in outputs.items():
                self.assertTrue(path.is_file(), f"Missing generated file for {key_name}: {path}")

            results = run_all_scenarios(certs_dir=certs_dir)
            self.assertEqual(len(results), 5)
            by_id = {r.scenario_id: r for r in results}

            self.assertTrue(by_id["T11-A"].passed, f"Plaintext test failed: {by_id['T11-A']}")
            self.assertTrue(by_id["T11-B"].passed, f"Valid TLS test failed: {by_id['T11-B']}")
            self.assertTrue(by_id["T12-A"].passed, f"Untrusted CA not rejected: {by_id['T12-A']}")
            self.assertTrue(by_id["T12-B"].passed, f"Wrong hostname not rejected: {by_id['T12-B']}")
            self.assertTrue(by_id["T12-C"].passed, f"Expired cert not rejected: {by_id['T12-C']}")

            # Ensure the strict client context always enforces verification.
            from infra.tls_demo.tls_client import build_strict_client_ssl_context

            ctx = build_strict_client_ssl_context(cafile=outputs["ca_cert"])
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(ctx.check_hostname)
            self.assertGreaterEqual(ctx.minimum_version, ssl.TLSVersion.TLSv1_2)


class Group5SecretAuditTests(unittest.TestCase):
    """Verify secret scanner detects leaks in temp repos and confirms current repo is clean."""

    def test_repository_is_clean_of_secrets(self) -> None:
        findings = scan_repository()
        self.assertEqual(findings, [], f"Unexpected security findings in repo: {findings}")

    def test_scanner_detects_planted_leaks_and_tls_bypass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "services" / "frontend").mkdir(parents=True)
            (root / "services" / "llm_gateway").mkdir(parents=True)

            # Synthetic fake patterns built dynamically so scanner doesn't flag test source.
            fake_pem_header = "-----BEGIN " + "PRIVATE KEY-----"
            fake_key = "AIza" + "0123456789abcdefghij0123456789ABCDE"
            fake_aq = "AQ." + "Ab8RN6MockTestPattern1234567890abcdef"
            (root / "services" / "llm_gateway" / "leak.py").write_text(
                f'KEY = "{fake_key}"\n'
                f'AQ_KEY = "{fake_aq}"\n'
                f'PEM = "{fake_pem_header}"\n'
                "r = httpx.get('https://example.com', verify=False)\n",
                encoding="utf-8",
            )
            (root / "services" / "frontend" / "app.js").write_text(
                "const key = LLM_API_KEY;\n",
                encoding="utf-8",
            )

            findings = scan_repository(repo_root=root, include_git_tracked_check=False)
            categories = {f.category for f in findings}
            self.assertIn("GOOGLE_GEMINI_API_KEY", categories)
            self.assertIn("GOOGLE_GEMINI_AUTH_KEY", categories)
            self.assertIn("PEM_PRIVATE_KEY", categories)
            self.assertIn("TLS_VERIFY_DISABLED", categories)
            self.assertIn("FRONTEND_API_KEY_REFERENCE", categories)

    def test_git_history_scan_is_clean_of_secrets(self) -> None:
        refs, commit_count, findings = scan_git_history()
        self.assertGreater(commit_count, 0)
        self.assertGreater(len(refs), 0)
        self.assertEqual(findings, [], f"Unexpected secret findings in Git history: {findings}")


class Group5HttpsProxyTests(unittest.TestCase):
    """Verify optional HTTPS reverse proxy sets SSE no-buffering headers."""

    def test_proxy_health_and_sse_headers(self) -> None:
        app = create_proxy_app("http://127.0.0.1:19999")
        client = TestClient(app)

        health = client.get("/proxy-health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["sse_buffering"], False)

        # Even when upstream is unreachable, SSE route must stream error without buffering.
        chat_resp = client.post("/api/v1/chat", json={"question": "test"})
        self.assertEqual(chat_resp.status_code, 200)
        self.assertEqual(chat_resp.headers.get("x-accel-buffering"), "no")
        self.assertIn("text/event-stream", chat_resp.headers.get("content-type", ""))
        self.assertIn("event: error", chat_resp.text)
        self.assertIn("event: done", chat_resp.text)


if __name__ == "__main__":
    unittest.main()
