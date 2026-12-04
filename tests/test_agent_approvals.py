from datetime import timedelta
import pytest
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from services.monitoring.db import Base
from services.monitoring.main import create_app
from services.monitoring.models import Device, AuditLog, ApiUser, utcnow

PASSWORD='approval-test-admin-password'


@pytest.fixture
def api(tmp_path,monkeypatch):
    monkeypatch.setenv('NETOPS_ADMIN_USERNAME','admin')
    monkeypatch.setenv('NETOPS_ADMIN_PASSWORD',PASSWORD)
    monkeypatch.setenv('MONITOR_ADMIN_TOKEN','legacy-admin')
    monkeypatch.setenv('MONITOR_OPERATOR_TOKEN','legacy-operator')
    monkeypatch.setenv('MONITOR_VIEWER_TOKEN','legacy-viewer')
    key=tmp_path/'proposals.key'; key.write_text('Bearer '+'p'*48,encoding='utf-8')
    monkeypatch.setenv('AGENT_PROPOSAL_TOKEN_FILE',str(key))
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with TestClient(create_app(engine)) as c:
        c.engine=engine
        auth=c.post('/api/v2/auth/login',json={'username':'admin','password':PASSWORD}).json()
        c.csrf={'X-CSRF-Token':auth['csrf_token']}
        yield c
    engine.dispose()


def propose(api,action='device.create',target_id=None,parameters=None):
    if parameters is None:
        parameters={'name':'AI Lab','host':'127.0.0.1','service_type':'tcp','port':9,'authorized':False}
    return api.post('/api/v2/agent/proposals',headers={'Authorization':'Bearer '+'p'*48},
        json={'action':action,'target_id':target_id,'parameters':parameters,'reason':'Requested by administrator'})


def approve(api,p,**changes):
    return api.post('/api/v2/agent/proposals/'+p['id']+'/approve',headers=api.csrf,
        json={'password':PASSWORD,'digest':p['digest'],**changes})


def test_proposal_never_executes_before_authenticated_human_approval(api):
    r=propose(api); assert r.status_code==201,r.text
    p=r.json(); assert p['status']=='pending'
    with Session(api.engine) as s: assert s.scalar(select(func.count()).select_from(Device))==0
    result=approve(api,p); assert result.status_code==200,result.text
    assert result.json()['status']=='succeeded'
    with Session(api.engine) as s:
        assert s.scalar(select(Device.name))=='AI Lab'
        audit=s.scalars(select(AuditLog).where(AuditLog.action=='agent.approved')).all()
        assert len(audit)==1 and audit[0].actor=='admin'
        assert PASSWORD not in str(audit[0].detail)
    assert approve(api,p).status_code==409


def test_ai_bearer_and_legacy_admin_cannot_approve_or_bypass_password_csrf(api):
    p=propose(api).json(); url='/api/v2/agent/proposals/'+p['id']+'/approve'
    body={'password':PASSWORD,'digest':p['digest']}
    assert api.post(url,json=body).status_code==403
    for token in ('p'*48,'legacy-admin','legacy-operator','legacy-viewer'):
        assert api.post(url,headers={**api.csrf,'Authorization':'Bearer '+token},json=body).status_code in (401,403)
    assert approve(api,p,password='incorrect').status_code==403
    assert approve(api,p,digest='0'*64).status_code==409
    assert api.post(url,headers={**api.csrf,'Origin':'https://attacker.invalid'},json=body).status_code==403
    with Session(api.engine) as s: assert s.scalar(select(func.count()).select_from(Device))==0


def test_unknown_actions_secret_parameters_and_approval_fields_rejected(api):
    assert propose(api,action='shell.exec',parameters={'command':'whoami'}).status_code==422
    assert propose(api,parameters={'name':'x','host':'127.0.0.1','service_type':'icmp','approved':True}).status_code==422
    assert propose(api,action='user.create',parameters={'username':'newuser','role':'admin','password':'no-ai-password'}).status_code==422
    assert api.post('/api/v2/agent/proposals',json={'action':'device.delete','target_id':1,'parameters':{}}).status_code==401


def test_expired_changed_or_rejected_proposal_cannot_execute(api):
    from services.monitoring.models import AgentProposal
    p=propose(api).json()
    with Session(api.engine) as s:
        row=s.get(AgentProposal,p['id']); row.expires_at=utcnow()-timedelta(seconds=1); s.commit()
    assert approve(api,p).status_code==409
    p=propose(api).json()
    result=api.post('/api/v2/agent/proposals/'+p['id']+'/reject',headers=api.csrf,json={'password':PASSWORD,'digest':p['digest']})
    assert result.status_code==200 and result.json()['status']=='rejected'
    assert approve(api,p).status_code==409
    # A configuration change after proposal invalidates the previously reviewed target.
    p=propose(api).json(); assert approve(api,p).status_code==200
    device=api.get('/api/v2/devices').json()[0]
    deletion=propose(api,'device.delete',device['id'],{}).json()
    with Session(api.engine) as s:
        row=s.get(Device,device['id']); row.host='127.0.0.2'; s.commit()
    assert approve(api,deletion).status_code==409
    assert len(api.get('/api/v2/devices').json())==1


