"""Bộ kiểm thử tự động cho dịch vụ AI Agent (Nhóm 4)."""
import json
from types import SimpleNamespace
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from services.agent import main as agent_main
from shared.contracts import PlanResponse, ToolCall, ToolResult

client = TestClient(agent_main.app)


def parse_sse_response(raw_text: str):
    """Hàm phụ trợ bóc tách chuỗi SSE trả về thành danh sách (event, data)."""
    events = []
    current_event = None
    for line in raw_text.splitlines():
        if line.startswith("event:"):
            current_event = line[6:].strip()
        elif line.startswith("data:") and current_event:
            events.append((current_event, json.loads(line[5:].strip())))
            current_event = None
    return events


def test_health_endpoint():
    """Kiểm tra endpoint /health trả về đúng định dạng."""
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "agent"


def test_chat_validation_empty_question():
    """Kiểm tra lỗi 422 khi gửi câu hỏi rỗng (vi phạm minLength=1 trong contract)."""
    res = client.post("/api/v1/chat", json={"question": ""})
    assert res.status_code == 422


def test_chat_local_mock_mode(monkeypatch):
    """Kiểm tra luồng SSE đầy đủ khi chạy ở chế độ local mock."""
    monkeypatch.setattr(agent_main, "MODE", "local")
    res = client.post("/api/v1/chat", json={"question": "Ping kiểm tra 8.8.8.8"})
    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]

    events = parse_sse_response(res.text)
    event_names = [e[0] for e in events]
    assert "meta" in event_names
    assert event_names[-1] == "done"
    assert events[-1][1]["status"] == "ok"


def test_chat_connected_mode_blocks_disallowed_tool(monkeypatch):
    """Kiểm tra Agent chặn đứng nếu kế hoạch gọi công cụ ngoài danh sách ALLOWED."""
    monkeypatch.setattr(agent_main, "MODE", "connected")

    # Giả lập object plan chứa tên tool lạ (vượt qua Pydantic Literal để test lớp bảo vệ tool_handler)
    fake_plan = SimpleNamespace(
        calls=[SimpleNamespace(name="rm_rf_system", arguments={"target": "/"})]
    )

    with patch("services.agent.main.request_plan", new=AsyncMock(return_value=fake_plan)):
        res = client.post("/api/v1/chat", json={"question": "Xóa hệ thống"})
        assert res.status_code == 200
        events = parse_sse_response(res.text)

        error_events = [data for ev, data in events if ev == "error"]
        assert len(error_events) == 1
        assert error_events[0]["code"] == "TOOL_NOT_ALLOWED"
        assert events[-1] == ("done", {"status": "error"})


def test_chat_connected_mode_full_flow(monkeypatch):
    """Kiểm tra luồng tích hợp hoàn chỉnh: Plan -> Tool Call -> Stream Answer -> Done."""
    monkeypatch.setattr(agent_main, "MODE", "connected")

    valid_tool_name = agent_main.ALLOWED_TOOLS[0]
    fake_plan = PlanResponse(
        calls=[ToolCall(name=valid_tool_name, arguments={"host": "lms.demo.local"})]
    )
    # Khởi tạo ToolResult đúng chuẩn schema của shared/contracts.py
    fake_tool_result = ToolResult.model_construct(
        name=valid_tool_name,
        ok=True,
        simulated=True,
    )

    async def fake_stream_answer(*args, **kwargs):
        yield {"event": "delta", "data": {"text": "Kết quả kiểm tra: "}}
        yield {"event": "delta", "data": {"text": "Máy chủ 8.8.8.8 hoạt động bình thường."}}

    with (
        patch("services.agent.main.request_plan", new=AsyncMock(return_value=fake_plan)),
        patch("services.agent.main.execute_mcp_tool", new=AsyncMock(return_value=fake_tool_result)),
        patch("services.agent.main.stream_answer", side_effect=fake_stream_answer),
    ):
        res = client.post("/api/v1/chat", json={"question": "Ping 8.8.8.8"})
        assert res.status_code == 200
        events = parse_sse_response(res.text)
        event_names = [e[0] for e in events]

        assert event_names == ["meta", "tool_start", "tool_result", "delta", "delta", "done"]
        assert events[-1][1] == {"status": "ok"}
