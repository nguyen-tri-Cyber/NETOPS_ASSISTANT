"""Synthetic inputs live in temporary test directories, never in the shipped product."""
import pytest

@pytest.fixture(autouse=True)
def operational_test_logs(tmp_path, monkeypatch):
    directory = tmp_path / 'device-logs'
    directory.mkdir()
    (directory / 'sample.log').write_text('test-only measurement log\n', encoding='utf-8')
    monkeypatch.setenv('MCP_LOG_DIR', str(directory))
