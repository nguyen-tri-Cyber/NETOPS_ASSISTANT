"""tool_handler.py (TV 3) - kiểm tra & chuẩn hóa Tool Calling cho Agent.

Khớp với bộ khung hiện hành:
  - Tool và inputSchema lấy từ shared.fixtures.TOOLS (= contracts/tool_schemas.json).
  - Một tool call có dạng {"name": str, "arguments": dict} (shared.contracts.ToolCall).
  - Kết quả lỗi trả về ToolResult(ok=False, error=<MÃ LỖI>) để LLM /v1/answer xử lý.

Không thêm thư viện ngoài (requirements.txt chỉ có fastapi/uvicorn/httpx).
"""
import ipaddress
import json
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from shared.contracts import ToolResult
from shared.fixtures import TOOLS

ALLOWED_TOOLS = [t["name"] for t in TOOLS]
MAX_TOOL_CALLS = 3


class ToolValidationError(Exception):
    def __init__(self, code: str, message: str):
        self.code, self.message = code, message
        super().__init__(message)


def validate_tool_plan(calls, real=False):
    if len(calls) > MAX_TOOL_CALLS:
        raise ToolValidationError("TOO_MANY_TOOL_CALLS", "Tối đa 3 công cụ mỗi lượt.")
    for call in calls:
        from shared.lab_tools import LAB_TOOLS, validate_lab_call
        allowed = [t["name"] for t in LAB_TOOLS] if real else ALLOWED_TOOLS
        if call.name not in allowed:
            raise ToolValidationError(ERR_NOT_ALLOWED, "Công cụ không được phép.")
        if real:
            try:
                validate_lab_call(call.name, call.arguments)
            except ValueError as exc:
                raise ToolValidationError(ERR_INVALID_ARGS, str(exc)) from exc
        else:
            ok, code = validate_call({"name": call.name, "arguments": call.arguments})
            if not ok:
                raise ToolValidationError(code, "Tham số fixture không hợp lệ.")
    return calls

MAX_CALLS = 3  # PlanResponse.calls tối đa 3

# Mã lỗi đưa vào ToolResult.error
ERR_NOT_ALLOWED = "TOOL_NOT_ALLOWED"
ERR_INVALID_ARGS = "INVALID_ARGUMENTS"
ERR_OUT_OF_SCOPE = "OUT_OF_SCOPE"  # cùng mã với fixtures.call_tool
ERR_MISMATCH = "RESULT_MISMATCH"

_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
    r"(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$"
)
_JSON_TYPES = {"string": str, "integer": int, "object": dict, "boolean": bool}


def _tool_index(tools: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {t["name"]: t for t in tools}


def _is_safe_host(value: str) -> bool:
    """Lớp phòng thủ thứ 2 (khi sang tool thật, enum có thể được nới): chỉ IP/hostname."""
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return bool(_HOSTNAME_RE.match(value))


def _check_value(value: Any, spec: Dict[str, Any]) -> bool:
    expected = _JSON_TYPES.get(spec.get("type"))
    if expected is None or not isinstance(value, expected):
        return False
    if expected is int and isinstance(value, bool):  # bool là subclass của int
        return False
    if "enum" in spec and value not in spec["enum"]:
        return False
    return True


# ---------------------------------------------------------------- Validate
def validate_call(call: Dict[str, Any], tools: Iterable[Dict[str, Any]] = TOOLS) -> Tuple[bool, str]:
    """Trả về (True, "OK") hoặc (False, <mã lỗi>)."""
    index = _tool_index(tools)
    name = call.get("name")
    if name not in index:
        return False, ERR_NOT_ALLOWED

    args = call.get("arguments")
    schema = index[name]["inputSchema"]
    props = schema.get("properties", {})
    if not isinstance(args, dict):
        return False, ERR_INVALID_ARGS
    if not set(schema.get("required", [])) <= args.keys():
        return False, ERR_INVALID_ARGS
    if schema.get("additionalProperties") is False and not args.keys() <= props.keys():
        return False, ERR_INVALID_ARGS

    for key, value in args.items():
        spec = props[key]
        # 1) kiểu dữ liệu -> 2) ký tự/giá trị an toàn -> 3) enum (phạm vi lab)
        if not _check_value(value, {k: v for k, v in spec.items() if k != "enum"}):
            return False, ERR_INVALID_ARGS
        if key == "host" and not _is_safe_host(value.strip().lower()):
            return False, ERR_INVALID_ARGS
        if key == "port" and not 1 <= value <= 65535:
            return False, ERR_INVALID_ARGS
        if "enum" in spec and value not in spec["enum"]:
            return False, ERR_OUT_OF_SCOPE
    return True, "OK"


def validate_plan(calls: List[Dict[str, Any]], tools: Iterable[Dict[str, Any]] = TOOLS) -> List[Tuple[bool, str]]:
    """Validate từng call; call thứ >MAX_CALLS bị từ chối OUT_OF_SCOPE."""
    out = []
    for i, call in enumerate(calls):
        out.append((False, ERR_OUT_OF_SCOPE) if i >= MAX_CALLS else validate_call(call, tools))
    return out


def normalize_call(call: Dict[str, Any]) -> Dict[str, Any]:
    """Chuẩn hóa SAU khi validate: bỏ khoảng trắng + chữ thường cho host."""
    args = dict(call["arguments"])
    if isinstance(args.get("host"), str):
        args["host"] = args["host"].strip().lower()
    return {"name": call["name"], "arguments": args}


# ------------------------------------------------- Kết quả / thông điệp
def rejected_result(name: str, code: str, simulated: bool = True) -> ToolResult:
    """ToolResult cho call bị chặn - Agent gửi tiếp cho /v1/answer như mọi kết quả khác."""
    return ToolResult(name=str(name), ok=False, simulated=simulated, error=code)


def check_result(call: Dict[str, Any], result: ToolResult) -> bool:
    """Kết quả từ MCP phải đúng tool đã gọi (main.py cũng kiểm tra điều này)."""
    return result.name == call.get("name")


# ------------------------------------- Phản hồi LLM thật (kiểu OpenAI)
def parse_llm_tool_calls(llm_response: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Đổi `tool_calls` kiểu OpenAI sang [{"name", "arguments"}].

    `arguments` dạng chuỗi JSON được giải mã; JSON hỏng -> arguments=None để
    validate_call từ chối (INVALID_ARGUMENTS) thay vì làm sập luồng.
    """
    calls = []
    for raw in llm_response.get("tool_calls") or []:
        fn = raw.get("function", raw)
        args = fn.get("arguments", {})
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = None
        calls.append({"name": fn.get("name"), "arguments": args})
    return calls


def build_tool_message(call_id: Optional[str], result: ToolResult) -> Dict[str, Any]:
    """Message role=tool gửi lại LLM; cũng là log JSON làm minh chứng cho báo cáo."""
    return {
        "role": "tool",
        "tool_call_id": call_id,
        "name": result.name,
        "content": json.dumps(result.model_dump(), ensure_ascii=False),
    }
