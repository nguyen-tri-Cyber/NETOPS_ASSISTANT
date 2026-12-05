"""Product diagnostics and observability over existing, measured monitoring data."""
import asyncio
import os
from dataclasses import asdict
from typing import Literal
from types import SimpleNamespace

import httpx
from fastapi import Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from services.monitoring.models import Device, Metric, CheckResult, DiagnosticResult, AuditLog
from services.monitoring.probe import probe
from services.monitoring.schemas import DeviceInput
from shared.timestamps import utc_iso
from shared.target_classification import TargetCategory
from services.monitoring.identity_guard import probe_allowed


class DiagnosticInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    protocol: Literal['ping', 'icmp', 'dns', 'tcp', 'http', 'https', 'tls']
    port: int | None = Field(default=None, ge=1, le=65535)
    path: str | None = Field(default=None, min_length=1, max_length=256)


def diagnostic_json(row):
    data = {key:getattr(row,key) for key in ('id','device_id','measured_at','actor','protocol','source','result')}
    data['measured_at'] = utc_iso(row.measured_at)
    return data


def install_product_api(app, get_session, viewer, operator):
    @app.post('/api/v2/devices/{device_id}/diagnostics')
    async def diagnostic(device_id: int, data: DiagnosticInput, request: Request,
                         session=Depends(get_session), actor=Depends(operator)):
        device = session.get(Device, device_id)
        if not device:
            raise HTTPException(404, 'Device not found')
        if not device.enabled or not device.authorized:
            raise HTTPException(403, 'Device is not authorized or enabled')
        if not probe_allowed(session, device):
            raise HTTPException(409, 'Cần quản trị viên xác nhận lại định danh trước khi chẩn đoán.')
        expected_identity = (device.host, device.identity_revision)
        kind = 'icmp' if data.protocol == 'ping' else data.protocol
        port = data.port if data.port is not None else device.port if kind == device.service_type else None
        path = data.path if data.path is not None else device.path if kind == device.service_type else '/'
        try:
            target = DeviceInput(name=device.name, host=device.host, service_type=kind, target_scope=device.target_scope, port=port, path=path,
                                 timeout_seconds=device.timeout_seconds, authorized=True, enabled=True)
        except ValueError:
            raise HTTPException(422, 'Giao thức, phạm vi, cổng hoặc đường dẫn không phù hợp với công cụ đã chọn.')
        measured = await probe(SimpleNamespace(**target.model_dump()))
        device = session.scalar(select(Device).where(Device.id == device_id).with_for_update()
                                .execution_options(populate_existing=True))
        if (not device or (device.host,device.identity_revision) != expected_identity or
            device.identity_blocked or not device.enabled or not device.authorized):
            raise HTTPException(409, 'Định danh hoặc quyền giám sát đã đổi trong khi đo; kết quả không được áp dụng.')
        if measured.error_code == 'TARGET_REJECTED' and device.target_scope == 'network':
            raise HTTPException(403, 'Target outside allowed networks')
        result = asdict(measured)
        result.update(target_host=device.host, identity_revision=device.identity_revision)
        result['cert_expires_at'] = utc_iso(measured.cert_expires_at)
        principal = getattr(request.state, 'principal', None)
        row = DiagnosticResult(device_id=device.id, actor=principal.username if principal else actor,
                               protocol=kind, source='monitoring.probe', result=result)
        session.add(row)
        session.flush()
        session.add(AuditLog(actor=row.actor, action='diagnostic.run', object_type='device', object_id=device.id,
                             detail={'protocol':kind, 'diagnostic_id':row.id}))
        session.commit()
        return diagnostic_json(row)

    @app.get('/api/v2/devices/{device_id}/diagnostics')
    def diagnostic_history(device_id: int, before_id: int | None = Query(None, ge=1), limit: int = Query(100, ge=1, le=500), session=Depends(get_session), actor=Depends(viewer)):
        if not session.get(Device, device_id):
            raise HTTPException(404, 'Device not found')
        return [diagnostic_json(row) for row in session.scalars(select(DiagnosticResult)
                .where(DiagnosticResult.device_id==device_id, DiagnosticResult.id < before_id if before_id else True)
                .order_by(DiagnosticResult.id.desc()).limit(limit))]

    @app.get('/api/v2/topology')
    def topology(target_category: TargetCategory | None = None, session=Depends(get_session), actor=Depends(viewer)):
        devices = session.scalars(select(Device).where(Device.target_category == target_category if target_category else True)
                                  .order_by(Device.id).limit(200)).all()
        checks = session.execute(select(CheckResult.device_id, CheckResult.checked_at)
                                 .order_by(CheckResult.id.desc()).limit(2000)).all()
        latest = {}
        for device_id, checked_at in checks:
            latest.setdefault(device_id, checked_at)
        return {'source':'postgresql.devices+check_results', 'kind':'service_inventory',
                'nodes':[{'id':d.id, 'name':d.name, 'host':d.host, 'service_type':d.service_type,
                          'target_category':d.target_category, 'target_kind':d.target_kind,
                          'status':d.status, 'authorized':d.authorized, 'enabled':d.enabled,
                          'last_measured_at':utc_iso(latest.get(d.id)), 'source':'devices'} for d in devices],
                'links':[], 'physical_discovery_available':False,
                'notice':'Chưa có nguồn LLDP/CDP/SNMP xác minh liên kết vật lý. Chỉ hiển thị thiết bị và đích dịch vụ đã khai báo, không suy diễn đường truyền.'}

    @app.get('/api/v2/telemetry')
    def telemetry(device_id: int | None = None, before_id: int | None = Query(None, ge=1), limit: int = Query(500, ge=1, le=500),
                  target_category: TargetCategory | None = None, session=Depends(get_session), actor=Depends(viewer)):
        query = select(Metric)
        if target_category:
            query = query.join(Device, Metric.device_id == Device.id).where(Device.target_category == target_category)
        if before_id:
            query = query.where(Metric.id < before_id)
        if device_id is not None:
            if not session.get(Device, device_id):
                raise HTTPException(404, 'Device not found')
            query = query.where(Metric.device_id==device_id)
        rows = session.scalars(query.order_by(Metric.id.desc()).limit(limit)).all()
        return {'source':'postgresql.metrics', 'limit':limit, 'next_before_id': rows[-1].id if len(rows) == limit else None,
                'metrics':[{'id':m.id,'device_id':m.device_id,'measured_at':utc_iso(m.measured_at),
                            'name':m.name,'value':m.value,'unit':m.unit} for m in rows],
                'available_metrics':sorted({m.name for m in rows}),
                'notice':'Chỉ số đo đã lưu; chưa có nguồn CPU, bộ nhớ, băng thông hoặc packet loss định lượng.'}

    @app.get('/api/v2/services')
    async def services(actor=Depends(viewer)):
        targets = {'agent':os.getenv('AGENT_BASE_URL','http://127.0.0.1:8000'),
                   'gateway':os.getenv('LLM_BASE_URL','http://127.0.0.1:8001'),
                   'mcp_tools':os.getenv('TOOLS_BASE_URL','http://127.0.0.1:8002')}
        async def health(client, name, base):
            try:
                result = await client.get(base.rstrip('/')+'/health')
                result.raise_for_status()
                body = result.json()
                return name, {'available':True, 'mode':body.get('mode','unknown'),
                              **({key:body.get(key) for key in ('model', 'deployment')} if name == 'gateway' else {})}
            except (httpx.HTTPError, ValueError):
                return name, {'available':False, 'mode':'unknown'}
        async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
            return dict(await asyncio.gather(*(health(client,k,v) for k,v in targets.items())))
