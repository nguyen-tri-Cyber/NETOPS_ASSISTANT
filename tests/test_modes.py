"""Unsupported configuration must fail instead of silently selecting fixtures."""
import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ModeConfigurationTests(unittest.TestCase):
    def test_unsupported_modes_fail_at_import(self):
        for service, variable in (
            ("services.frontend.main", "FRONTEND_MODE"),
            ("services.agent.main", "AGENT_MODE"),
        ):
            for value in ("invalid", "conected"):
                with self.subTest(service=service, value=value):
                    env = {**os.environ, "FRONTEND_MODE": "mock", "AGENT_MODE": "mock"}
                    env[variable] = value
                    result = subprocess.run(
                        [sys.executable, "-c", f"import {service}"],
                        cwd=ROOT, env=env, capture_output=True, text=True, timeout=15,
                    )
                    self.assertNotEqual(result.returncode, 0, "Unsupported mode selected mock")
                    self.assertIn(variable, result.stderr)


if __name__ == "__main__":
    unittest.main()
