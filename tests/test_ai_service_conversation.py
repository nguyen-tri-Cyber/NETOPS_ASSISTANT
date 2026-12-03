"""Regressions for Vietnamese inventory questions and conversational filters."""
import json

import pytest
from sqlalchemy.orm import Session

from tests.test_unified_auth import api, login
from services.monitoring.models import Device
from services.monitoring.ai_reader import is_data_question, quick_plan


def events(response):
    assert response.status_code == 200
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]


@pytest.mark.parametrize('question', [
    'thiết bị nào đang dùng dịch vụ https',
    'những thiết bị nào sử dụng HTTPS?',
    'cho mình xem các thiết bị TCP',
])
def test_service_inventory_question_is_a_database_read(question):
    assert is_data_question(question)
    plan = quick_plan(question)
    assert plan is not None and plan.queries[0].resource == 'devices'
    assert plan.queries[0].service_type == ('tcp' if 'TCP' in question else 'https')


def test_exact_user_conversation_reads_names_then_returns_an_honest_empty_tcp_list(api, monkeypatch):
    auth = login(api)
    with Session(api.test_engine) as session:
        session.add_all(Device(name=f'Website {i}', host=f'web{i}.example', service_type='https',
                               status='online', authorized=True, port=443) for i in range(6))
        session.commit()
    # A routine inventory filter must work even when model planning is unavailable.
    monkeypatch.delenv('NETOPS_INTERNAL_TOKEN', raising=False)
    headers = {'x-csrf-token':auth['csrf_token']}
    question = 'thiết bị nào đang dùng dịch vụ https'
    first = events(api.post('/api/v2/chat', headers=headers, json={'question':question}))
    read = next(item for item in first if item.get('name') == 'query_data')
    assert read['ok'] and read['data']['total'] == 6
    answer = ''.join(item.get('text', '') for item in first)
    assert all(f'Website {i}' in answer for i in range(6))
    assert 'nguyên nhân gốc' not in answer and 'Đo lại' not in answer
    second = events(api.post('/api/v2/chat', headers=headers, json={'question':'còn tcp', 'messages':[
        {'role':'user','content':question}, {'role':'assistant','content':answer}]}))
    read = next(item for item in second if item.get('name') == 'query_data')
    assert read['ok'] and read['data']['query']['service_type'] == 'tcp'
    assert read['data']['total'] == 0 and read['data']['records'] == []
    answer = ''.join(item.get('text', '') for item in second)
    assert 'Không có thiết bị' in answer and 'TCP' in answer
    assert not any(item.get('status') == 'error' for item in second)


def test_followup_preserves_device_filters_but_starts_at_first_page():
    query = {'resource':'devices','service_type':'https','enabled':False,'limit':10,'before_id':50}
    history = [
        {'role':'user','content':'Liệt kê các thiết bị HTTPS tạm dừng'},
        {'role':'assistant','content':'Trang trước\nNgữ cảnh tra cứu (bộ lọc và con trỏ): ' +
            json.dumps([{'resource':'devices','query':query,'next_before_id':40}])},
    ]
    plan = quick_plan('còn tcp', history)
    query = plan.queries[0]
    assert query.resource == 'devices' and query.service_type == 'tcp'
    assert query.enabled is False and query.limit == 10 and query.before_id is None


def test_followup_does_not_reuse_inventory_after_a_topic_change():
    history = [{'role':'user','content':'thiết bị nào đang dùng dịch vụ https'},
               {'role':'assistant','content':'Có các website HTTPS.'},
               {'role':'user','content':'HTTPS là gì?'},
               {'role':'assistant','content':'HTTPS là giao thức web có TLS.'}]
    assert quick_plan('còn tcp', history) is None


@pytest.mark.parametrize('question', [
    'Tại sao thiết bị HTTPS này bị lỗi DNS?',
    'Liệt kê lịch sử đo HTTPS',
    'Thiết bị HTTPS nào ở phòng B?',
    'Thiết bị tên HTTPS',
    'Liệt kê thiết bị HTTPS hoặc TCP',
])
def test_local_inventory_parser_does_not_drop_other_question_constraints(question):
    assert quick_plan(question) is None


@pytest.mark.parametrize('question', ['thiết bị nào đang dùng dịch vụ https', 'Thiết bị HTTPS nào ở phòng B?'])
def test_inventory_query_failure_never_falls_back_to_incident_analysis(api, monkeypatch, question):
    from services.monitoring import ai_reader
    auth = login(api)
    async def failed_plan(data, role):
        raise ValueError('invalid provider plan')
    monkeypatch.setattr(ai_reader, 'request_data_plan', failed_plan)
    response = api.post('/api/v2/chat', headers={'x-csrf-token':auth['csrf_token']},
                        json={'question':question})
    assert 'AI_DATA_PLAN_UNAVAILABLE' in response.text
    assert 'AGENT_UNAVAILABLE' not in response.text
    assert 'monitoring_evidence' not in response.text


def test_followup_without_context_asks_for_scope_without_inventing_an_empty_list(api):
    auth = login(api)
    data = events(api.post('/api/v2/chat', headers={'x-csrf-token':auth['csrf_token']}, json={'question':'còn TCP'}))
    assert any(item.get('source') == 'application.conversation' for item in data)
    assert not any(item.get('name') == 'query_data' for item in data)
    assert 'ngữ cảnh' in ''.join(item.get('text','') for item in data)
