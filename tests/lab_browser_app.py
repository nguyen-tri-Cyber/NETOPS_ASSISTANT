"""Disposable browser test server. Explicit invocation only, never imported by production."""
import os
import tempfile
from datetime import timedelta
from sqlalchemy import create_engine
from services.monitoring.db import Base, make_session_factory
from services.monitoring.models import (Device, InventoryAsset, DiscoveryScope, LabRoom, LabMembership,
    CheckResult, SnmpProfile, SnmpSnapshot, ApiUser, utcnow)
from services.monitoring.auth import password_hash
from services.monitoring.main import create_app

os.environ['MONITOR_MODE']='production'
os.environ['ALLOWED_NETWORKS']='127.0.0.0/24'
os.environ['MONITOR_RATE_LIMIT_PER_MINUTE']='10000'
os.environ['MONITOR_ADMIN_TOKEN']='isolated-browser-admin-only'
os.environ['NETOPS_COOKIE_SECURE']='0'
directory=tempfile.TemporaryDirectory(prefix='netops-lab-browser-')
engine=create_engine('sqlite:///'+directory.name.replace('\\','/')+'/isolated.db')
Base.metadata.create_all(engine)
with make_session_factory(engine)() as db:
    db.add(ApiUser(username='lab-browser-admin',password_hash=password_hash('Isolated-browser-only-2026'),role='admin',enabled=True))
    db.add(ApiUser(username='lab-browser-viewer',password_hash=password_hash('Isolated-browser-only-2026'),role='viewer',enabled=True))
    switch=Device(name='Switch kiểm thử',host='127.0.0.20',service_type='icmp',target_kind='switch',authorized=True)
    scope=DiscoveryScope(name='browser-fixture',cidr='127.0.0.0/24',enabled=False,settings={})
    db.add_all([switch,scope]);db.flush()
    room=LabRoom(name='Phòng kiểm thử A',location='Tầng 2 · dữ liệu kiểm thử cách ly',expected_count=40,
        switch_id=switch.id,port_indexes=list(range(1,9)),uplink_indexes=[24])
    db.add_all([room,LabRoom(name='Phòng kiểm thử B',location='Tầng 3',expected_count=30)]);db.flush()
    db.add(SnmpProfile(device_id=switch.id,secret_ref='not-a-real-secret',revision=1))
    db.add(SnmpSnapshot(device_id=switch.id,target_host=switch.host,profile_revision=1,ok=True,
        data={'interfaces':[{'if_index':24,'name':'Uplink','oper_status':1,'admin_status':1,'in_bps':12500000,'out_bps':3000000}]}))
    for i,state in enumerate(('responsive','no_response','unknown','stale','unmonitored','identity_review','suggestion'),1):
        ip='127.0.0.'+str(i)
        device=None
        if state not in ('unmonitored','suggestion'):
            device=Device(name='PC-test-'+str(i),host=ip,service_type='icmp',authorized=True,identity_blocked=state=='identity_review')
            db.add(device);db.flush()
        mac=f'00:11:22:33:44:{i:02x}'
        observed_at = utcnow() - timedelta(hours=1) if state == 'stale' else utcnow()
        asset=InventoryAsset(scope_id=scope.id,identity_key='mac:'+mac,mac=mac,monitoring_device_id=device.id if device else None,
            latest={'ip':ip,'hostname':'Máy kiểm thử '+str(i),'ip_observed_at':observed_at.isoformat(),'observed_at':observed_at.isoformat(),
                'ip_mac_binding_current':True,'location':{'status':'candidate','observed_at':utcnow().isoformat(),
                    'candidates':[{'switch_id':switch.id,'if_index':i}],'excluded_uplinks':[]}})
        db.add(asset);db.flush()
        if state!='suggestion':
            db.add(LabMembership(asset_id=asset.id,room_id=room.id,assigned_by='browser-test',method='manual'))
        if state in ('responsive','no_response','stale'):
            db.add(CheckResult(device_id=device.id,ok=state!='no_response',error_code='ICMP_UNREACHABLE' if state=='no_response' else None,
                target_host=ip,identity_revision=1,checked_at=utcnow()-timedelta(hours=1) if state=='stale' else utcnow()))
    db.commit()
app=create_app(engine)
