"""Kiểm tra tính hợp lệ, bảo mật whitelist và giới hạn số lượng Tool Calls."""
import os
from typing import List, Any
from shared.fixtures import TOOLS

ALLOWED_TOOLS: List[str] = [t["name"] for t in TOOLS]
MAX_TOOL_CALLS: int = int(os.getenv("MAX_TOOL_CALLS", "5"))


class ToolValidationError(Exception):
    """Lỗi vi phạm quy tắc gọi công cụ."""
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def validate_tool_plan(calls: List[Any]) -> List[Any]:
    """Kiểm tra danh sách công cụ do LLM đề xuất trước khi thực thi."""
    if len(calls) > MAX_TOOL_CALLS:
        raise ToolValidationError(
            "TOO_MANY_TOOL_CALLS",
            f"Vượt quá giới hạn tối đa {MAX_TOOL_CALLS} công cụ cho mỗi lượt hỏi.",
        )

    for call in calls:
        if call.name not in ALLOWED_TOOLS:
            raise ToolValidationError(
                "TOOL_NOT_ALLOWED",
                f"Công cụ '{call.name}' không nằm trong danh sách được phép thực thi.",
            )

    return calls