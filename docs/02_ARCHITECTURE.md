# Kiến trúc Hệ thống NetOps Assistant (Chương 7)

> Cập nhật theo trạng thái nghiệm thu trên nhánh `PM_Tri`. Hệ thống giữ kiến trúc 4 microservice Python + HTTPS Proxy tùy chọn, hỗ trợ 3 chế độ `mock`, `connected` (fixture HTTP), và `real` (Gemini HTTPS + MCP Server SDK `2.3.0` thật); không thêm DB, đăng nhập phức tạp, Kubernetes hay công cụ thay đổi cấu hình mạng.

## 1. Sơ đồ kiến trúc tổng quan

```mermaid
flowchart LR
  U["Trình duyệt / Client"] -->|"HTTPS TLS + SSE (cổng 3443)"| P["HTTPS SSE Proxy (infra/https_proxy/https_sse_proxy.py)"]
  P -->|"HTTP SSE (X-Accel-Buffering: no)"| F["Frontend Proxy & UI (services/frontend/main.py :3000)"]
  U -.->|"HTTP dev local (:3000)"| F
  F -->|"POST /api/v1/chat (SSE), GET /api/v1/status"| A["AI Agent Orchestrator (services/agent/main.py :8000)"]
  A -->|"POST /v1/plan (JSON) & POST /v1/answer (SSE)"| L["LLM Gateway (services/llm_gateway/main.py :8001)"]
  L -->|"HTTPS + Bearer GEMINI_API_KEY"| M["Google Gemini API (gemini-3.5-flash-lite)"]
  A -->|"MCP Streamable HTTP (/mcp) / stdio"| T["MCP Server (services/mcp_tools/http_app.py :8002)"]
  T -->|"ping_host, dns_lookup, check_port, read_log"| N["Loopback / Lab Network & lab_logs/ (chỉ đọc)"]
```

## 2. Sequence Diagram — Luồng xử lý một câu hỏi thật (E2E)

```mermaid
sequenceDiagram
  autonumber
  actor User as Người dùng (Browser)
  participant Proxy as HTTPS Proxy (:3443)
  participant FE as Frontend (:3000)
  participant Agent as AI Agent (:8000)
  participant LLM as LLM Gateway (:8001)
  participant Gemini as Gemini HTTPS API
  participant MCP as MCP Server (:8002 /mcp)

  User->>Proxy: POST /api/v1/chat {"question"}
  Proxy->>FE: Forward HTTP POST (SSE no-buffering)
  FE->>Agent: Forward POST /api/v1/chat
  Agent-->>User: SSE meta (simulated: false)
  Agent->>LLM: GET /health (xác minh mode=gemini)
  Agent->>LLM: POST /v1/plan (allowed_tools: 4 tools)
  LLM->>Gemini: Tool-calling HTTPS request (retry/backoff hữu hạn)
  Gemini-->>LLM: Đề xuất calls [{name, arguments}]
  LLM-->>Agent: PlanResponse JSON + log usage
  Agent->>Agent: validate_tool_plan (tối đa 3 calls, schema chặt)
  Agent-->>User: SSE tool_start
  Agent->>MCP: initialize/list_tools/call_tool (JSON-RPC 2.0)
  MCP->>MCP: Allowlist CIDR, DNS pinning, shell=False, redaction
  MCP-->>Agent: ToolResult (structuredContent) + audit stderr
  Agent-->>User: SSE tool_result (đã lọc secret)
  Agent->>LLM: POST /v1/answer (results làm dữ liệu không tin cậy)
  LLM->>Gemini: Stream SSE chat completion
  loop Từng chunk nội dung
    Gemini-->>LLM: delta + usage
    LLM-->>Agent: SSE delta
    Agent-->>User: SSE delta (escapeHtml khi hiển thị)
  end
  LLM-->>Agent: SSE usage + done
  Agent-->>User: SSE usage + done (status: ok)
```

## 3. Ranh giới trách nhiệm giữa 5 nhóm

- **Nhóm 1 (`services/frontend/`):** Chỉ gọi `POST /api/v1/chat` và `GET /api/v1/status` cùng origin (`fetch` + SSE reader UTF-8); không giữ API key, không gọi MCP trực tiếp, escape HTML chống XSS.
- **Nhóm 2 (`services/llm_gateway/`):** Giao tiếp Gemini qua HTTPS, mapping Tool Calling cho 4 công cụ, xử lý retry `429`/`503`/timeout (hỗ trợ `Retry-After`, không retry `401`, không replay sau `delta`), đo token & tính `cost_usd` khi có đơn giá.
- **Nhóm 3 (`services/mcp_tools/`):** Cung cấp `ping_host`, `dns_lookup`, `check_port`, `read_log` qua MCP SDK `2.3.0` (`stdio` và Streamable HTTP `/mcp`); ép allowlist `ALLOWED_NETWORKS`, DNS pinning, `shell=False`, chặn traversal/symlink và redaction log.
- **Nhóm 4 (`services/agent/`):** Kiểm tra health Gateway, xác thực kế hoạch tool độc lập (`validate_tool_plan`, tối đa 3 tool calls/lượt), điều phối MCP SDK client, gắn nhãn `simulated` trung thực và phân tách lỗi kết nối (`LLM_CONNECTION_ERROR`, `MCP_CONNECTION_ERROR`).
- **Nhóm 5 (`infra/`, `labs/`):** Triển khai TLS 1.3 Client/Server, CA/SAN, kiểm chứng Wireshark/`tshark`, HTTPS SSE Proxy, Docker Compose non-root (`appuser`, `iputils-ping`, không baked secrets), secret scan working tree + lịch sử Git và kiểm thử tích hợp toàn hệ thống.

## 4. Cổng, giao diện và chế độ vận hành

| Service | Cổng mặc định | Giao diện / Endpoint chính |
|---|---:|---|
| Frontend | `3000` | `GET /`, `GET /api/v1/status`, `POST /api/v1/chat` (SSE), `GET /health` |
| Agent | `8000` | `POST /api/v1/chat` (SSE), `GET /health` |
| LLM Gateway | `8001` | `POST /v1/plan` (JSON), `POST /v1/answer` (SSE), `GET /health` |
| MCP Tools | `8002` | `POST /mcp` (Streamable HTTP thật), `POST /mock/rpc` (fixture), `stdio`, `GET /health` |
| HTTPS Proxy (`--profile https`) | `3443` | TLS proxy bọc `frontend:3000`, tắt SSE buffering |

- `FRONTEND_MODE` / `AGENT_MODE`: nhận `mock` (mặc định, dùng `shared/mock_stream.py`), `connected` (nối 4 service fixture HTTP) hoặc `real` (yêu cầu `LLM_MODE=gemini` và `services.mcp_tools.http_app:app`). Giá trị khác bị từ chối khi khởi động.
- Trong Docker Compose (`compose.yaml`), `tools` cấu hình `MCP_ALLOWED_HOSTS=tools:*,127.0.0.1:*,localhost:*` để giữ bảo vệ DNS rebinding đồng thời cho phép container `agent` gọi `http://tools:8002/mcp`.
- Mục tiêu mẫu `lms.demo.local` / `192.0.2.10` chỉ dùng trong fixture `mock`/`connected`; khi chạy `real`, dùng đích loopback/lab nằm trong `ALLOWED_NETWORKS` (mặc định `127.0.0.1/32,::1/128`).

