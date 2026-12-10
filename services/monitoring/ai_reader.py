"""Chat integration: natural-language planning followed by verified DB reads."""
import os
import re
import unicodedata
import json
from datetime import datetime, timezone

import httpx
from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from shared.contracts import sse
from shared.data_access import DataPlan, DataPlanRequest, DataQuery
from shared.gateway_auth import gateway_headers
from shared.target_classification import category_for_kind
from services.monitoring.ai_data import execute_query, render_query, resources_for
from services.monitoring.models import AuditLog


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.lower().replace('đ','d')) if not unicodedata.combining(c))


def service_followup(question):
    return re.fullmatch(r'(?:con|vay|the|what about|and)\s+(?:(?:voi|dich vu|giao thuc|service)\s+)?(https|http|tls|tcp|dns|icmp)(?:\s+thi sao)?',
                        normalized(question).strip(' ?.!'))


def service_inventory_plan(question):
    """Resolve ordinary catalog filters without depending on model availability.

    The closed vocabulary deliberately leaves extra constraints to the planner.
    """
    text = ' '.join(normalized(question).strip(' ?.!').split())
    services = set(re.findall(r'\b(?:https|http|tls|tcp|dns|icmp)\b', text))
    if len(services) != 1 or not re.search(r'\b(?:thiet bi|may chu|dich vu|devices?|services?)\b', text):
        return None
    if re.search(r'\b(?:la gi|tai sao|vi sao|nguyen nhan|kiem tra|chan doan|lich su|do tre|history|latency|why|how|what is)\b', text):
        return None
    if re.search(r'\b(?:thiet bi|may chu|dich vu)\s+(?:co\s+)?ten\b', text):
        return None
    filters = {}
    if re.search(r'\bmay chu\b', text):
        filters.update(target_category='infrastructure', target_kind='server')
    constraints = [('tam dung', {'enabled':False}), ('chua cap phep', {'authorized':False}),
                   ('dang giam sat', {'enabled':True, 'authorized':True}),
                   ('truc tuyen', {'status':'online', 'enabled':True, 'authorized':True}),
                   ('mat ket noi', {'status':'offline', 'enabled':True, 'authorized':True}),
                   ('online', {'status':'online', 'enabled':True, 'authorized':True}),
                   ('offline', {'status':'offline', 'enabled':True, 'authorized':True})]
    remaining = text
    for phrase, values in constraints:
        if re.search(r'\b' + phrase + r'\b', remaining):
            if any(key in filters and filters[key] != value for key,value in values.items()):
                return None
            filters.update(values)
            remaining = re.sub(r'\b' + phrase + r'\b', ' ', remaining)
    vocabulary = set(('thiet bi may chu dich vu nao nhung cac dang dung su la co cho minh toi xem '
                      'liet ke danh sach tat ca hien tai duoc khai bao ten va dia chi ban hay voi '
                      'theo loai giao thuc bao nhieu tong so luong devices device services service '
                      'list all which use using of are names and hosts show me the').split()) | services
    if set(remaining.split()) - vocabulary:
        return None
    count = bool(re.search(r'\b(?:bao nhieu|tong so|so luong)\b', text))
    return DataPlan(queries=[DataQuery(resource='devices', service_type=next(iter(services)),
        aggregate='count' if count else 'values',
        fields=['name','host','service_type','port','status','enabled','authorized'], **filters)])


def inventory_context(messages):
    for message in reversed(messages):
        role, content = message['role'], message['content']
        marker = '\nNgữ cảnh tra cứu (bộ lọc và con trỏ): '
        if role == 'assistant' and marker in content:
            try:
                reads = json.loads(content.rsplit(marker, 1)[1])
                queries = [DataQuery.model_validate(item['query']) for item in reads]
            except (ValueError, TypeError, KeyError):
                return None
            return queries[0] if len(queries) == 1 and queries[0].resource == 'devices' else None
        if role == 'user':
            if service_followup(content):
                continue
            plan = quick_plan(content)
            return plan.queries[0] if plan and len(plan.queries) == 1 and plan.queries[0].resource == 'devices' else None
    return None


