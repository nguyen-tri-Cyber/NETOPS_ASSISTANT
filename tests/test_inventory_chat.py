import json

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from services.monitoring.intelligence import context_for
from services.monitoring.models import Device
from shared.product_contracts import ProductChatInput
from tests.test_unified_auth import api, login


def populate(engine):
    with Session(engine) as session:
        rows = [Device(name='Online', host='127.0.0.1', service_type='icmp', status='online', authorized=True),
                Device(name='Offline', host='127.0.0.2', service_type='icmp', status='offline', authorized=True),
                Device(name='Paused', host='127.0.0.3', service_type='icmp', status='online', authorized=True, enabled=False)]
        session.add_all(rows)
        session.commit()
        return [row.id for row in rows]


@pytest.mark.parametrize('selected', [False, True])
def test_inventory_count_uses_whole_fleet_even_with_selected_device(api, selected):
    ids = populate(api.test_engine)
    with Session(api.test_engine) as session:
        context = context_for(session, ProductChatInput(question='có bao nhiêu thiết bị đang hoạt động',
                                                       device_id=ids[0] if selected else None))
    assert context['targets'] == []
    assert context['evidence']['scope'] == 'fleet'
    assert context['evidence']['inventory_total'] == 3
    assert context['evidence']['monitored_total'] == 2
    assert context['evidence']['status_counts'] == {'online': 1, 'offline': 1}
    assert len(context['evidence']['devices']) == 2


@pytest.mark.parametrize('question, expected', [
    ('có bao nhiêu thiết bị đang hoạt động', '1 thiết bị đang hoạt động'),
    ('co bao nhieu thiet bi mat ket noi', '1 thiết bị mất kết nối'),
    ('tổng số thiết bị', '3 thiết bị đã khai báo'),
])
def test_count_answer_is_measured_and_does_not_require_ai_or_probe(api, monkeypatch, question, expected):
    ids = populate(api.test_engine)
    auth = login(api)
    monkeypatch.delenv('NETOPS_INTERNAL_TOKEN', raising=False)
    r = api.post('/api/v2/chat', json={'question': question, 'device_id': ids[0]},
                 headers={'x-csrf-token': auth['csrf_token']})
    events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith('data: ')]
    assert r.status_code == 200
    assert 'event: error' not in r.text
    assert '"status":"ok"' in r.text
    assert expected in ''.join(event.get('text', '') for event in events)
    assert any(event.get('source') == 'postgresql' for event in events)


def test_count_totals_are_not_limited_to_inventory_sample(api):
    with Session(api.test_engine) as session:
        session.add_all(Device(name=f'Service {i}', host='127.0.0.1', service_type='icmp',
                               status='online', authorized=True) for i in range(60))
        session.commit()
        context = context_for(session, ProductChatInput(question='tổng số thiết bị'))
    assert len(context['evidence']['devices']) == 50
    assert context['evidence']['monitored_total'] == 60
    assert context['evidence']['inventory_total'] == 60


def test_direct_diagnostics_stay_scoped_and_invalid_selections_still_rejected(api):
    ids = populate(api.test_engine)
    with Session(api.test_engine) as session:
        context = context_for(session, ProductChatInput(question='Ping thiết bị này', device_id=ids[0]))
        assert len(context['targets']) == 1 and context['targets'][0]['device_id'] == ids[0]
        with pytest.raises(HTTPException) as error:
            context_for(session, ProductChatInput(question='tổng số thiết bị', device_id=ids[2]))
        assert error.value.status_code == 403
