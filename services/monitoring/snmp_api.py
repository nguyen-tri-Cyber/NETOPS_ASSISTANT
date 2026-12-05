"""SNMP configuration holds references only; secret values never enter API payloads."""
from typing import Literal
from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from services.monitoring.models import Device, SnmpProfile, SnmpSnapshot, AuditLog
from services.monitoring.snmp_collector import collect, SnmpError
from services.monitoring.snmp_service import snmp_evidence
from services.monitoring.identity_guard import probe_allowed


class SnmpInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    version: Literal['3','2c'] = '3'
    context_name: str = Field(default='', max_length=64)
    secret_ref: str = Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')
    port: int = Field(default=161, ge=1, le=65535)
    interval_seconds: int = Field(default=60, ge=15, le=86400)
    timeout_seconds: int = Field(default=2, ge=1, le=5)
    deadline_seconds: int = Field(default=12, ge=5, le=60)
    max_rows: int = Field(default=4096, ge=1, le=16384)
    enabled: bool = True
    watched_interfaces: list[int] = Field(default_factory=list, max_length=512)
    room: str | None = Field(default=None, max_length=120)

    @model_validator(mode='after')
    def validate_ranges(self):
        if self.deadline_seconds > self.interval_seconds or any(i < 1 or i > 2147483647 for i in self.watched_interfaces):
            raise ValueError('Invalid poll interval or interface index')
        self.watched_interfaces = sorted(set(self.watched_interfaces))
        return self


def eligible(session, device_id):
    device = session.get(Device, device_id)
    if not device:
        raise HTTPException(404, 'Device not found')
    if (not device.enabled or not device.authorized or device.target_scope != 'network' or
        device.target_kind not in ('router','switch')):
        raise HTTPException(403, 'SNMP requires an enabled, authorized network router/switch')
    if not probe_allowed(session, device):
        raise HTTPException(409, 'Cần xác nhận lại định danh thiết bị trước khi dùng SNMP.')
    return device


def install_snmp_api(app, get_session, viewer, admin):
    @app.get('/api/v2/devices/{device_id}/snmp/config')
    def configuration(device_id:int, session=Depends(get_session), actor=Depends(admin)):
        if not session.get(Device, device_id):
            raise HTTPException(404, 'Device not found')
        profile = session.get(SnmpProfile, device_id)
        return {key:getattr(profile,key) for key in SnmpInput.model_fields} if profile else None

    @app.post('/api/v2/devices/{device_id}/snmp/test')
    async def test_connection(device_id:int, data:SnmpInput, session=Depends(get_session), actor=Depends(admin)):
        device = eligible(session, device_id)
        identity = (device.host,device.identity_revision)
        try:
            result = await collect(device.host, data, system_only=True)
        except SnmpError as exc:
            raise HTTPException(502, {'code':str(exc), 'message':'Không xác minh được kết nối SNMP. Kiểm tra secret, CIDR và thiết bị.'}) from None
        session.expire_all()
        device = session.scalar(select(Device).where(Device.id == device_id).with_for_update())
        if not device or (device.host,device.identity_revision) != identity or device.identity_blocked:
            raise HTTPException(409, 'Định danh thay đổi trong lúc kiểm tra; kết quả không được áp dụng.')
        session.add(AuditLog(actor=actor, action='snmp.test', object_type='device', object_id=device_id, detail={'ok':True}))
        session.commit()
        return {'ok':True, 'source':'snmp', **result}

    @app.put('/api/v2/devices/{device_id}/snmp/config')
    async def configure(device_id:int, data:SnmpInput, session=Depends(get_session), actor=Depends(admin)):
        device = eligible(session, device_id)
        original_host = device.host
        original_identity_revision = device.identity_revision
        original_profile = session.get(SnmpProfile, device_id)
        original_revision = original_profile.revision if original_profile else None
        if data.enabled:
            try:
                await collect(device.host, data, system_only=True)
            except SnmpError as exc:
                raise HTTPException(502, {'code':str(exc), 'message':'Chưa lưu: kiểm tra SNMP không thành công.'}) from None
        # Re-read under lock after network I/O; never overwrite a concurrent edit.
        session.expire_all()
        device = session.scalar(select(Device).where(Device.id == device_id).with_for_update())
        eligible(session, device_id)
        profile = session.scalar(select(SnmpProfile).where(SnmpProfile.device_id == device_id).with_for_update())
        if device.host != original_host or device.identity_revision != original_identity_revision or (profile.revision if profile else None) != original_revision:
            raise HTTPException(409, 'Device or SNMP configuration changed; reload and retry')
        if profile is None:
            profile = SnmpProfile(device_id=device_id, revision=0)
            session.add(profile)
        for key,value in data.model_dump().items():
            setattr(profile,key,value)
        profile.revision += 1
        profile.next_poll_at = None
        from services.monitoring.models import SnmpSignal
        for state in session.scalars(select(SnmpSignal).where(SnmpSignal.device_id == device_id)):
            state.failures = state.successes = 0
        session.add(AuditLog(actor=actor, action='snmp.configure', object_type='device', object_id=device_id,
            detail={'version':data.version,'enabled':data.enabled,'revision':profile.revision}))
        session.commit()
        return {'device_id':device_id,'configured':True,'enabled':profile.enabled,'revision':profile.revision}

    @app.get('/api/v2/devices/{device_id}/snmp')
    def measurements(device_id:int, limit:int=Query(20,ge=1,le=100), before_id:int|None=Query(None,ge=1),
                     session=Depends(get_session), actor=Depends(viewer)):
        if not session.get(Device,device_id):
            raise HTTPException(404, 'Device not found')
        profile = session.get(SnmpProfile,device_id)
        return {**snmp_evidence(session,device_id,limit,before_id),
            'configured':profile is not None, 'enabled':profile.enabled if profile else False,
            'interval_seconds':profile.interval_seconds if profile else None,
            'watched_interfaces':profile.watched_interfaces if profile else [],
            'room':profile.room if profile else None}
