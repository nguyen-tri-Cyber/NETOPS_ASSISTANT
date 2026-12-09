"""Application-owned, bounded operational reads. Never accepts SQL or writes."""
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

from fastapi import HTTPException
from sqlalchemy import func, select, or_, case

from shared.data_access import DataQuery, DATA_FIELDS
from shared.target_classification import CATEGORY_LABELS, KIND_LABELS
from shared.timestamps import utc_iso, vietnam_time
from shared.measurement_semantics import measurement_for, MEASUREMENT_INSTRUCTIONS
from services.monitoring.models import (Device, CheckResult, Metric, Incident,
    DiagnosticResult, Notification, AuditLog, ApiUser, RuntimeSetting)


# Explicit projections prevent a future credential column from being exposed.
SPECS = {
    'devices': (Device, 'created_at'),
    'checks': (CheckResult, 'checked_at'),
    'metrics': (Metric, 'measured_at'),
    'incidents': (Incident, 'opened_at'),
    'diagnostics': (DiagnosticResult, 'measured_at'),
    'notifications': (Notification, 'created_at'),
    'audit': (AuditLog, 'occurred_at'),
    'users': (ApiUser, None),
}
ADMIN_RESOURCES = {'users', 'audit', 'settings'}
LABELS = {'devices':'Thiết bị', 'checks':'Phép kiểm tra', 'metrics':'Telemetry',
          'incidents':'Sự cố', 'diagnostics':'Chẩn đoán', 'notifications':'Thông báo',
          'audit':'Nhật ký vận hành', 'users':'Tài khoản', 'settings':'Cấu hình thông báo',
          'knowledge':'Chức năng của công cụ'}
KNOWLEDGE = [
    {'id': 1, 'name':'ICMP / Ping', 'description':'RTT chỉ tính gói có Echo Reply. Số gói gửi/nhận và tỷ lệ không phản hồi chỉ áp dụng cho mẫu ICMP đã đo; không suy ra mất gói TCP/HTTPS hay kết luận website, thiết bị ngừng hoạt động.'},
    {'id': 2, 'name':'DNS', 'description':'Kiểm tra phân giải tên miền tại nguồn đo. EAI_NONAME chưa xác minh phản hồi DNS authoritative; không tự kết luận tên miền không tồn tại toàn cầu.'},
    {'id': 3, 'name':'TCP', 'description':'Kiểm tra thiết lập kết nối đến host và cổng. Kết nối TCP thành công chưa chứng minh HTTP, TLS hay nội dung ứng dụng hoạt động.'},
    {'id': 4, 'name':'HTTP / HTTPS / Website', 'description':'Website có URL được tách thành hostname, cổng và đường dẫn. HTTP kiểm tra phản hồi HTTP; HTTPS đi qua DNS → TCP → TLS → HTTP. DNS thất bại thì các bước sau chưa được đánh giá. DNS/TCP trong chẩn đoán là phép kiểm tra bổ sung, không thay đổi dịch vụ đã khai báo.'},
    {'id': 5, 'name':'TLS', 'description':'Kiểm tra bắt tay TLS và chứng chỉ ở host/cổng đã khai báo; không đánh giá đầy đủ chức năng ứng dụng.'},
    {'id': 6, 'name':'Telemetry', 'description':'Chỉ có các metrics đã lưu trong hệ thống. Chưa có nguồn CPU, bộ nhớ, băng thông hoặc packet loss định lượng thì không được suy ra các chỉ số đó.'},
    {'id': 7, 'name':'AI / quyền đọc dữ liệu', 'description':'AI có thể tra cứu dữ liệu vận hành toàn hệ thống, gồm cả thiết bị tạm dừng và chưa cấp phép. Tài khoản, audit, cấu hình thông báo chỉ dành cho admin. Không đọc mật khẩu, token, phiên đăng nhập hay log thô. Quyền đọc không cấp quyền sửa dữ liệu hoặc dò mạng; chẩn đoán trực tiếp tối đa 2 phép/lượt trên đích được cấp phép.'},
    {'id': 8, 'name':'Sự cố / thông báo / thời gian', 'description':'Trạng thái và sự cố được ghi nhận từ các phép đo, không tự xác nhận nguyên nhân gốc. Nhật ký thông báo cho biết trạng thái gửi đã lưu. Dữ liệu thời gian có timezone; giao diện dùng UTC+7. Dữ liệu quá hạn cần đo lại để xác nhận hiện tại.'},
]
SECRET_KEY = re.compile(r'password|passwd|secret|token|authorization|cookie|api.?key|credential|session', re.I)
AUDIT_KEYS = {'incident_id', 'device_id', 'enabled', 'authorized', 'service_type', 'protocol',
              'target_category', 'target_kind',
              'source', 'status', 'role', 'resource', 'total', 'limit', 'returned', 'group_by', 'aggregate'}
