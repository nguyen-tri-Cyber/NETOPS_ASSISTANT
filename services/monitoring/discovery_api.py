"""Admin-controlled discovery and explicit, atomic inventory enrollment."""
import ipaddress
import os
from datetime import datetime, timedelta
from typing import Literal
from fastapi import Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from services.monitoring.models import (DiscoveryScope,DiscoveryJob,InventoryAsset,DiscoveryObservation,
    Device,SnmpProfile,AuditLog,utcnow,utc_timestamp)
from services.monitoring.discovery_collector import validate_network
from services.monitoring.discovery_service import (BINDING_MAX_AGE, asset_json, binding_observed_at,
    inventory_evidence, lock_discovery, normalize_mac, save_observations)
from services.monitoring.identity_guard import block_identity, monitoring_ip_in_use, other_mac_binding
from services.monitoring.discovery_worker import enqueue
from services.monitoring.schemas import DeviceInput
from shared.timestamps import utc_iso


class ScopeInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(min_length=1,max_length=120,pattern=r'^[A-Za-z0-9][A-Za-z0-9 _.-]*$')
    cidr:str=Field(max_length=43)
    enabled:bool=True
    interval_seconds:int=Field(default=3600,ge=300,le=604800)
    network_context:Literal['physical_lan','test_network']='physical_lan'
    concurrency:int=Field(default=8,ge=1,le=32)
    timeout_seconds:float=Field(default=1,ge=.2,le=3,allow_inf_nan=False)
    reverse_dns:bool=True
    switch_ids:list[int]=Field(default_factory=list,max_length=16)
    uplinks:dict[str,list[int]]=Field(default_factory=dict,max_length=16)

    @model_validator(mode='after')
    def check(self):
        network=validate_network(self.cidr)
        excluded=[ipaddress.ip_network(n.strip()) for n in os.getenv('DISCOVERY_CONTAINER_NETWORKS','172.30.44.0/24').split(',') if n.strip()]
        if self.network_context=='physical_lan' and (network.is_loopback or any(network.overlaps(n) for n in excluded if n.version==4)):
            raise ValueError('Loopback/container network requires explicit test_network context')
        if any(i<1 for i in self.switch_ids) or len(set(self.switch_ids))!=len(self.switch_ids):
            raise ValueError('Invalid or duplicate switch IDs')
        for key,ports in self.uplinks.items():
            if key not in [str(i) for i in self.switch_ids] or len(ports)>512 or any(p<1 or p>2147483647 for p in ports):
                raise ValueError('Uplinks must reference selected switches and valid ifIndex values')
        return self


class ImportedRow(BaseModel):
    model_config=ConfigDict(extra='forbid')
    ip:str=Field(max_length=15)
    mac:str=Field(max_length=32)
    hostname:str|None=Field(default=None,max_length=253)
    @model_validator(mode='after')
    def check(self):
        if ipaddress.ip_address(self.ip).version!=4 or not normalize_mac(self.mac):
            raise ValueError('Valid IPv4 and unicast MAC required')
        self.mac=normalize_mac(self.mac)
        return self


