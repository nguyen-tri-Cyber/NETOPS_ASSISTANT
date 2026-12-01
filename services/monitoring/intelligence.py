"""Application-owned database context and one authenticated AI entry point."""
import json
import os

import httpx
from fastapi import Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func

from shared.contracts import sse, SSE_HEADERS
from shared.product_contracts import ProductChatInput
from services.monitoring.models import Device, Incident, AuditLog
from services.monitoring.evidence import device_evidence, classify_evidence


def context_for(session, data):
    incident = session.get(Incident, data.incident_id) if data.incident_id else None
    if data.incident_id and not incident:
        raise HTTPException(404, 'Incident not found')
    device_id = data.device_id or (incident.device_id if incident else None)
    if incident and device_id != incident.device_id:
        raise HTTPException(422, 'Incident and device do not match')
    query = select(Device).where(Device.authorized.is_(True), Device.enabled.is_(True))
    if device_id:
        query = query.where(Device.id==device_id)
    devices = session.scalars(query.order_by(Device.id).limit(50)).all()
    if device_id and not devices:
        raise HTTPException(403, 'Authorized device not found')
    counts = dict(session.execute(select(Device.status,func.count()).where(Device.authorized.is_(True),Device.enabled.is_(True)).group_by(Device.status)).all())
    evidence = {'source':'postgresql', 'status_counts':counts,
                'open_incidents':session.scalar(select(func.count()).select_from(Incident).where(Incident.recovered_at.is_(None))),
                'devices':[{'id':d.id,'alias':f'device-{d.id}','service_type':d.service_type,'status':d.status} for d in devices],
                'inventory_limit':50}
    if device_id:
        measured = device_evidence(session, device_id)
        evidence['selected_device'] = measured
        evidence['assessment'] = classify_evidence(measured)
    if incident:
        evidence['incident'] = {'id':incident.id, 'device_id':incident.device_id, 'severity':incident.severity,
                                'opened_at':incident.opened_at.isoformat(), 'recovered_at':incident.recovered_at.isoformat() if incident.recovered_at else None}
    try:
        sources = json.loads(os.getenv('NETOPS_DEVICE_LOG_SOURCES','{}'))
    except ValueError:
        sources = {}
    if not isinstance(sources,dict):
        sources = {}
    targets = [{'device_id':d.id,'alias':f'device-{d.id}','host':d.host,'port':d.port,
                'service_type':d.service_type,'log_source':sources.get(str(d.id))} for d in devices[:1] if device_id]
    question = data.question
    for d in sorted(devices, key=lambda d:len(d.host), reverse=True):
        question = question.replace(d.host, f'device-{d.id}').replace(d.name,f'device-{d.id}')
    return {'question':question, 'targets':targets, 'evidence':evidence}


def install_intelligence(app, get_session, operator):
    @app.post('/api/v2/chat')
    async def chat(data: ProductChatInput, request: Request, session=Depends(get_session), actor=Depends(operator)):
        context = context_for(session, data)
        session.add(AuditLog(actor=getattr(getattr(request.state,'principal',None),'username',actor),
                             action='ai.chat', object_type='device', object_id=data.device_id, detail={'incident_id':data.incident_id}))
        session.commit()
        async def events():
            yield sse('context', context['evidence'])
            try:
                token = os.getenv('NETOPS_INTERNAL_TOKEN','')
                if not token:
                    raise ValueError('Internal authentication missing')
                base = os.getenv('AGENT_BASE_URL','http://127.0.0.1:8000').rstrip('/')
                async with httpx.AsyncClient(timeout=httpx.Timeout(180,connect=3),trust_env=False) as client:
                    async with client.stream('POST',base+'/api/v2/chat',json=context,headers={'Authorization':'Bearer '+token}) as response:
                        response.raise_for_status()
                        async for chunk in response.aiter_bytes():
                            if await request.is_disconnected():
                                return
                            yield chunk
            except (httpx.HTTPError, ValueError):
                yield sse('error',{'code':'AGENT_UNAVAILABLE','message':'Trợ lý AI chưa sẵn sàng. Kiểm tra Agent, Gateway và MCP; bằng chứng PostgreSQL vẫn có sẵn.'})
                yield sse('done',{'status':'error'})
        return StreamingResponse(events(),media_type='text/event-stream',headers=SSE_HEADERS)
