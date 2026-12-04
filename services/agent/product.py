"""Production orchestration using the AI gateway, real MCP and measured evidence."""
import asyncio
import json
import os
import re
import secrets
import unicodedata
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import Header, HTTPException, Request
from fastapi.responses import StreamingResponse

from shared.contracts import ToolCall, ToolResult, sse, SSE_HEADERS, MAX_LIVE_DIAGNOSTICS
from shared.product_contracts import ProductAgentRequest
from services.agent.llm_client import request_plan, stream_answer, LLMGatewayError
from services.agent.mcp_client import execute_real_mcp_tool, MCPExecutionError
from services.agent.tool_handler import validate_tool_plan, ToolValidationError
from shared.tool_errors import ERRORS, DNS_REASONS, error_data
from shared.timestamps import utc_iso
from services.agent.grounding import build_grounding, guard_answer, GROUNDING_INSTRUCTION


def is_casual_greeting(question):
    """Keep greetings out of the monitoring-analysis and tool-execution flow."""
    normalized = unicodedata.normalize('NFKD', question.casefold())
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    normalized = re.sub(r'[^a-z0-9]+', ' ', normalized).strip()
    return len(normalized) <= 64 and re.fullmatch(
        r'(?:hi|hello|hey|xin chao|chao(?: ban)?|cam on|thanks|thank you)'
        r'(?:\s+(?:ban|nhe|nha|a|nhi|thoi|thui|ad|netops))*',
        normalized,
    ) is not None


def bind_call(call, targets):
    """Model chooses aliases; only the server can bind real targets and configured log sources."""
    if call.name == 'read_log':
        allowed = {t.log_source for t in targets if t.log_source}
        if call.arguments.get('log_id') not in allowed:
            raise ToolValidationError('LOG_NOT_CONFIGURED', 'Chưa cấu hình nguồn nhật ký cho thiết bị này.')
        validate_tool_plan([call])
        return call
    target = next((t for t in targets if t.alias == call.arguments.get('host')), None)
    if target is None:
        raise ToolValidationError('DEVICE_SCOPE', 'AI chỉ được kiểm tra thiết bị đã chọn và cấp phép.')
    args = dict(call.arguments)
    args['host'] = target.host
    if call.name == 'check_port':
        port = target.port or (443 if target.service_type in ('https','tls') else 80 if target.service_type=='http' else None)
        if not port or args.get('port') != port:
            raise ToolValidationError('PORT_SCOPE', 'Cổng do AI chọn không khớp cấu hình thiết bị.')
    bound = ToolCall(name=call.name, arguments=args)
    validate_tool_plan([bound])
    return bound


def safe_tool_result(result):
    """No host/IP or raw logs leave the private services for the model."""
    allowed = {'reachable','returncode','count','open','status','protocol','latency_ms','line_count','truncated',
               'rtt_ms','packets_sent','echo_replies','icmp_no_reply_percent','sample_complete'}
    data = {k:v for k,v in result.data.items() if k in allowed and isinstance(v,(str,int,float,bool,type(None)))}
    if result.name == 'dns_lookup' and result.ok:
        data['address_count'] = len(result.data.get('addresses', []))
    if 'measured_at' in result.data:
        try:
            data['measured_at'] = utc_iso(result.data['measured_at'])
        except (ValueError, TypeError, AttributeError):
            pass
    if result.data.get('source') == 'mcp_tools':
        data['source'] = 'mcp_tools'
    if not result.ok or result.data.get('error_code'):
        data.update(error_data(result.data.get('error_code')))
    if isinstance(result.data.get('dns_reason'), str) and result.data['dns_reason'] in DNS_REASONS:
        data['dns_reason'] = result.data['dns_reason']
    if result.name == 'read_log':
        data['line_count'] = result.data.get('line_count', len(result.data.get('lines', [])))
        data['notice'] = 'Nhật ký gốc chỉ được giữ trong hệ thống; cần đối chiếu bởi người vận hành.'
    return ToolResult(name=result.name, ok=result.ok, simulated=False, data=data,
                      error=None if result.ok else ERRORS[data['error_code']][1])


async def monitoring_metrics(target):
    """Use the existing authenticated monitoring MCP service for measured telemetry."""
    import httpx2
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    url = os.getenv('MONITOR_MCP_URL', '')
    token = os.getenv('MONITOR_MCP_TOKEN', '')
    if not url or not token:
        return None
    async with asyncio.timeout(12):
        async with httpx2.AsyncClient(timeout=10, trust_env=False, headers={'Authorization':'Bearer '+token}) as transport:
            async with streamable_http_client(url, http_client=transport) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    result = await session.call_tool('get_metrics', {'device_id':target.device_id, 'limit':5})
                    if result.is_error or not isinstance(result.structured_content, dict):
                        raise ValueError('Monitoring MCP invalid response')
                    return result.structured_content


