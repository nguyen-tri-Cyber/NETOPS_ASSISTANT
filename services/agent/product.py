"""Production orchestration reusing V1 planner, real MCP executor and Gemini stream."""
import asyncio
import json
import os
import re
import secrets
import unicodedata
import uuid

import httpx
from fastapi import Header, HTTPException, Request
from fastapi.responses import StreamingResponse

from shared.contracts import ToolCall, ToolResult, sse, SSE_HEADERS
from shared.product_contracts import ProductAgentRequest
from services.agent.llm_client import request_plan, stream_answer, LLMGatewayError
from services.agent.mcp_client import execute_real_mcp_tool, MCPExecutionError
from services.agent.tool_handler import validate_tool_plan, ToolValidationError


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
        validate_tool_plan([call], real=True)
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
    validate_tool_plan([bound], real=True)
    return bound


def safe_tool_result(result):
    """No host/IP or raw logs leave the private services for the model."""
    allowed = {'reachable','returncode','count','open','status','protocol','latency_ms','line_count','truncated'}
    data = {k:v for k,v in result.data.items() if k in allowed and isinstance(v,(str,int,float,bool,type(None)))}
    if result.name == 'dns_lookup':
        data['address_count'] = len(result.data.get('addresses', []))
    if result.name == 'read_log':
        data['line_count'] = result.data.get('line_count', len(result.data.get('lines', [])))
        data['notice'] = 'Nhật ký gốc chỉ được giữ trong hệ thống; cần đối chiếu bởi người vận hành.'
    return ToolResult(name=result.name, ok=result.ok, simulated=False, data=data,
                      error=None if result.ok else 'Công cụ thất bại; xem bằng chứng nội bộ.')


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
            if health.json().get('mode') != 'gemini':
                raise LLMGatewayError('GEMINI_REQUIRED', 'Trợ lý sản phẩm yêu cầu Gateway Gemini thật; không dùng dữ liệu mô phỏng.')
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
            prompt = ('Lời chào xã giao. Hãy đáp lại thân thiện bằng một câu tiếng Việt ngắn, hỏi người dùng cần hỗ trợ gì. '
                      'Không phân tích mạng, không liệt kê dữ liệu, không dùng Markdown. Lời nhắn: '+data.question) if casual_greeting else (
                      'Chỉ dùng host alias trong danh sách; không tự đặt IP/cổng. Tối đa 2 công cụ. '
                      'Không đổi cấu hình. Mục tiêu: '+json.dumps(catalog,separators=(',',':'))+'. Câu hỏi: '+data.question)
            plan = await request_plan(client, prompt[:2000], allowed) if allowed else None
            calls = plan.calls if plan else []
            if len(calls)>2:
                raise ToolValidationError('TOO_MANY_TOOLS','Tối đa hai phép chẩn đoán trực tiếp mỗi lượt.')
            for index, call in enumerate(calls):
                if await request.is_disconnected():
                    return
                if call.name not in allowed:
                    raise ToolValidationError('TOOL_NOT_ALLOWED','Công cụ chưa được cấp phép trong ngữ cảnh này.')
                bound = bind_call(call, data.targets)
                cid = f'live-{index+1}'
                yield sse('tool_start', {'call_id':cid, **call.model_dump(), 'source':'mcp.v1'})
                result = await execute_real_mcp_tool(client, cid, bound)
                yield sse('tool_result', {'call_id':cid, **result.model_dump(), 'source':'mcp.v1'})
                results.append(safe_tool_result(result))
            question = prompt if casual_greeting else (
                'Hãy trả lời như đang trò chuyện trực tiếp với kỹ sư vận hành, bằng tiếng Việt tự nhiên. '
                'Nêu kết quả quan trọng nhất trước, ưu tiên 1–3 đoạn ngắn; tránh mở đầu kiểu báo cáo, '
                'tiêu đề, Markdown, dấu sao, gạch đầu dòng và việc chép lại toàn bộ dữ liệu đầu vào. '
                'Giải thích ngắn bằng bằng chứng thực tế liên quan, rồi nói rõ điều gì chưa thể kết luận. '
                'Chỉ đề xuất bước tiếp theo nếu có ích; không bịa số liệu hoặc nguyên nhân gốc. '
                'Chỉ dùng danh sách khi người dùng yêu cầu hoặc câu trả lời thật sự cần nhiều bước. '
                'Câu hỏi của người dùng: '+data.question)
            async for chunk in stream_answer(client, question[:2000], results, request, real=True):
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