class BindingRetirement(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirmed: Literal[True]
    ip: str = Field(max_length=15)
    observed_at: AwareDatetime
    reason: str = Field(min_length=1, max_length=240)

    @field_validator('reason')
    @classmethod
    def strip_reason(cls, value):
        if not value.strip():
            raise ValueError('Cần ghi lý do kết thúc liên kết')
        return value.strip()


class ImportInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source:Literal['host.arp','dhcp.lease']
    origin:str=Field(min_length=1,max_length=120)
    physical_lan_confirmed:Literal[True]
    observed_at:datetime
    rows:list[ImportedRow]=Field(min_length=1,max_length=1024)


class EnrollmentItem(BaseModel):
    model_config=ConfigDict(extra='forbid')
    asset_id:int=Field(ge=1)
    ip:str=Field(max_length=15)
    name:str=Field(min_length=1,max_length=120,pattern=r'^[A-Za-z0-9][A-Za-z0-9 _.-]*$')

    @model_validator(mode='after')
    def check(self):
        if ipaddress.ip_address(self.ip).version!=4:
            raise ValueError('Enrollment requires an IPv4 literal')
        return self


class Enrollment(BaseModel):
    model_config=ConfigDict(extra='forbid')
    confirmed:Literal[True]
    items:list[EnrollmentItem]=Field(min_length=1,max_length=100)


def scope_json(scope):
    return {'id':scope.id,'name':scope.name,'cidr':scope.cidr,'enabled':scope.enabled,
        'interval_seconds':scope.interval_seconds,'next_run_at':utc_iso(scope.next_run_at),**scope.settings}


def job_json(job):
    return {'id':job.id,'scope_id':job.scope_id,'status':job.status,'created_at':utc_iso(job.created_at),
        'finished_at':utc_iso(job.finished_at),'summary':job.summary}


def install_discovery_api(app,get_session,viewer,admin):
    def permitted_network(cidr):
        try: return validate_network(cidr)
        except ValueError: raise HTTPException(403,'Discovery network is no longer permitted by ALLOWED_NETWORKS') from None

    def scope_or_404(session,sid):
        scope=session.get(DiscoveryScope,sid)
        if not scope: raise HTTPException(404,'Discovery scope not found')
        return scope

    def audit(db,actor,action,kind,oid,detail):
        db.add(AuditLog(actor=actor,action=action,object_type=kind,object_id=oid,detail=detail))

    def configure(db,data,sid=None):
        lock_discovery(db)
        scopes=db.scalars(select(DiscoveryScope).with_for_update()).all()
        if sid is None and len(scopes)>=16: raise HTTPException(409,'Maximum 16 discovery scopes')
        scope=scope_or_404(db,sid) if sid else None
        if scope and scope.cidr!=data.cidr: raise HTTPException(409,'CIDR is immutable; create another scope to preserve history')
        network=validate_network(data.cidr)
        if any(s.id!=sid and (s.name==data.name or network.overlaps(ipaddress.ip_network(s.cidr))) for s in scopes):
            raise HTTPException(409,'Discovery scope name or network overlaps existing scope')
        for did in data.switch_ids:
            device=db.get(Device,did);profile=db.get(SnmpProfile,did)
            if not device or not profile or not profile.enabled or not device.authorized or not device.enabled or device.target_scope!='network' or device.target_kind not in ('switch','router'):
                raise HTTPException(422,'Selected SNMP source must be an enabled authorized router/switch with SNMP configured')
        if scope is None:
            scope=DiscoveryScope(name=data.name,cidr=data.cidr,settings={});db.add(scope);db.flush()
        revision=scope.settings.get('revision',0)+1
        scope.name=data.name;scope.enabled=data.enabled;scope.interval_seconds=data.interval_seconds
        scope.settings={**data.model_dump(exclude={'name','cidr','enabled','interval_seconds'}),'revision':revision}
        scope.next_run_at=None
        return scope

    @app.get('/api/v2/discovery/scopes')
    def scopes(session=Depends(get_session),actor=Depends(viewer)):
        return {'scopes':[scope_json(s) for s in session.scalars(select(DiscoveryScope).order_by(DiscoveryScope.id))],
            'limits':{'scopes':16,'addresses_per_scope':1024,'concurrency':32,'deadline_seconds':180,'inventory_per_scope':10000},
            'network_notice':'Container ARP is never used as physical LAN evidence. Docker routing/firewalls may prevent ICMP/SNMP; no response does not establish offline or Internet state.'}

    @app.post('/api/v2/discovery/scopes',status_code=201)
    def create_scope(data:ScopeInput,session=Depends(get_session),actor=Depends(admin)):
        scope=configure(session,data)
        audit(session,actor,'discovery.scope.create','discovery_scope',scope.id,{'cidr':scope.cidr})
        session.commit();return scope_json(scope)

    @app.put('/api/v2/discovery/scopes/{sid}')
    def update_scope(sid:int,data:ScopeInput,session=Depends(get_session),actor=Depends(admin)):
        scope=configure(session,data,sid)
        audit(session,actor,'discovery.scope.update','discovery_scope',sid,{'enabled':scope.enabled})
        session.commit();return scope_json(scope)

    @app.post('/api/v2/discovery/scopes/{sid}/jobs',status_code=202)
    def start(sid:int,session=Depends(get_session),actor=Depends(admin)):
        lock_discovery(session);scope=scope_or_404(session,sid)
        if not scope.enabled: raise HTTPException(409,'Enable scope before scanning')
        permitted_network(scope.cidr)
        try: job=enqueue(session,scope)
        except ValueError: raise HTTPException(409,'Discovery queue is full') from None
        audit(session,actor,'discovery.enqueue','discovery_job',job.id,{'scope_id':sid})
        session.commit();return job_json(job)

    @app.get('/api/v2/discovery/jobs')
    def jobs(limit:int=Query(50,ge=1,le=100),before_id:int|None=Query(None,ge=1),session=Depends(get_session),actor=Depends(viewer)):
        rows=session.scalars(select(DiscoveryJob).where(DiscoveryJob.id<before_id if before_id else True)
            .order_by(DiscoveryJob.id.desc()).limit(limit+1)).all()
        return {'jobs':[job_json(j) for j in rows[:limit]],'next_before_id':rows[limit-1].id if len(rows)>limit else None}

    @app.get('/api/v2/inventory')
    def inventory(limit:int=Query(50,ge=1,le=100),before_id:int|None=Query(None,ge=1),scope_id:int|None=Query(None,ge=1),
                  search:str|None=Query(None,max_length=64),session=Depends(get_session),actor=Depends(viewer)):
        return inventory_evidence(session,limit,before_id,scope_id,search)

    @app.get('/api/v2/inventory/{asset_id}')
    def asset_detail(asset_id:int,limit:int=Query(50,ge=1,le=100),before_id:int|None=Query(None,ge=1),session=Depends(get_session),actor=Depends(viewer)):
        asset=session.get(InventoryAsset,asset_id)
        if not asset: raise HTTPException(404,'Inventory asset not found')
        rows=session.scalars(select(DiscoveryObservation).where(DiscoveryObservation.asset_id==asset_id,
            DiscoveryObservation.id<before_id if before_id else True).order_by(DiscoveryObservation.id.desc()).limit(limit+1)).all()
        return {**asset_json(session,asset),'observations':[{'id':r.id,'job_id':r.job_id,
            'observed_at':utc_iso(r.observed_at),'data':r.data} for r in rows[:limit]],
            'next_before_id':rows[limit-1].id if len(rows)>limit else None}

    @app.post('/api/v2/inventory/{asset_id}/identity/retire-binding')
    def retire_binding(asset_id: int, data: BindingRetirement, session=Depends(get_session), actor=Depends(admin)):
        lock_discovery(session)
        asset = session.scalar(select(InventoryAsset).where(InventoryAsset.id == asset_id).with_for_update())
        if asset is None:
            raise HTTPException(404, 'Không tìm thấy thiết bị trong kiểm kê')
        observed = binding_observed_at(asset)
        if not asset.mac or data.ip != asset.latest.get('ip') or data.observed_at != observed:
            raise HTTPException(409, 'Bằng chứng IP–MAC đã đổi. Tải lại kiểm kê trước khi xác nhận.')
        if asset.binding_ended_at is None:
            now = utcnow()
            if now - observed <= BINDING_MAX_AGE:
                raise HTTPException(409, 'Liên kết vẫn còn bằng chứng IP–MAC trong 15 phút gần nhất.')
            asset.binding_ended_at = now
            if asset.monitoring_device_id:
                device = session.scalar(select(Device).where(
                    Device.id == asset.monitoring_device_id).with_for_update())
                if device:
                    block_identity(session, device, 'BINDING_ENDED')
            detail = {'ip': data.ip, 'mac': asset.mac, 'binding_observed_at': utc_iso(observed), 'reason': data.reason}
            session.add(DiscoveryObservation(asset_id=asset.id, observed_at=now,
                data={**detail, 'sources': ['admin.binding_retired'], 'binding_ended_at': utc_iso(now)}))
            audit(session, actor, 'identity.binding_retired', 'inventory_asset', asset.id, detail)
            session.commit()
        return {'asset_id': asset.id, 'binding_ended_at': utc_iso(asset.binding_ended_at)}

    @app.post('/api/v2/discovery/scopes/{sid}/evidence')
    def import_evidence(sid:int,data:ImportInput,session=Depends(get_session),actor=Depends(admin)):
        lock_discovery(session);scope=scope_or_404(session,sid);network=permitted_network(scope.cidr)
        now=utcnow();observed=utc_timestamp(data.observed_at)
        if data.observed_at.utcoffset() is None:
            raise HTTPException(422,'An explicit timezone is required for observed_at')
        if observed>now+timedelta(seconds=30) or observed<now-timedelta(seconds=900):
            raise HTTPException(422,'Imported evidence must be observed within the last 15 minutes')
        if any(ipaddress.ip_address(r.ip) not in network for r in data.rows):
            raise HTTPException(403,'Imported addresses outside discovery scope')
        rows=[{**r.model_dump(),'source':data.source,'origin':data.origin,'imported_by':actor,
               'asserted_physical_lan':True} for r in data.rows]
        try: count=save_observations(session,scope,rows,observed)
        except ValueError: raise HTTPException(409,'Inventory limit reached') from None
        audit(session,actor,'discovery.evidence.import','discovery_scope',sid,{'rows':count,'source':data.source,'origin':data.origin})
        session.commit();return {'observations':count,'source':data.source,'liveness_verified':False}

    @app.post('/api/v2/inventory/enroll')
    def enroll(data:Enrollment,session=Depends(get_session),actor=Depends(admin)):
        lock_discovery(session)
        if len({i.asset_id for i in data.items})!=len(data.items) or len({i.ip for i in data.items})!=len(data.items):
            raise HTTPException(422,'Duplicate asset or IP in enrollment batch')
        enrolled=[]
        for item in data.items:
            asset=session.scalar(select(InventoryAsset).where(InventoryAsset.id==item.asset_id).with_for_update())
            if not asset: raise HTTPException(404,'Inventory asset not found')
            if asset.binding_ended_at:
                raise HTTPException(409, 'Liên kết IP–MAC đã kết thúc. Cần có bằng chứng mới.')
            # Retry is idempotent for exactly the same registered host/name; never silently retarget.
            if asset.monitoring_device_id:
                device=session.get(Device,asset.monitoring_device_id)
                if device and device.host==item.ip and device.name==item.name:
                    enrolled.append({'asset_id':asset.id,'device_id':device.id,'existing':True});continue
                raise HTTPException(409,'Already registered; review IP changes in Monitoring before editing')
            scope=session.get(DiscoveryScope,asset.scope_id)
            network=permitted_network(scope.cidr)
            if item.ip!=asset.latest.get('ip') or ipaddress.ip_address(item.ip) not in network:
                raise HTTPException(409,'IP changed; reload inventory before confirming')
            seen=datetime.fromisoformat(asset.latest['ip_observed_at'])
            if (asset.latest.get('conflict') or utcnow()-utc_timestamp(seen)>BINDING_MAX_AGE
                    or other_mac_binding(session, asset, item.ip)):
                raise HTTPException(409,'Conflicting or stale IP evidence; refresh and resolve before enrollment')
            # Existing targets are preserved; enrollment never grants rights to an existing unauthorized target.
            if monitoring_ip_in_use(session, item.ip):
                raise HTTPException(409,'IP already exists in Monitoring; review the existing target')
            if (not asset.mac or not asset.latest.get('ip_mac_binding_current')) and session.scalar(
                    select(InventoryAsset.id).where(InventoryAsset.binding_ended_at.is_not(None),
                        InventoryAsset.latest['ip'].as_string() == item.ip).limit(1)):
                raise HTTPException(409, 'IP đã được giải phóng. Cần quan sát IP–MAC mới để đăng ký lại.')
            target=DeviceInput(name=item.name,host=item.ip,service_type='icmp',target_category='infrastructure',
                target_kind='network_device',authorized=True)
            device=Device(**target.model_dump());session.add(device)
            try: session.flush()
            except IntegrityError: raise HTTPException(409,'Monitoring name already exists; batch was not saved') from None
            asset.monitoring_device_id=device.id
            enrolled.append({'asset_id':asset.id,'device_id':device.id,'existing':False})
            audit(session,actor,'discovery.enroll','device',device.id,{'asset_id':asset.id,'host':device.host,'confirmed':True})
        session.commit();return {'enrolled':enrolled}