async def product_events(data, request):
    yield sse('meta', {'request_id':str(uuid.uuid4()), 'simulated':False, 'source':'agent.product'})
    casual_greeting = is_casual_greeting(data.question)
    results = []
    if not casual_greeting:
        evidence_result = ToolResult(name='monitoring_evidence', ok=True, simulated=False, data=data.evidence)
        results.append(evidence_result)
        yield sse('tool_result', {'call_id':'database', **evidence_result.model_dump(), 'source':'postgresql'})
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=60) as client:
            gateway = os.getenv('LLM_BASE_URL','http://127.0.0.1:8001').rstrip('/')
            health = await client.get(gateway+'/health', timeout=3)
            health.raise_for_status()
            if health.json().get('mode') not in ('gemini', 'zoho'):
                raise LLMGatewayError('REAL_PROVIDER_REQUIRED', 'Trợ lý yêu cầu Gateway Zoho hoặc Gemini thật.')
            if data.targets and not casual_greeting:
                try:
                    metrics = await monitoring_metrics(data.targets[0])
                    if metrics is not None:
                        results[0].data['mcp_metrics'] = metrics
                        yield sse('tool_result', {'call_id':'metrics', 'name':'get_metrics','ok':True,
                                                  'simulated':False,'data':metrics,'source':'monitoring.mcp'})
                except Exception:
                    yield sse('notice', {'message':'Monitoring MCP chưa sẵn sàng; bằng chứng PostgreSQL vẫn có sẵn.'})
            allowed = ['ping_host','dns_lookup','check_port'] if data.targets and not casual_greeting else []
            if not casual_greeting and any(t.log_source for t in data.targets):
                allowed.append('read_log')
            catalog = [{'alias':t.alias,'service':t.service_type,'port':t.port,'log_source':t.log_source} for t in data.targets]
            selected = data.evidence.get('selected_device', {})
            latest = selected.get('checks', [])[:1]
            measured_context = json.dumps({'latest_check': latest,
                'target_category':selected.get('target_category'), 'target_kind':selected.get('target_kind')},
                ensure_ascii=False, separators=(',', ':'))
            prompt = ('Lời chào xã giao. Hãy đáp lại thân thiện bằng một câu tiếng Việt ngắn, hỏi người dùng cần hỗ trợ gì. '
                      'Không phân tích mạng, không liệt kê dữ liệu, không dùng Markdown. Lời nhắn: '+data.question) if casual_greeting else (
                      f'Chỉ dùng host alias trong danh sách; không tự đặt IP/cổng. Tối đa {MAX_LIVE_DIAGNOSTICS} công cụ. '
                      'Không đổi cấu hình. Mục tiêu: '+json.dumps(catalog,separators=(',',':'))+
                      '. Bằng chứng hiện tại: '+measured_context+'. Câu hỏi: '+data.question)
            try:
                plan = await request_plan(client, prompt[:2000], allowed) if allowed else None
            except LLMGatewayError:
                plan = None
                yield sse('notice', {'message':'Chưa lập được kế hoạch đo trực tiếp. Tiếp tục phân tích bằng chứng đã lưu; không có kết quả đo mới.'})
            calls = plan.calls if plan else []
            if len(calls) > MAX_LIVE_DIAGNOSTICS:
                yield sse('notice', {'message':f'Chỉ chạy tối đa {MAX_LIVE_DIAGNOSTICS} phép chẩn đoán hợp lệ; các đề xuất còn lại được bỏ qua. Phân tích vẫn tiếp tục.'})
            executed, seen = 0, set()
            for call in calls:
                if executed >= MAX_LIVE_DIAGNOSTICS:
                    break
                if await request.is_disconnected():
                    return
                try:
                    if call.name not in allowed:
                        raise ToolValidationError('TOOL_NOT_ALLOWED', 'Công cụ chưa được cấp phép.')
                    bound = bind_call(call, data.targets)
                except ToolValidationError as exc:
                    yield sse('notice', {'message':f'Bỏ qua đề xuất chẩn đoán không hợp lệ ({exc.code}); tiếp tục với bằng chứng hiện có.'})
                    continue
                signature = (bound.name, json.dumps(bound.arguments, sort_keys=True))
                if signature in seen:
                    continue
                seen.add(signature)
                executed += 1
                cid = f'live-{executed}'
                yield sse('tool_start', {'call_id':cid, **call.model_dump(), 'source':'mcp.v1'})
                try:
                    result = await execute_real_mcp_tool(client, cid, bound)
                except MCPExecutionError as exc:
                    result = ToolResult(name=call.name, ok=False, simulated=False,
                        data={**error_data(exc.code), 'measured_at':utc_iso(datetime.now(timezone.utc)), 'source':'mcp_tools'})
                safe = safe_tool_result(result)
                yield sse('tool_result', {'call_id':cid, **safe.model_dump(), 'source':'mcp.v1'})
                results.append(safe)
            grounding = None if casual_greeting else build_grounding(data.evidence, results[1:])
            if grounding:
                results[0].data['grounding'] = grounding
                yield sse('tool_result', {'call_id':'grounding', 'name':'evidence_references', 'ok':True,
                    'simulated':False, 'data':grounding, 'source':'agent.evidence_guard'})
            question = prompt if casual_greeting else GROUNDING_INSTRUCTION + data.question
            chunks = stream_answer(client, question[:2000], results, request, messages=data.messages)
            if grounding:
                chunks = guard_answer(chunks, grounding)
            async for chunk in chunks:
                yield sse(chunk['event'], chunk['data'])
            yield sse('done', {'status':'ok'})
    except (LLMGatewayError, ToolValidationError, MCPExecutionError) as exc:
        yield sse('error', {'code':exc.code,'message':exc.message})
        yield sse('done', {'status':'error'})
    except Exception:
        yield sse('error', {'code':'AI_UNAVAILABLE','message':'Không kết nối được Agent/Gateway/MCP. Bằng chứng đo vẫn có sẵn.'})
        yield sse('done', {'status':'error'})


def install_product_agent(app):
    @app.post('/api/v2/chat')
    async def chat(data: ProductAgentRequest, request: Request, authorization: str | None=Header(default=None)):
        configured = os.getenv('NETOPS_INTERNAL_TOKEN','')
        if not configured:
            raise HTTPException(503, 'Internal Agent authentication is not configured')
        if not authorization or not secrets.compare_digest(authorization, 'Bearer '+configured):
            raise HTTPException(401, 'Unauthorized')
        return StreamingResponse(product_events(data, request), media_type='text/event-stream', headers=SSE_HEADERS)
