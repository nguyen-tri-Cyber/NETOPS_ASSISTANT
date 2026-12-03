import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from services.monitoring.intelligence import context_for
from shared.product_contracts import ProductChatInput
from tests.test_unified_auth import api


@pytest.mark.parametrize('payload, status, code', [
    ({'incident_id':999999}, 404, 'AI_INCIDENT_NOT_FOUND'),
    ({'device_id':999999}, 403, 'AI_DEVICE_UNAVAILABLE'),
])
def test_missing_chat_context_has_actionable_code(api, payload, status, code):
    with Session(api.test_engine) as session:
        with pytest.raises(HTTPException) as error:
            context_for(session, ProductChatInput(question='Phân tích hiện trạng', **payload))
    assert error.value.status_code == status
    assert error.value.detail == {'code':code}


def test_stale_incident_does_not_call_external_agent(api, monkeypatch):
    monkeypatch.delenv('NETOPS_INTERNAL_TOKEN', raising=False)
    result = api.post('/api/v2/chat', json={'question':'Phân tích', 'incident_id':999999},
        headers={'Authorization':'Bearer legacy-test-operator'})
    assert result.status_code == 404
    assert result.json()['detail']['code'] == 'AI_INCIDENT_NOT_FOUND'
