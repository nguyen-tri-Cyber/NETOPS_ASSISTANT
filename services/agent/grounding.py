"""Render measured claims on the server; the model may select IDs, never invent facts."""
import re
import math
from collections import Counter

from pydantic import BaseModel, ConfigDict, Field
from shared.timestamps import vietnam_time
from shared.tool_errors import ERRORS, DNS_REASONS
from shared.target_classification import CATEGORY_LABELS, KIND_LABELS
from shared.measurement_semantics import ping_description, measurement_for


class EvidenceSelection(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    observations: list[str] = Field(max_length=6)
    next_steps: list[str] = Field(max_length=3)


def check_brief(check, service):
    if check.get('ok') is True:
        return f'Lần đo gần nhất kiểm tra {service or "dịch vụ"} thành công.'
    code = check.get('error_code')
    if code in ('DNS_RESOLUTION_FAILED', 'DNS_TIMEOUT'):
        return f'Kiểm tra {service or "dịch vụ"} thất bại ở bước phân giải tên miền (DNS); chưa đánh giá được dịch vụ đích.'
    if code == 'TARGET_REJECTED':
        return 'Phép kiểm tra bị chặn vì đích nằm ngoài phạm vi được cấp phép; chưa có kết quả đo dịch vụ.'
    if code == 'TLS_CERT_INVALID':
        return f'Kiểm tra {service or "dịch vụ"} không đạt do lỗi xác minh chứng chỉ TLS.'
    if type(check.get('http_status')) is int:
        return f"Dịch vụ phản hồi HTTP {check['http_status']}, ngoài khoảng trạng thái thành công."
    if code == 'TCP_UNAVAILABLE':
        return 'Phép đo chưa thiết lập được kết nối TCP tới dịch vụ.'
    if code == 'TIMEOUT':
        return 'Phép kiểm tra hết thời gian chờ.'
    return f'Kiểm tra {service or "dịch vụ"} không thành công; chi tiết lỗi nằm trong phần bằng chứng.'


def tool_brief(result):
    code = result.data.get('error_code')
    if code in ('DNS_RESOLUTION_FAILED', 'DNS_TIMEOUT'):
        return 'Phép chẩn đoán bổ sung thất bại ở bước phân giải tên miền (DNS).'
    if code == 'ICMP_TIMEOUT':
        return 'Phép chẩn đoán ping hết thời gian chạy; chưa đủ để kết luận không có phản hồi hoặc tính tỷ lệ mất gói.'
    if code in ERRORS and ERRORS[code][0] == 'policy':
        return 'Phép chẩn đoán bổ sung bị chặn bởi phạm vi cấp phép; chưa có kết quả đo dịch vụ.'
    if not result.ok or code in ERRORS:
        return 'Phép chẩn đoán bổ sung chưa thực thi được; chưa có kết quả đo mới.'
    if result.name == 'dns_lookup':
        return 'Công cụ DNS bổ sung phân giải thành công tên miền.'
    if result.name == 'check_port':
        return {'open':'Phép chẩn đoán bổ sung kết nối TCP thành công.',
                'closed':'Phép chẩn đoán bổ sung bị từ chối kết nối TCP.',
                'timeout':'Phép chẩn đoán bổ sung hết thời gian chờ kết nối TCP.',
                'unreachable':'Phép chẩn đoán bổ sung chưa kết nối được TCP.'}.get(result.data.get('status'),
                    'Đã nhận kết quả TCP nhưng chưa rõ trạng thái.')
    if result.name == 'ping_host':
        return ping_description(result.data)
    return 'Đã đọc nhật ký; cần đối chiếu nội dung trong hệ thống.'


def build_grounding(evidence, results):
    observations, required, steps, briefs = {}, [], {}, {}
    selected = evidence.get('selected_device', {})
    alias = f"device-{selected['device_id']}" if type(selected.get('device_id')) is int else 'Thiết bị đã chọn'
    checks = selected.get('checks', [])[:3]
    service = selected.get('service_type')
    service = service.upper() if service in ('icmp', 'dns', 'tcp', 'http', 'https', 'tls') else ''
    kind = selected.get('target_kind')
    category = selected.get('target_category')
    if kind in KIND_LABELS and category in CATEGORY_LABELS:
        text = f"Mục tiêu thuộc {CATEGORY_LABELS[category]}, loại {KIND_LABELS[kind]}, phép đo {service}."
        if service == 'TCP' and kind in ('database', 'ssh'):
            text += ' Chỉ kiểm tra kết nối cổng TCP; chưa xác minh truy vấn database hoặc đăng nhập SSH.'
        observations['classification'] = text
        briefs['classification'] = text
        required.append('classification')
    for index, check in enumerate(checks):
        ref = f"check-{check.get('id', index + 1)}"
        code = check.get('error_code')
        code = code if isinstance(code, str) and re.fullmatch(r'[A-Z0-9_]{1,48}', code) else None
        state = 'thành công' if check.get('ok') is True else 'thất bại'
        text = f"{alias}: phép kiểm tra {service} {state} tại {vietnam_time(check.get('at'))}, nguồn monitoring.probe."
        if code:
            text += f" Mã lỗi: {code}."
        if code in ('DNS_RESOLUTION_FAILED', 'DNS_TIMEOUT'):
            text += ' Phép đo thất bại ở bước phân giải DNS; chưa đánh giá được TCP/TLS/HTTP trong phép đo này.'
            if index == 0:
                steps['dns'] = 'Kiểm tra lại tên miền đã nhập và cấu hình DNS từ môi trường giám sát.'
        elif code == 'TARGET_REJECTED':
            text += ' Phép đo bị chặn bởi chính sách phạm vi, không chứng minh dịch vụ đích bị hỏng.'
        if type(check.get('http_status')) is int:
            text += f" HTTP: {check['http_status']}."
        latency = check.get('latency_ms')
        if type(latency) in (int, float) and math.isfinite(latency) and latency >= 0:
            definition = measurement_for(service.lower())
            text += f" {definition['label']}: {latency} ms. {definition['limitation']}"
        if check.get('cert_expires_at'):
            text += f" Chứng chỉ TLS hết hạn: {vietnam_time(check['cert_expires_at'])}."
        observations[ref] = text
        briefs[ref] = check_brief(check, service)
        if index:
            briefs[ref] = 'Ở phép đo trước đó: ' + briefs[ref]
        if index == 0:
            required.append(ref)
    if selected and not checks:
        observations['no-checks'] = f'{alias}: chưa có phép đo đã lưu để đánh giá dịch vụ.'
        briefs['no-checks'] = 'Thiết bị này chưa có phép đo đã lưu để đánh giá dịch vụ.'
        required.append('no-checks')
    incident = evidence.get('incident')
    if incident:
        ref = f"incident-{incident['id']}"
        if incident.get('superseded_at'):
            state = f"đã kết thúc khi thay đổi định danh lúc {vietnam_time(incident['superseded_at'])}"
        elif incident.get('recovered_at'):
            state = 'đã ghi nhận phục hồi'
        elif incident.get('measurement_scope') == 'historical_identity':
            state = 'thuộc định danh trước, chưa ghi nhận phục hồi'
        else:
            state = 'vẫn đang mở, chưa ghi nhận phục hồi'
        observations[ref] = (f"Sự cố #{incident['id']} của device-{incident['device_id']} mở lúc "
                             f"{vietnam_time(incident.get('opened_at'))} và {state}. Nguồn PostgreSQL.")
        required.append(ref)
        briefs[ref] = f"Sự cố #{incident['id']} {state}."
    if 'inventory_total' in evidence:
        counts = evidence.get('status_counts', {})
        scope = CATEGORY_LABELS.get(evidence.get('target_category'), 'Toàn hệ thống')
        observations['inventory'] = (f"{scope}: {evidence['inventory_total']} thiết bị đã khai báo; "
            f"{evidence.get('monitored_total', 0)} đang được giám sát; "
            f"{counts.get('online', 0)} có trạng thái online, {counts.get('offline', 0)} có trạng thái offline, "
            f"{counts.get('unknown', 0)} chưa rõ; {evidence.get('disabled_total', 0)} tạm dừng và "
            f"{evidence.get('unauthorized_total', 0)} chưa cấp phép. "
            f"{evidence.get('open_incidents', 0)} sự cố đang mở trong phạm vi này. "
            f"Ảnh chụp PostgreSQL lúc {vietnam_time(evidence.get('observed_at'))}.")
        if not selected and evidence.get('scope') != 'historical_incident':
            required.append('inventory')
        briefs['inventory'] = (f"{scope} đang giám sát {evidence.get('monitored_total', 0)} mục tiêu: "
            f"{counts.get('online', 0)} trực tuyến, {counts.get('offline', 0)} có phép đo không đạt và "
            f"{counts.get('unknown', 0)} chưa rõ trạng thái. Có {evidence.get('open_incidents', 0)} sự cố đang mở.")
    if not selected:
        states = {'online':'online', 'offline':'offline', 'unknown':'chưa rõ'}
        for device in evidence.get('devices', [])[:50]:
            ref = f"device-{device['id']}"
            observations[ref] = (f"{ref}: trạng thái {states.get(device.get('status'), 'chưa rõ')} "
                                 'trong ảnh chụp PostgreSQL; chưa phải kết luận nguyên nhân gốc.')
            briefs[ref] = f"Thiết bị #{device['id']} có trạng thái {states.get(device.get('status'), 'chưa rõ')} trong dữ liệu giám sát."
    for index, result in enumerate(results, 1):
        if result.name == 'monitoring_evidence' or result.simulated:
            continue
        ref = f'tool-{index}'
        data = result.data
        code = data.get('error_code')
        prefix = f"Công cụ {result.name}, nguồn MCP, lúc {vietnam_time(data.get('measured_at'))}: "
        if code in ERRORS:
            kind, detail = ERRORS[code]
            text = prefix + f'{code} — {detail}'
            if code in ('DNS_RESOLUTION_FAILED', 'DNS_TIMEOUT'):
                steps['dns'] = 'Kiểm tra lại tên miền đã nhập và cấu hình DNS từ môi trường giám sát.'
            if data.get('dns_reason') in DNS_REASONS:
                text += f" {data['dns_reason']}: {DNS_REASONS[data['dns_reason']]}"
            if kind != 'measurement':
                text += ' Công cụ không thực thi được phép đo hợp lệ; chưa có kết luận mới về đích.'
                steps['mcp'] = 'Kiểm tra kết nối và quyền truy cập dịch vụ công cụ, rồi thử lại.'
        elif not result.ok:
            text = prefix + 'không có kết quả đo hợp lệ; chưa có kết luận mới về đích.'
        elif result.name == 'dns_lookup':
            count = data.get('address_count')
            text = prefix + (f'phân giải được {count} địa chỉ.' if type(count) is int else 'phân giải thành công.')
            text += ' Kết quả chỉ áp dụng cho môi trường MCP tại thời điểm này.'
        elif result.name == 'check_port':
            state = {'open': 'kết nối TCP thành công', 'closed': 'kết nối TCP bị từ chối',
                     'timeout': 'kết nối TCP hết thời gian chờ', 'unreachable': 'không thiết lập được kết nối TCP'}
            text = prefix + state.get(data.get('status'), 'đã nhận kết quả TCP, chưa rõ trạng thái') + '.'
        elif result.name == 'ping_host':
            text = prefix + ('có phản hồi ICMP.' if data.get('reachable') else 'không ghi nhận phản hồi ICMP; chưa đủ để kết luận HTTPS ngừng hoạt động.')
        elif result.name == 'read_log':
            text = prefix + 'đã đọc nhật ký; nội dung thô cần người vận hành đối chiếu trong hệ thống.'
        else:
            continue
        observations[ref] = text
        briefs[ref] = tool_brief(result)
        required.append(ref)
    if not observations:
        observations['no-evidence'] = 'Chưa có bằng chứng đo phù hợp để kết luận.'
        briefs['no-evidence'] = observations['no-evidence']
        required.append('no-evidence')
    steps['refresh'] = ('Đối chiếu lịch sử phép đo của định danh tại thời điểm mở sự cố.'
                        if evidence.get('scope') == 'historical_incident'
                        else 'Đo lại thiết bị và đối chiếu kết quả mới với sự cố đang xem.')
    dns_failed = bool(checks and checks[0].get('error_code') in ('DNS_RESOLUTION_FAILED', 'DNS_TIMEOUT'))
    live_dns_failed = any(not r.simulated and r.data.get('error_code') in ('DNS_RESOLUTION_FAILED', 'DNS_TIMEOUT') for r in results)
    different_dns = (dns_failed and any(r.name == 'dns_lookup' and r.ok and not r.simulated for r in results)
                     or bool(checks and checks[0].get('ok') is True and live_dns_failed))
    live_problem = any(not r.simulated and (not r.ok or r.data.get('error_code')
        or r.name == 'check_port' and r.data.get('status') != 'open'
        or r.name == 'ping_host' and not r.data.get('reachable')) for r in results)
    return {'observations': observations, 'required': required, 'next_steps': steps, 'briefs':briefs,
            'different_dns':different_dns, 'needs_verification':not checks or checks[0].get('ok') is not True or live_problem}


def render_grounded_answer(raw, grounding):
    raw = raw.strip()
    if raw.startswith('```json') and raw.endswith('```'):
        raw = raw[7:-3].strip()
    selection = EvidenceSelection.model_validate_json(raw)
    if any(ref not in grounding['observations'] for ref in selection.observations):
        raise ValueError('Unknown evidence reference')
    if any(ref not in grounding['next_steps'] for ref in selection.next_steps):
        raise ValueError('Unknown verification step')
    refs = list(dict.fromkeys(grounding['required'] + selection.observations))
    briefs = grounding['briefs']
    facts = list(dict.fromkeys(briefs[ref] for ref in refs if not ref.startswith(('tool-', 'incident-'))))
    tool_counts = Counter(briefs[ref] for ref in refs if ref.startswith('tool-'))
    for text, count in tool_counts.items():
        prefix = 'Phép chẩn đoán bổ sung '
        if count > 1 and text.startswith(prefix):
            text = f'{count} phép chẩn đoán bổ sung cùng ' + text[len(prefix):]
        facts.append(text)
    context = [briefs[ref] for ref in refs if ref.startswith('incident-')]
    if grounding['different_dns']:
        context.append('Kết quả DNS khác nguồn hoặc thời điểm; cần đối chiếu trước khi kết luận.')
    if grounding['needs_verification']:
        context.append('Chưa đủ bằng chứng để xác định nguyên nhân gốc.')
    step_ids = selection.next_steps or (list(grounding['next_steps'])[:1] if grounding['needs_verification'] else [])
    paragraphs = [' '.join(facts), ' '.join(context)]
    if step_ids:
        paragraphs.append(grounding['next_steps'][step_ids[0]])
    return '\n\n'.join(p for p in paragraphs if p)


GROUNDING_INSTRUCTION = (
    'Chỉ trả JSON {"observations":["mã bằng chứng"],"next_steps":["mã bước kiểm chứng"]}. '
    'Chọn tối đa 6 observations và 3 next_steps trong monitoring_evidence.data.grounding. '
    'Không thêm trường, không viết câu kết luận tự do. Dữ liệu hiện tại có ưu tiên cao hơn lịch sử hội thoại. '
    'Mã lỗi DNS không chứng minh server chết. Giờ hiển thị là giờ Việt Nam UTC+7. Câu hỏi: '
)


async def guard_answer(chunks, grounding):
    """Buffer provider text: unvalidated tokens must never reach the operator."""
    parts, size = [], 0
    async for chunk in chunks:
        if chunk['event'] == 'delta':
            text = chunk['data'].get('text', '')
            size += len(text)
            if size <= 32768:
                parts.append(text)
        else:
            yield chunk
    try:
        if size > 32768:
            raise ValueError('Oversized answer')
        answer = render_grounded_answer(''.join(parts), grounding)
    except ValueError:
        yield {'event':'notice', 'data':{'message':
            'Phản hồi AI không đạt kiểm tra bằng chứng. Đang hiển thị bản tóm tắt từ dữ liệu đo; chưa xác nhận nguyên nhân gốc.'}}
        answer = render_grounded_answer('{"observations":[],"next_steps":[]}', grounding)
    yield {'event':'delta', 'data':{'text':answer}}