def quick_plan(question, messages=()):
    """Common inventory questions work even when the model is unavailable."""
    text = ' '.join(normalized(question).strip(' ?.!').split())
    kind_names = {'router':'router', 'switch':'switch', 'firewall':'firewall', 'may chu':'server',
                  'may ao':'vm', 'website':'website', 'api':'api', 'database':'database', 'ssh':'ssh',
                  'loai dns':'dns', 'loai tls':'tls', 'ha tang mang':'infrastructure',
                  'dich vu va website':'services', 'dich vu':'services'}
    for phrase, kind in kind_names.items():
        match = re.fullmatch(r'(?:(?:cho (?:minh|toi) xem|liet ke|danh sach|cac|nhung|co|bao nhieu|tat ca)\s+)*'
            r'(?:(?:muc tieu|thiet bi)(?: loai)?\s+)?' + re.escape(phrase) +
            r'(?:\s+(nao|dang hoat dong|truc tuyen|mat ket noi|tam dung|chua cap phep))?', text)
        if not match:
            continue
        filters = {'target_category':kind} if kind in ('infrastructure','services') else {
            'target_category':category_for_kind(kind), 'target_kind':kind}
        state = match[1]
        if state in ('dang hoat dong','truc tuyen','mat ket noi'):
            filters.update(status='offline' if state == 'mat ket noi' else 'online', enabled=True, authorized=True)
        elif state == 'tam dung':
            filters['enabled'] = False
        elif state == 'chua cap phep':
            filters['authorized'] = False
        return DataPlan(queries=[DataQuery(resource='devices', aggregate='count' if 'bao nhieu' in text else 'values',
            fields=['name','host','target_category','target_kind','service_type','port','status','enabled','authorized'], **filters)])
    inventory = service_inventory_plan(question)
    if inventory:
        return inventory
    followup = service_followup(question)
    if followup:
        previous = inventory_context(messages)
        if previous:
            return DataPlan(queries=[previous.model_copy(update={'service_type':followup[1], 'before_id':None})])
        return None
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
    return bool(service_inventory_plan(question) or service_followup(question) or
        re.search(r'\b(?:thiet bi|may chu|dich vu)\b.{0,100}\b(?:nao|bao nhieu)\b', text) or
        re.search(r'\bxem\b.{0,80}\b(?:thiet bi|may chu|dich vu)\b', text) or
        re.fullmatch(r'(?:xem tiep|trang sau|next(?: page)?|more)', text) or re.search(
        r'\b(?:lich su|da luu|danh sach|liet ke|bao nhieu|tong so|so luong|cau hinh|tai khoan|nhat ky|thong bao|trang tiep|stored|list|history|count|names?|hosts?|last \d+)\b', text))


def failed_read_events():
    return [sse('error', {'code':'AI_DATA_PLAN_UNAVAILABLE',
        'message':'Chưa lập được truy vấn dữ liệu hợp lệ. Hãy nêu rõ loại dữ liệu, thiết bị hoặc khoảng thời gian cần xem; chưa chạy phép dò mạng.'}),
        sse('done', {'status':'error'})]


def simple_count_question(question):
    return bool(re.fullmatch(
        r'(?:hien (?:tai )?)?(?:co )?(?:bao nhieu|tong so|so luong) (?:thiet bi|muc tieu)'
        r'(?: (?:dang hoat dong|hoat dong|mat ket noi|online|offline|chua ro|tam dung|chua duoc cap phep|da khai bao))?',
        normalized(question).strip(' ?.!')))


async def request_data_plan(data, role):
    plan = quick_plan(data.question, [m.model_dump() for m in data.messages])
    if plan is not None or not should_plan(data.question):
        return plan
    headers = gateway_headers()
    if not headers:
        raise ValueError('Internal AI services are not configured')
    payload = DataPlanRequest(question=data.question, device_id=data.device_id,
        target_category=data.target_category,
        messages=[m.model_dump() for m in data.messages],
        observed_at=datetime.now(timezone.utc), resources=resources_for(role))
    base = os.getenv('LLM_BASE_URL', 'http://127.0.0.1:8001').rstrip('/')
    async with httpx.AsyncClient(timeout=httpx.Timeout(40, connect=2), trust_env=False) as client:
        response = await client.post(base + '/v1/data-plan', headers=headers, json=payload.model_dump(mode='json'))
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
    from services.monitoring.discovery_ai import discovery_data_events
    discovery_events = discovery_data_events(session,data,actor,normalized(data.question))
    if discovery_events is not None:
        return discovery_events
    from services.monitoring.snmp_ai import snmp_data_events
    snmp_events = snmp_data_events(session,data,actor,normalized(data.question))
    if snmp_events is not None:
        return snmp_events
    if service_followup(data.question) and not data.messages:
        return [sse('meta', {'source':'application.conversation', 'simulated':False}),
                sse('delta', {'text':'Bạn muốn xem thiết bị dùng dịch vụ ' + service_followup(data.question)[1].upper() +
                    ', hay kết quả chẩn đoán của giao thức này? Cuộc trò chuyện chưa có ngữ cảnh để nối tiếp.'}),
                sse('done', {'status':'ok'})]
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
    if data.target_category:
        plan = DataPlan(queries=[q.model_copy(update={'target_category':data.target_category})
            if q.resource in ('devices','checks','metrics','incidents','diagnostics','notifications')
            and q.target_category is None else q for q in plan.queries])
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
