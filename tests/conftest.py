"""Synthetic inputs live in temporary test directories, never in the shipped product."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def gateway_client_factory(monkeypatch, tmp_path):
    token = 'isolated-gateway-test'
    monkeypatch.setenv('NETOPS_INTERNAL_TOKEN', token)
    monkeypatch.setenv('LLM_BUDGET_DB', str(tmp_path / 'llm-budget.sqlite3'))

    def make_client(app):
        return TestClient(app, headers={'Authorization': f'Bearer {token}'})

    return make_client


@pytest.fixture
def gateway_client(gateway_client_factory):
    from services.llm_gateway.main import app

    return gateway_client_factory(app)

@pytest.fixture(autouse=True)
def operational_test_logs(tmp_path, monkeypatch):
    directory = tmp_path / 'device-logs'
    directory.mkdir()
    (directory / 'sample.log').write_text('test-only measurement log\n', encoding='utf-8')
    monkeypatch.setenv('MCP_LOG_DIR', str(directory))
