import asyncio
import json
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, select, func
from sqlalchemy.pool import StaticPool

from services.monitoring.db import Base, make_session_factory
from services.monitoring.models import (Device, CheckResult, Metric, Incident, Notification,
    DiagnosticResult, AuditLog, ApiUser, UserSession, RuntimeSetting, RateCounter, utcnow)


@pytest.fixture
def admin_mcp(tmp_path):
    from services.monitoring.admin_mcp import create_admin_server
    engine = create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    with sessions() as s:
        s.add_all(Device(name=f'Lab {i}', host=f'lab{i}.internal', service_type='https',
            authorized=False, enabled=False) for i in range(65))
        s.flush()
        d = s.scalar(select(Device).where(Device.name == 'Lab 64'))
        s.add_all([
            CheckResult(device_id=d.id, ok=False, http_status=503, detail='Authorization: Bearer private-check-token'),
            Metric(device_id=d.id, name='latency', value=120, unit='ms'),
            DiagnosticResult(device_id=d.id, actor='admin', protocol='dns', source='measured',
                result={'data':{'addresses':['192.168.1.10'], 'custom':{'password':'hidden-pass'}}, 'ok':True}),
            Incident(device_id=d.id, severity='critical', summary='HTTP 503'),
            ApiUser(username='root-admin', password_hash='private-password-hash', role='admin'),
            AuditLog(actor='root-admin', action='device.update', object_type='device', object_id=d.id,
                detail={'name':'Lab 64', 'changes':{'port':8443}, 'api_key':'hidden-audit-key'}),
            RuntimeSetting(key='custom-policy', value={'threshold':7, 'secret':'hidden-setting'}),
            RateCounter(key='api:user:root-admin', hits=4, expires=2000000000),
        ])
        s.flush()
        user = s.scalar(select(ApiUser))
        incident = s.scalar(select(Incident))
        s.add(UserSession(token_hash='private-session-hash', user_id=user.id,
            csrf_token='private-csrf', expires_at=utcnow()+timedelta(hours=1)))
        s.add(Notification(incident_id=incident.id, event='opened', channel='telegram',
            deliveries={'123':{'status':'sent', 'token':'hidden-delivery-token'}}))
        s.commit()
    log_root = tmp_path / 'logs'; log_root.mkdir()
    (log_root/'worker.log').write_text('startup\nAuthorization: Bearer hidden-log-token\nport=443\n',encoding='utf-8')
    server = create_admin_server(sessions, log_roots={'operations':log_root})
    yield server, sessions
    engine.dispose()


def call(server, name, arguments=None):
    result = asyncio.run(server.call_tool(name, arguments or {}))
    assert not result.is_error, result
    return result.structured_content


def test_admin_inventory_includes_real_names_inactive_targets_and_all_pages(admin_mcp):
    server, sessions = admin_mcp
    page = call(server, 'list_devices')
    assert page['total'] == 65 and len(page['devices']) == 50
    assert page['devices'][0]['name'] == 'Lab 64'
    assert page['devices'][0]['host'] == 'lab64.internal'
    assert page['devices'][0]['authorized'] is False
    next_page = call(server, 'list_devices', {'before_id':page['next_before_id']})
    assert len(next_page['devices']) == 15
    assert not ({d['id'] for d in page['devices']} & {d['id'] for d in next_page['devices']})
    with sessions() as s:
        assert s.scalar(select(func.count()).select_from(Device)) == 65


def test_admin_catalog_query_and_full_nested_data(admin_mcp):
    server, _ = admin_mcp
    catalog = call(server, 'get_data_catalog')
    assert {'audit','users','diagnostics','notifications','runtime_settings','sessions','rate_counters'} <= set(catalog['resources'])
    for resource in ('devices','checks','metrics','incidents','diagnostics','notifications','audit','users','settings','knowledge'):
        result = call(server, 'query_data', {'query':{'resource':resource}})
        assert 'observed_at' in result and 'source' in result
    diag = call(server, 'query_data', {'query':{'resource':'diagnostics'}})['records'][0]
    assert diag['result']['data']['addresses'] == ['192.168.1.10']
    audit = call(server, 'query_data', {'query':{'resource':'audit'}})['records'][0]
    assert audit['detail']['changes']['port'] == 8443
    note = call(server, 'query_data', {'query':{'resource':'notifications'}})['records'][0]
    assert note['deliveries']['123']['status'] == 'sent'
    filtered = call(server,'query_data',{'query':{'resource':'checks','search':'Lab 64','ok':False}})
    assert filtered['total'] == 1 and filtered['records'][0]['http_status'] == 503
    stats = call(server,'query_data',{'query':{'resource':'metrics','metric_name':'latency','aggregate':'stats'}})
    assert stats['stats']['average'] == 120