DIAGNOSTIC_KEYS = {'ok', 'simulated', 'data', 'error', 'name', 'error_code', 'error_kind',
                   'dns_reason', 'measured_at', 'source', 'protocol', 'status', 'http_status',
                   'latency_ms', 'cert_expires_at', 'reachable', 'open', 'returncode', 'count',
                   'address_count', 'line_count', 'truncated', 'notice', 'message',
                   'rtt_ms','packets_sent','echo_replies','icmp_no_reply_percent','sample_complete',
                   'check_duration_ms'}


def safe_value(value):
    if isinstance(value, datetime):
        return utc_iso(value)
    if isinstance(value, dict):
        return {str(k):safe_value(v) for k, v in value.items() if not SECRET_KEY.search(str(k))}
    if isinstance(value, list):
        return [safe_value(v) for v in value[:100]]
    if not isinstance(value, str):
        return value
    value = re.sub(r'(?i)(bearer\s+|(?:password|token|secret|api[_-]?key)\s*[:=]\s*)[^\s&;,]+', r'\1[ẩn]', value)
    def clean_url(match):
        try:
            parts = urlsplit(match.group())
            host = parts.netloc.rsplit('@', 1)[-1]
            query = urlencode([(k, '[ẩn]' if SECRET_KEY.search(k) else v) for k, v in parse_qsl(parts.query, keep_blank_values=True)])
            return urlunsplit((parts.scheme, host, parts.path, query, ''))
        except ValueError:
            return '[URL không hợp lệ]'
    value = re.sub(r'https?://[^\s]+', clean_url, value)
    # Paths may themselves contain query credentials, without a URL scheme.
    return re.sub(r'(?i)([?&](?:token|api[_-]?key|password|secret|authorization)=)[^&#\s]*', r'\1[ẩn]', value)


def resources_for(role):
    return [name for name in LABELS if role == 'admin' or name not in ADMIN_RESOURCES]


def check_measurement_context(session, statement, query):
    total, successful, timeouts, first, last = session.execute(statement.with_only_columns(
        func.count(CheckResult.id), func.sum(case((CheckResult.ok.is_(True), 1), else_=0)),
        func.sum(case((CheckResult.error_code == 'TIMEOUT', 1), else_=0)),
        func.min(CheckResult.checked_at), func.max(CheckResult.checked_at))).one()
    protocols = session.scalars(statement.with_only_columns(Device.service_type).distinct().limit(7)).all()
    return {'protocols':sorted(protocols), 'definitions':{p:measurement_for(p) for p in protocols},
            'protocol_scope':'current inventory configuration; historical protocol changes are not snapshotted',
            'total_checks':total, 'successful_checks':int(successful or 0),
            'failed_checks':total-int(successful or 0), 'timeout_checks':int(timeouts or 0),
            'first_at':utc_iso(first), 'last_at':utc_iso(last),
            'outcome_filter':{k:v for k,v in {'ok':query.ok, 'error_code':query.error_code}.items() if v is not None},
            'population_scope':'same target/time filters before ok/error_code filters; all matching rows, not just this page',
            'interpretation':MEASUREMENT_INSTRUCTIONS}


