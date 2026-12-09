"""Application-owned database context and one authenticated AI entry point."""
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from shared.timestamps import utc_iso
from shared.target_classification import CATEGORY_LABELS

import httpx
from fastapi import Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func

from shared.contracts import sse, SSE_HEADERS
from shared.product_contracts import ProductChatInput
from services.monitoring.models import Device, Incident, AuditLog
from services.monitoring.ai_reader import install_data_reader, data_events, simple_count_question
from services.monitoring.evidence import device_evidence, classify_evidence


def inventory_count_status(question):
    normalized = unicodedata.normalize('NFKD', question.casefold()).replace('đ', 'd')
    normalized = ''.join(c for c in normalized if not unicodedata.combining(c))
    normalized = re.sub(r'[^a-z0-9]+', ' ', normalized)
    if not re.search(r'\b(?:bao nhieu|tong so|so luong)\s+(?:thiet bi|may chu|dich vu)\b', normalized):
        return None
    for status, words in (
        ('disabled', ('tam dung', 'ngung giam sat', 'disabled')),
        ('unauthorized', ('chua cap phep', 'unauthorized')),
        ('offline', ('offline', 'mat ket noi', 'khong hoat dong', 'ngung hoat dong')),
        ('unknown', ('chua do', 'chua ro', 'unknown')),
        ('online', ('online', 'hoat dong', 'truc tuyen')),
    ):
        if any(word in normalized for word in words):
            return status
    return 'all'


def inventory_count_answer(status, evidence):
    counts = evidence['status_counts']
    totals = {'all': evidence['inventory_total'], 'disabled': evidence['disabled_total'],
              'unauthorized': evidence['unauthorized_total']}
    count = totals.get(status, counts.get(status, 0))
    label = {'all': 'đã khai báo', 'online': 'đang hoạt động', 'offline': 'mất kết nối',
             'unknown': 'chưa có trạng thái đo', 'disabled': 'tạm dừng giám sát',
             'unauthorized': 'chưa được cấp phép giám sát'}[status]
    scope = CATEGORY_LABELS.get(evidence.get('target_category'))
    return ((f'{scope}: ' if scope else '') + f'Hiện có {count} thiết bị {label}. '
            f'Trong {evidence["monitored_total"]} thiết bị đang được giám sát: '
            f'{counts.get("online", 0)} online, {counts.get("offline", 0)} offline, '
            f'{counts.get("unknown", 0)} chưa rõ trạng thái. '
            f'Tổng số đã khai báo là {evidence["inventory_total"]}; '
            f'{evidence["disabled_total"]} thiết bị đang tạm dừng. Đây là trạng thái từ các phép đo đã lưu.')