def test_admin_backend_metadata_and_queries_never_disclose_secrets(admin_mcp):
    server, sessions = admin_mcp
    responses = [call(server,'query_data',{'query':{'resource':r}})
                 for r in ('checks','diagnostics','notifications','audit','users')]
    for resource in ('runtime_settings','sessions','rate_counters'):
        result=call(server,'read_admin_metadata',{'resource':resource})
        assert result['total'] == 1
        responses.append(result)
    encoded=json.dumps(responses)
    for secret in ('hidden-pass','hidden-audit-key','hidden-setting','hidden-delivery-token',
                   'private-session-hash','private-csrf','private-password-hash','private-check-token'):
        assert secret not in encoded
    assert 'threshold' in encoded and 'expires_at' in encoded and 'root-admin' in encoded
    with sessions() as s:
        assert s.scalar(select(ApiUser.password_hash)) == 'private-password-hash'
        assert s.scalar(select(func.count()).select_from(AuditLog)) == 1


def test_admin_log_sources_are_bounded_redacted_and_cannot_escape_mount(admin_mcp):
    server, _ = admin_mcp
    sources=call(server,'list_log_sources')
    assert sources['sources'][0]['source'] == 'operations/worker.log'
    page=call(server,'read_log',{'source':'operations/worker.log','offset_bytes':0,'max_bytes':20})
    assert page['next_offset_bytes'] == 20 and page['truncated']
    log=call(server,'read_log',{'source':'operations/worker.log'})
    assert 'hidden-log-token' not in log['text'] and 'port=443' in log['text']
    for source in ('../.env','operations/../../.env','operations/runtime.key'):
        with pytest.raises(Exception):
            asyncio.run(server.call_tool('read_log',{'source':source}))


def test_admin_tools_are_readonly_and_reject_sql_and_writes(admin_mcp):
    server, _ = admin_mcp
    tools=asyncio.run(server.list_tools())
    assert all(tool.annotations.read_only_hint for tool in tools if tool.name!='propose_action')
    assert not next(tool for tool in tools if tool.name=='propose_action').annotations.read_only_hint
    for bad in ({'resource':'devices','sql':'DELETE FROM devices'}, {'resource':'user_sessions'},
                {'resource':'users','fields':['password_hash']}, {'resource':'devices','limit':100000}):
        with pytest.raises(Exception):
            asyncio.run(server.call_tool('query_data',{'query':bad}))
    with pytest.raises(Exception):
        asyncio.run(server.call_tool('delete_device',{'device_id':1}))


def test_admin_endpoint_requires_its_own_file_token(admin_mcp, tmp_path, monkeypatch):
    from starlette.testclient import TestClient
    from services.monitoring.admin_mcp_app import create_app
    server, _ = admin_mcp
    key=tmp_path/'admin.key'; key.write_text('a'*48,encoding='utf-8')
    monkeypatch.setenv('CHATGPT_MCP_TOKEN_FILE',str(key))
    app=create_app(server)
    with TestClient(app) as client:
        body={'jsonrpc':'2.0','id':1,'method':'initialize','params':{
            'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'test','version':'1'}}}
        headers={'Accept':'application/json, text/event-stream','Host':'chatgpt-mcp:8011'}
        assert client.post('/mcp',json=body,headers=headers).status_code == 401
        assert client.post('/mcp',json=body,headers={**headers,'Authorization':'Bearer internal-monitor-token'}).status_code == 401
        response=client.post('/mcp',json=body,headers={**headers,'Authorization':'Bearer '+'a'*48})
        assert response.status_code == 200, response.text
        assert response.json()['result']['serverInfo']['name']=='netops-admin-readonly'


def test_log_paging_does_not_disclose_secrets_split_across_pages(admin_mcp):
    server, _ = admin_mcp
    offset=0; outputs=[]
    while offset is not None:
        page=call(server,'read_log',{'source':'operations/worker.log','offset_bytes':offset,'max_bytes':20})
        outputs.append(page['text']); offset=page['next_offset_bytes']
    assert 'hidden-log-token' not in ''.join(outputs)