def execute_query(session, query: DataQuery, role: str):
    if role not in ('admin', 'operator') or query.resource not in resources_for(role):
        raise HTTPException(403, {'code':'AI_DATA_FORBIDDEN', 'message':'Tài khoản hiện tại không được đọc nhóm dữ liệu này.'})
    result = {'resource':query.resource, 'source':'postgresql',
              'observed_at':utc_iso(datetime.now(timezone.utc)),
              'query':query.model_dump(mode='json', exclude_none=True),
              'records':[], 'total':0, 'next_before_id':None}
    active = query.model_dump(exclude_none=True, exclude={'resource','limit','aggregate'})
    if query.resource in ('knowledge', 'settings'):
        if set(active) - {'search', 'before_id', 'fields'} or query.aggregate != 'values':
            raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID'})
        if query.fields and any(field not in DATA_FIELDS[query.resource].split() for field in query.fields):
            raise HTTPException(422, {'code':'AI_DATA_FIELD_INVALID'})
        if query.resource == 'knowledge':
            result['source'] = 'application.catalog'
            rows = KNOWLEDGE
        else:
            setting = session.get(RuntimeSetting, 'telegram')
            value = setting.value if setting and isinstance(setting.value, dict) else {}
            rows = [{'id':1, 'name':'Telegram', 'enabled':value.get('enabled', False),
                     'configured_destinations':len(value.get('chat_ids', [])) if isinstance(value.get('chat_ids', []), list) else 0,
                     'notice':'Chỉ cấu hình lưu trong DB; giá trị môi trường và trạng thái gửi thực tế không được suy ra ở đây.'}]
        if query.search:
            matching = [row for row in rows if query.search.casefold() in json.dumps(row, ensure_ascii=False).casefold()]
            if not matching and query.resource == 'knowledge':
                terms = set(re.findall(r'\w+', query.search.casefold())) - {'the','and','or','does','why','how','a','an','of','for','to','is','in'}
                matching = [row for row in rows if terms.intersection(re.findall(r'\w+', json.dumps(row, ensure_ascii=False).casefold()))]
                result['search_mode'] = 'keywords'
            rows = matching
        result['total'] = len(rows)
        rows = sorted((r for r in rows if not query.before_id or r['id'] < query.before_id), key=lambda r:r['id'], reverse=True)
        result['records'] = safe_value(rows[:query.limit])
        if query.fields:
            result['records'] = [{k:v for k,v in row.items() if k == 'id' or k in query.fields} for row in result['records']]
        if len(rows) > query.limit:
            result['next_before_id'] = rows[query.limit - 1]['id']
        return result
    model, time_field = SPECS[query.resource]
    fields = DATA_FIELDS[query.resource]
    statement = select(model)
    device_model = query.resource == 'devices'
    related = query.resource in ('checks', 'metrics', 'incidents', 'diagnostics', 'notifications')
    if query.resource == 'notifications':
        statement = statement.join(Incident, Notification.incident_id == Incident.id).join(Device, Incident.device_id == Device.id)
    elif related:
        statement = statement.join(Device, model.device_id == Device.id)
    filters = []
    outcome_filters = []
    for name in ('device_id', 'service_type', 'target_category', 'target_kind', 'enabled', 'authorized'):
        value = getattr(query, name)
        if value is None:
            continue
        if not (device_model or related):
            raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':name})
        column = Device.id if name == 'device_id' else getattr(Device, name)
        filters.append(column == value)
    if query.search:
        if device_model or related:
            filters.append(or_(Device.name.icontains(query.search, autoescape=True), Device.host.icontains(query.search, autoescape=True)))
        else:
            column = ApiUser.username if query.resource == 'users' else AuditLog.action
            filters.append(column.icontains(query.search, autoescape=True))
    if query.incident_id is not None:
        column = Incident.id if query.resource == 'incidents' else Notification.incident_id if query.resource == 'notifications' else None
        if column is None:
            raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':'incident_id'})
        filters.append(column == query.incident_id)
    if query.status is not None:
        if query.resource == 'incidents' and query.status in ('open', 'recovered', 'superseded'):
            status_filters = {'open': Incident.is_open, 'recovered': Incident.recovered_at.is_not(None),
                              'superseded': Incident.superseded_at.is_not(None)}
            filters.append(status_filters[query.status])
        elif query.resource in ('devices', 'notifications'):
            filters.append(model.status == query.status)
        else:
            raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':'status'})
    if query.ok is not None:
        if query.resource != 'checks':
            raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':'ok'})
        outcome_filters.append(CheckResult.ok == query.ok)
    exact_filters = {'error_code':('checks', 'error_code'), 'metric_name':('metrics','name'),
                     'protocol':('diagnostics','protocol'), 'severity':('incidents','severity'),
                     'channel':('notifications','channel'), 'actor':('audit diagnostics','actor'),
                     'action':('audit','action'), 'role':('users','role')}
    for name, (resources, column_name) in exact_filters.items():
        value = getattr(query, name)
        if value is not None:
            if query.resource not in resources.split():
                raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':name})
            destination = outcome_filters if name == 'error_code' else filters
            destination.append(getattr(model, column_name) == value)
    if query.fields and any(field not in fields.split() for field in query.fields):
        raise HTTPException(422, {'code':'AI_DATA_FIELD_INVALID'})
    for name in ('since', 'until'):
        value = getattr(query, name)
        if value:
            if not time_field:
                raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':name})
            column = getattr(model, time_field)
            filters.append(column >= value if name == 'since' else column <= value)
    population = statement.where(*filters)
    statement = population.where(*outcome_filters)
    result['total'] = session.scalar(select(func.count()).select_from(statement.subquery()))
    if query.resource == 'checks':
        result['measurement_context'] = check_measurement_context(session, population, query)
    if query.aggregate == 'stats':
        if query.resource not in ('checks', 'metrics') or query.group_by or query.before_id:
            raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':'aggregate'})
        if query.resource == 'metrics' and not query.metric_name:
            raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':'metric_name'})
        if query.resource == 'checks' or query.metric_name == 'latency':
            protocols = session.scalars(statement.with_only_columns(Device.service_type).distinct().limit(2)).all()
            if len(protocols) > 1:
                raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':'service_type',
                                         'message':'Latency statistics require a single protocol.'})
            if query.resource == 'metrics':
                result['measurement_context'] = {'protocols':protocols,
                    'definitions':{p:measurement_for(p) for p in protocols}, 'interpretation':MEASUREMENT_INSTRUCTIONS}
        field = 'latency_ms' if query.resource == 'checks' else 'value'
        if query.resource == 'metrics':
            units = session.scalars(statement.with_only_columns(Metric.unit).distinct().limit(2)).all()
            if len(units) > 1:
                raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':'unit'})
        column = getattr(model, field)
        samples, minimum, maximum, average = session.execute(statement.with_only_columns(
            func.count(column), func.min(column), func.max(column), func.avg(column))).one()
        result['stats'] = {'field':field, 'samples':samples, 'min':minimum, 'max':maximum, 'average':average}
        if query.resource == 'metrics':
            result['stats']['unit'] = units[0] if units else None
        return result
    if query.group_by:
        if query.before_id or query.aggregate == 'count':
            raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':'group_by'})
        # No joined field can bypass the projection of the selected resource.
        if query.group_by not in fields.split():
            raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':'group_by'})
        column = getattr(model, query.group_by)
        grouped = statement.with_only_columns(column, func.count()).group_by(column).order_by(func.count().desc(), column).limit(query.limit + 1)
        rows = session.execute(grouped).all()
        result['groups'] = [{query.group_by:safe_value(key), 'count':count} for key, count in rows[:query.limit]]
        result['groups_truncated'] = len(rows) > query.limit
        return result
    if query.aggregate == 'count':
        if query.before_id:
            raise HTTPException(422, {'code':'AI_DATA_FILTER_INVALID', 'field':'before_id'})
        return result
    if query.before_id:
        statement = statement.where(model.id < query.before_id)
    rows = session.scalars(statement.order_by(model.id.desc()).limit(query.limit + 1)).all()
    for row in rows[:query.limit]:
        record = {field:getattr(row, field) for field in dict.fromkeys(['id', *(query.fields or fields.split())])}
        if query.resource == 'audit' and 'detail' in record:
            record['detail'] = {k:v for k,v in (row.detail or {}).items() if k in AUDIT_KEYS and isinstance(v, (str, int, float, bool, type(None)))}
        if query.resource == 'diagnostics' and 'result' in record:
            def project(value):
                if isinstance(value, dict):
                    return {k:project(v) for k,v in value.items() if k in DIAGNOSTIC_KEYS}
                return value if isinstance(value, (str, int, float, bool, type(None))) else None
            record['result'] = project(row.result)
        result['records'].append(safe_value(record))
    if len(rows) > query.limit:
        result['next_before_id'] = rows[query.limit - 1].id
    return result