def context_for(session, data):
    incident = session.get(Incident, data.incident_id) if data.incident_id else None
    if data.incident_id and not incident:
        raise HTTPException(404, {'code':'AI_INCIDENT_NOT_FOUND'})
    device_id = data.device_id or (incident.device_id if incident else None)
    if incident and device_id != incident.device_id:
        raise HTTPException(422, 'Incident and device do not match')
    query = select(Device).where(Device.authorized.is_(True), Device.enabled.is_(True))
    if data.target_category:
        query = query.where(Device.target_category == data.target_category)
    if device_id:
        query = query.where(Device.id==device_id)
    devices = session.scalars(query.order_by(Device.id).limit(50)).all()
    if device_id and not devices:
        raise HTTPException(403, {'code':'AI_DEVICE_UNAVAILABLE'})
    if inventory_count_status(data.question) is not None:
        device_id, incident = None, None
        devices = session.scalars(select(Device).where(Device.authorized.is_(True), Device.enabled.is_(True),
                                  Device.target_category == data.target_category if data.target_category else True)
                                  .order_by(Device.id).limit(50)).all()
    groups = session.execute(select(Device.enabled, Device.authorized, Device.status, func.count())
                             .where(Device.target_category == data.target_category if data.target_category else True)
                             .group_by(Device.enabled, Device.authorized, Device.status)).all()
    counts = {}
    for enabled, authorized, status, count in groups:
        if enabled and authorized:
            counts[status] = counts.get(status, 0) + count
    evidence = {'source':'postgresql', 'status_counts':counts,
                'target_category':data.target_category,
                'observed_at':utc_iso(datetime.now(timezone.utc)), 'display_timezone':'Asia/Ho_Chi_Minh',
                'scope':'device' if device_id else 'fleet',
                'inventory_total':sum(count for _, _, _, count in groups),
                'monitored_total':sum(counts.values()),
                'disabled_total':sum(count for enabled, _, _, count in groups if not enabled),
                'unauthorized_total':sum(count for _, authorized, _, count in groups if not authorized),
                'open_incidents':session.scalar(select(func.count()).select_from(Incident).join(Device, Incident.device_id == Device.id)
                    .where(Incident.is_open, Device.target_category == data.target_category if data.target_category else True)),
                'devices':[{'id':d.id,'alias':f'device-{d.id}','service_type':d.service_type,'status':d.status,
                            'target_category':d.target_category, 'target_kind':d.target_kind} for d in devices],
                'inventory_limit':50}
    historical_incident = incident and (incident.superseded_at is not None or
        (incident.source == 'availability' and incident.identity_revision != devices[0].identity_revision))
    if historical_incident:
        evidence['scope'] = 'historical_incident'
        evidence['devices'] = []
    elif device_id:
        measured = device_evidence(session, device_id)
        evidence['selected_device'] = measured
        evidence['assessment'] = classify_evidence(measured)
    if incident:
        evidence['incident'] = {'id':incident.id, 'device_id':incident.device_id, 'severity':incident.severity,
                                'opened_at':utc_iso(incident.opened_at), 'recovered_at':utc_iso(incident.recovered_at),
                                'superseded_at':utc_iso(incident.superseded_at), 'identity_revision':incident.identity_revision,
                                'measurement_scope':'historical_identity' if historical_incident else 'current_identity'}
    try:
        sources = json.loads(os.getenv('NETOPS_DEVICE_LOG_SOURCES','{}'))
    except ValueError:
        sources = {}
    if not isinstance(sources,dict):
        sources = {}
    targets = [{'device_id':d.id,'alias':f'device-{d.id}','host':d.host,'port':d.port,
                'service_type':d.service_type,'log_source':sources.get(str(d.id))} for d in devices[:1]
               if device_id and not historical_incident and not d.identity_blocked]
    question = data.question
    messages = [message.model_dump() for message in data.messages]
    for d in sorted(devices, key=lambda d:len(d.host), reverse=True):
        question = question.replace(d.host, f'device-{d.id}').replace(d.name,f'device-{d.id}')
        for message in messages:
            message['content'] = message['content'].replace(d.host, f'device-{d.id}').replace(d.name, f'device-{d.id}')
    return {'question':question, 'targets':targets, 'evidence':evidence, 'messages':messages}


def install_intelligence(app, get_session, operator):
    install_data_reader(app, get_session, operator)
    @app.post('/api/v2/chat')
    async def chat(data: ProductChatInput, request: Request, session=Depends(get_session), actor=Depends(operator)):
        context = context_for(session, data)
        session.add(AuditLog(actor=getattr(getattr(request.state,'principal',None),'username',actor),
                             action='ai.chat', object_type='device', object_id=data.device_id, detail={'incident_id':data.incident_id}))
        session.commit()
        async def events():
            yield sse('context', context['evidence'])
            count_status = inventory_count_status(data.question)
            if not simple_count_question(data.question):
                count_status = None
            if count_status is not None:
                yield sse('meta', {'source':'monitoring.inventory', 'simulated':False})
                yield sse('tool_result', {'call_id':'database', 'name':'monitoring_evidence',
                                         'ok':True, 'simulated':False, 'source':'postgresql',
                                         'data':context['evidence']})
                yield sse('delta', {'text':inventory_count_answer(count_status, context['evidence'])})
                yield sse('done', {'status':'ok'})
                return
            read_events = await data_events(session, data, request, actor)
            if read_events:
                for event in read_events:
                    yield event
                if any('event: done' in event for event in read_events):
                    return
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
