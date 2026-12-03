"""Pytest configuration for async tests using anyio's asyncio backend."""

import pytest


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def operational_test_logs(tmp_path, monkeypatch):
    directory = tmp_path / 'device-logs'
    directory.mkdir()
    (directory / 'sample.log').write_text('test-only measurement log\n', encoding='utf-8')
    monkeypatch.setenv('MCP_LOG_DIR', str(directory))