def render_query(result):
    label = LABELS[result['resource']]
    header = f"{label}: "
    if 'stats' in result:
        values = result['stats']
        text = f"{header}{result['total']} bản ghi khớp bộ lọc; {values['samples']} mẫu có giá trị {values['field']}."
        if values['samples']:
            text += f" Trung bình: {values['average']}; nhỏ nhất: {values['min']}; lớn nhất: {values['max']}."
        else:
            text += ' Chưa có giá trị để tính thống kê.'
    elif 'groups' in result:
        key = result['query']['group_by']
        body = '\n'.join(f"- {safe_text(row[key])}: {row['count']}" for row in result['groups'])
        text = f"{header}{result['total']} bản ghi khớp bộ lọc.\n{body}"
        if result['groups_truncated']:
            text += '\nDanh sách nhóm đã rút gọn; cần thu hẹp bộ lọc để xem các nhóm còn lại.'
    elif result['query']['aggregate'] == 'count':
        text = (f"Có {result['total']} thiết bị được khai báo dùng dịch vụ {result['query']['service_type'].upper()}."
                if result['resource'] == 'devices' and result['query'].get('service_type') else
                f"{header}{result['total']} bản ghi khớp bộ lọc.")
    elif not result['total']:
        text = (f"Không có thiết bị nào được khai báo dùng dịch vụ {result['query']['service_type'].upper()} khớp bộ lọc."
                if result['resource'] == 'devices' and result['query'].get('service_type') else
                f"{header}không có dữ liệu khớp bộ lọc.")
    else:
        text = f"{header}hiển thị {len(result['records'])}/{result['total']} bản ghi khớp bộ lọc."
        compact_devices = (result['resource'] == 'devices' and result['query'].get('fields') and
            {'name','host','service_type'}.issubset(result['query']['fields']) and
            set(result['query']['fields']).issubset({'id','name','host','service_type','port','status','enabled','authorized','target_category','target_kind'}))
        if compact_devices and result['query'].get('service_type'):
            text = f"Có {result['total']} thiết bị được khai báo dùng dịch vụ {result['query']['service_type'].upper()}:"
            if len(result['records']) < result['total']:
                text += f" Đang hiển thị {len(result['records'])}/{result['total']}."
        lines = []
        for row in result['records']:
            if compact_devices:
                state = ('chưa cấp phép' if row.get('authorized') is False else 'tạm dừng' if row.get('enabled') is False else
                         {'online':'trực tuyến','offline':'phép đo không đạt','unknown':'chưa rõ trạng thái'}.get(row.get('status'), 'chưa rõ trạng thái'))
                line = f"**{safe_text(row['name'])}** — {safe_text(row['host'])}" + (f":{row['port']}" if row.get('port') else '')
                line += f" · {row['service_type'].upper()} · {state}"
                if row.get('target_kind'):
                    line += f" · {KIND_LABELS.get(row['target_kind'], row['target_kind'])}"
            elif result['resource'] == 'devices' and not result['query'].get('fields'):
                flags = ('đang giám sát' if row['enabled'] and row['authorized'] else 'tạm dừng' if not row['enabled'] else 'chưa cấp phép')
                line = f"#{row['id']} {safe_text(row['name'])} — {row['service_type'].upper()} {safe_text(row['host'])}" + (f":{row['port']}" if row['port'] else '')
                line += f" · {row['status']} · {flags}"
                line += f" · {CATEGORY_LABELS.get(row.get('target_category'), '')} / {KIND_LABELS.get(row.get('target_kind'), '')}"
                line += f" · đường dẫn {safe_text(row['path'])} · chu kỳ {row['interval_seconds']}s · timeout {row['timeout_seconds']}s"
            elif result['resource'] == 'knowledge' and 'name' in row and 'description' in row:
                line = f"{safe_text(row['name'])}: {safe_text(row['description'])}"
            else:
                line = ' · '.join(f"{key}: {display_value(key, value)}" for key,value in row.items() if value is not None)
            lines.append('- ' + line)
        text += '\n\n' + '\n'.join(lines)
        if not result['records']:
            text += '\nKhông còn bản ghi ở trang này.'
    if result.get('next_before_id'):
        text += f"\nCòn dữ liệu. Để xem tiếp, hỏi trang tiếp theo của {label.lower()} với before_id={result['next_before_id']}."
    if result.get('search_mode') == 'keywords':
        text += '\n\nĐối chiếu theo từ khóa trong danh mục chức năng.'
    context = result.get('measurement_context')
    if context:
        for definition in context['definitions'].values():
            text += f"\n\n{definition['label']} (ms): {definition['includes']} {definition['limitation']}"
        if 'total_checks' in context:
            text += (f"\nPhạm vi dữ liệu: {vietnam_time(context['first_at'])} → {vietnam_time(context['last_at'])}. "
                     f"Tổng {context['total_checks']} lượt; {context['successful_checks']} thành công; "
                     f"{context['failed_checks']} không đạt, trong đó {context['timeout_checks']} timeout. "
                     'Các số đếm này dùng cùng bộ lọc mục tiêu/thời gian trước bộ lọc kết quả.')
        if 'stats' in result:
            text += '\nThống kê chỉ tính mẫu có giá trị trong bộ lọc đã chọn; timeout/null không được tính bằng 0 ms.'
    category = result['query'].get('target_category')
    if category in CATEGORY_LABELS:
        text = f"Phân hệ: {CATEGORY_LABELS[category]}.\n\n" + text
    return text + f"\n\nNguồn: {result['source']} · Đọc lúc {vietnam_time(result['observed_at'])}."


def safe_text(value):
    return str(value).replace('\n', ' ').replace('\r', ' ').replace('<', '‹').replace('>', '›').replace('`', 'ˋ').replace('*', '∗').replace('[', '［').replace(']', '］')


def display_value(key, value):
    if key == 'target_category':
        return CATEGORY_LABELS.get(value, safe_text(value))
    if key == 'target_kind':
        return KIND_LABELS.get(value, safe_text(value))
    if isinstance(value, str) and (key.endswith('_at') or key in ('since','until')):
        return vietnam_time(value)
    if isinstance(value, (dict, list)):
        return safe_text(json.dumps(value, ensure_ascii=False))
    return safe_text(value)
