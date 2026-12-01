from pathlib import Path
from unittest.mock import patch
from infra.security_check.scan_secrets import scan_repository


def test_nested_env_example_allowed_but_real_env_rejected(tmp_path):
    from infra.security_check import scan_secrets
    with patch.object(scan_secrets, "_list_git_tracked_files", return_value=[
        "services/mcp_tools/.env.example", "services/mcp_tools/.env"]):
        findings = scan_repository(tmp_path)
    assert [f.file for f in findings] == ["services/mcp_tools/.env"]