def test_create_user_password_entered_only_by_human_and_not_stored_in_proposal(api):
    p=propose(api,'user.create',parameters={'username':'operator-ai','role':'operator'}).json()
    assert approve(api,p).status_code==422
    response=approve(api,p,new_user_password='human-only-new-password')
    assert response.status_code==200,response.text
    assert response.json()['status']=='succeeded'
    from services.monitoring.models import AgentProposal
    with Session(api.engine) as s:
        row=s.get(AgentProposal,p['id'])
        assert 'password' not in str(row.parameters) and 'human-only' not in str(row.result)
        assert s.scalar(select(ApiUser).where(ApiUser.username=='operator-ai')).role=='operator'


def test_update_delete_and_failure_are_audited_and_single_use(api):
    p=propose(api).json(); approve(api,p)
    device=api.get('/api/v2/devices').json()[0]
    params={k:device[k] for k in ('name','host','service_type','port','authorized','enabled')}
    params['interval_seconds']=120
    p=propose(api,'device.update',device['id'],params).json()
    assert approve(api,p).json()['status']=='succeeded'
    assert api.get('/api/v2/devices').json()[0]['interval_seconds']==120
    p=propose(api,'device.check',device['id'],{}).json()
    failed=approve(api,p).json(); assert failed['status']=='failed'
    with Session(api.engine) as s:
        assert any(a.detail.get('proposal_id')==p['id'] for a in s.scalars(select(AuditLog).where(AuditLog.action=='agent.approved')))
    assert approve(api,p).status_code==409
    p=propose(api,'device.delete',device['id'],{}).json()
    assert approve(api,p).json()['status']=='succeeded'
    assert api.get('/api/v2/devices').json()==[]


def test_live_checks_diagnostics_incident_retry_and_settings_use_existing_handlers(api,monkeypatch):
    from services.monitoring.models import Incident,Notification,DiagnosticResult,CheckResult,RuntimeSetting
    from services.monitoring.probe import ProbeResult
    async def measured(device): return ProbeResult(True,latency_ms=2)
    monkeypatch.setattr('services.monitoring.main.probe',measured)
    monkeypatch.setattr('services.monitoring.product_api.probe',measured)
    p=propose(api,parameters={'name':'Measured Lab','host':'127.0.0.1','service_type':'tcp','port':9,'authorized':True}).json()
    assert approve(api,p).json()['status']=='succeeded'
    did=api.get('/api/v2/devices').json()[0]['id']
    for action,params in [('device.check',{}),('device.diagnostic',{'protocol':'tcp','port':9})]:
        p=propose(api,action,did,params).json()
        assert approve(api,p).json()['status']=='succeeded'
    with Session(api.engine) as s:
        assert s.scalar(select(func.count()).select_from(CheckResult))==1
        assert s.scalar(select(func.count()).select_from(DiagnosticResult))==1
        incident=Incident(device_id=did,severity='warning',summary='Lab error');s.add(incident);s.flush()
        notification=Notification(incident_id=incident.id,event='opened',channel='telegram',status='failed');s.add(notification);s.flush()
        iid,nid=incident.id,notification.id;s.commit()
    for action,target in [('incident.acknowledge',iid),('notification.retry',nid)]:
        p=propose(api,action,target,{}).json()
        assert approve(api,p).json()['status']=='succeeded'
    p=propose(api,'telegram.update',parameters={'chat_ids':[],'enabled':False}).json()
    assert approve(api,p).json()['status']=='succeeded'
    with Session(api.engine) as s:
        assert s.get(Incident,iid).acknowledged_by=='admin'
        assert s.get(Notification,nid).status=='pending'
        assert s.get(RuntimeSetting,'telegram').value=={'chat_ids':[],'enabled':False}


def test_tampered_proposal_and_revoked_admin_role_cannot_execute(api):
    from services.monitoring.models import AgentProposal
    p=propose(api).json()
    with Session(api.engine) as s:
        row=s.get(AgentProposal,p['id']);row.parameters={**row.parameters,'name':'tampered'};s.commit()
    assert approve(api,p).status_code==409
    p=propose(api).json()
    with Session(api.engine) as s:
        s.scalar(select(ApiUser).where(ApiUser.username=='admin')).role='viewer';s.commit()
    assert approve(api,p).status_code==403
    with Session(api.engine) as s: assert s.scalar(select(func.count()).select_from(Device))==0
