"""Chat integration: natural-language planning followed by verified DB reads."""
import os
import re
import unicodedata
from datetime import datetime, timezone

import httpx
from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from shared.contracts import sse
from shared.data_access import DataPlan, DataPlanRequest, DataQuery
from services.monitoring.ai_data import execute_query, render_query, resources_for
from services.monitoring.models import AuditLog


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.lower().replace('đ','d')) if not unicodedata.combining(c))


def quick_plan(question):
    """Common inventory questions work even when the model is unavailable."""
    text = normalized(question).strip(' ?.!')
    if re.fullmatch(r'(?:cac |nhung |danh sach |liet ke |cho (?:minh|toi) xem )?(?:thiet bi|dich vu)(?: dang (?:quan tri|giam sat))?(?: (?:ten (?:la )?gi|nao|hien co|da khai bao))?', text):
        return DataPlan(queries=[DataQuery(resource='devices',
            **({'enabled':True, 'authorized':True} if 'dang giam sat' in text else {}))])
    if text in ('ai doc duoc du lieu gi', 'ai co quyen gi', 'cong cu co chuc nang gi'):
        return DataPlan(queries=[DataQuery(resource='knowledge')])
    return None


def should_plan(question):
    text = normalized(question)
    if is_data_question(question):
        return True
    if re.match(r'^(?:xin chao|chao ban|hello|hi|cam on)\b', text) and len(text.split()) < 8:
        return False
    # Keep explicit live diagnostics and the existing evidence analysis flow.
    return not re.search(r'\b(?:ping|chay chan doan|chan doan truc tiep|phan tich tinh trang hien tai)\b', text)


def is_data_question(question):
    text = normalized(question).strip(' ?.!')
    return bool(re.fullmatch(r'(?:xem tiep|trang sau|next(?: page)?|more)', text) or re.search(
        r'\b(?:lich su|da luu|danh sach|liet ke|bao nhieu|tong so|so luong|cau hinh|tai khoan|nhat ky|thong bao|trang tiep|stored|list|history|count|names?|hosts?|last \d+)\b', text))


def failed_read_events():
    return [sse('error', {'code':'AI_DATA_PLAN_UNAVAILABLE',
        'message':'Chưa lập được truy vấn dữ liệu hợp lệ. Hãy nêu rõ loại dữ liệu, thiết bị hoặc khoảng thời gian cần xem; chưa chạy phép dò mạng.'}),
        sse('done', {'status':'error'})]


def simple_count_question(question):
    return bool(re.fullmatch(
        r'(?:hien (?:tai )?)?(?:co )?(?:bao nhieu|tong so|so luong) (?:thiet bi|may chu|dich vu)'
        r'(?: (?:dang hoat dong|hoat dong|mat ket noi|online|offline|chua ro|tam dung|chua duoc cap phep|da khai bao))?',
        normalized(question).strip(' ?.!')))


async def request_data_plan(data, role):
    plan = quick_plan(data.question)
    if plan is not None or not should_plan(data.question):
        return plan
    if not os.getenv('NETOPS_INTERNAL_TOKEN', ''):
        raise ValueError('Internal AI services are not configured')
    payload = DataPlanRequest(question=data.question, device_id=data.device_id,
        messages=[m.model_dump() for m in data.messages],
        observed_at=datetime.now(timezone.utc), resources=resources_for(role))
    base = os.getenv('LLM_BASE_URL', 'http://127.0.0.1:8001').rstrip('/')
    async with httpx.AsyncClient(timeout=httpx.Timeout(40, connect=2), trust_env=False) as client:
        response = await client.post(base + '/v1/data-plan', json=payload.model_dump(mode='json'))
        response.raise_for_status()
        return DataPlan.model_validate(response.json())


def principal_role(request, actor):
    principal = getattr(request.state, 'principal', None)
    return principal.role if principal else actor


def read_results(session, plan, role, actor):
    results = []
    for query in plan.queries:
        try:
            result = execute_query(session, query, role)
            results.append({'name':'query_data', 'ok':True, 'simulated':False,
                            'source':result['source'], 'data':result})
            session.add(AuditLog(actor=actor, action='ai.data.read', object_type=query.resource,
                detail={'resource':query.resource, 'total':result['total'],
                        'returned':len(result['records']), 'limit':query.limit,
                        'aggregate':query.aggregate, 'group_by':query.group_by}))
        except HTTPException as exc:
            code = 'AI_DATA_FORBIDDEN' if exc.status_code == 403 else 'AI_DATA_FILTER_INVALID'
            message = ('Tài khoản hiện tại không được đọc nhóm dữ liệu này.' if exc.status_code == 403
                       else 'Bộ lọc không phù hợp với nhóm dữ liệu; chưa thực hiện truy vấn này.')
            results.append({'name':'query_data', 'ok':False, 'simulated':False, 'source':'application',
                            'data':{'resource':query.resource, 'error_code':code}, 'error':message})
    session.commit()
    return results


async def data_events(session, data, request, actor):
    """Return None for the existing diagnosis path; errors never become data facts."""
    role = principal_role(request, actor)
    try:
        plan = await request_data_plan(data, role)
    except (httpx.HTTPError, ValueError, TypeError):
        if is_data_question(data.question):
            return failed_read_events()
        return [sse('notice', {'message':'Chưa lập được truy vấn dữ liệu mở rộng. Phần phân tích tiếp theo chỉ dùng bằng chứng hiện có.'})]
    if plan is None or not plan.queries:
        if is_data_question(data.question):
            return failed_read_events()
        return None
    results = read_results(session, plan, role, actor)
    events = [sse('meta', {'source':'monitoring.data', 'simulated':False})]
    for index, result in enumerate(results, 1):
        events.append(sse('tool_result', {'call_id':f'data-{index}', **result}))
    text = '\n\n'.join(render_query(r['data']) if r['ok'] else r['error'] for r in results)
    events.append(sse('delta', {'text':text}))
    if not all(r['ok'] for r in results):
        events.append(sse('error', {'code':'AI_DATA_QUERY_FAILED', 'message':'Một số truy vấn chưa thực hiện được. Chi tiết nằm trong bằng chứng và công cụ.'}))
    events.append(sse('done', {'status':'ok' if all(r['ok'] for r in results) else 'error'}))
    return events


def install_data_reader(app, get_session, operator):
    @app.post('/api/v2/ai/data/query')
    def read_data(query: DataQuery, request: Request, session=Depends(get_session), actor=Depends(operator)):
        role = principal_role(request, actor)
        result = execute_query(session, query, role)
        session.add(AuditLog(actor=actor, action='ai.data.read', object_type=query.resource,
            detail={'resource':query.resource, 'total':result['total'], 'returned':len(result['records'])}))
        session.commit()
        return JSONResponse(result, headers={'Cache-Control':'no-store'})
