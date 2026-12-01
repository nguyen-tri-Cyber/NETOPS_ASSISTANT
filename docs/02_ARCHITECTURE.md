# Kiến trúc bộ khung và demo đích

> Cập nhật 01/12/2026: có đường `real`, xem `10_DEMO_GUIDE.md` và `09_INTEGRATION_REPORT.md`. Các đoạn “hiện tại/bộ khung” bên dưới là baseline v0.1. Runtime thật giữ bốn service, dùng `services.mcp_tools.http_app:app`, MCP SDK 2.3.0 và Gemini HTTPS; không thêm DB/auth. Fixture phục vụ mock/connected. MCP mặc định chỉ cho loopback; mọi địa chỉ DNS được kiểm tra rồi kết nối bằng IP đã duyệt để tránh DNS rebinding.

## Luồng sản phẩm chung

```mermaid
flowchart LR
  U[Trình duyệt - G1] --> F[Frontend proxy - G1]
  F --> A[Chat API / Agent - G4]
  A -->|HTTP JSON và SSE| L[LLM Gateway - G2]
  L --> M[Một mô hình AI]
  A -->|MCP Streamable HTTP| T[MCP Server - G3]
  T --> N[Thiết bị lab được phép]
```

G5 thực hành TLS bằng Client/Server mẫu riêng và chủ trì kiểm thử tích hợp. HTTPS/reverse proxy/Docker cho sản phẩm là phần mở rộng.

## Hiện tại và phần các nhóm cần thay

| Thành phần | Bộ khung hiện có | Nhiệm vụ nhóm |
|---|---|---|
| UI | HTML/CSS/JS + proxy cùng origin | Hoàn thiện hiển thị, lỗi, kết nối thật |
| Gateway | Fixture lập plan, stream văn bản cố định | Adapter một LLM thật, Tool Calling, minh họa retry/timeout |
| Tools | JSON-RPC /mock/rpc, dữ liệu cố định | MCP SDK, Streamable HTTP /mcp, ba công cụ thật |
| Agent | Mock độc lập hoặc HTTP nối fixture | MCP Client SDK, validate kế hoạch, kết quả và nhãn nguồn thật |
| TLS | Chưa có Client/Server TLS mẫu | G5 bổ sung trong infra/, có README và minh chứng |

## Ranh giới trách nhiệm

- G1 chỉ gọi Chat API; không giữ LLM key, không gọi MCP trực tiếp.
- G2 giao tiếp mô hình AI; không thực thi công cụ.
- G3 validate và thực thi công cụ trong allowlist. G3/G4 thống nhất SDK/phiên bản và ToolResult.
- G4 điều phối; kiểm tra tên/tham số trước khi gọi tool; tối đa 3 lần/câu hỏi, timeout hữu hạn.
- G5 điều phối tích hợp; từng nhóm kết nối, kiểm thử và sửa module mình.
- shared/, contracts/, docs/, scripts/ và kiểm thử chung do PM điều phối thay đổi.

## Cổng và chế độ

| Service | Cổng dev | Interface |
|---|---:|---|
| Frontend | 3000 | / và POST /api/v1/chat |
| Agent | 8000 | POST /api/v1/chat, GET /health |
| Gateway | 8001 | /v1/plan, /v1/answer, GET /health |
| Tools | 8002 | /mock/rpc hiện tại; /mcp khi G3 triển khai; GET /health |

Frontend và Agent mặc định MODE=mock, dùng shared/mock_stream.py để chạy độc lập. MODE=connected nối 4 service HTTP, **vẫn là mock**. Các giá trị khác bị từ chối lúc import/khởi động; không có real adapter sẵn.

Khi làm thật, G2/G3/G4 triển khai adapter/config tương ứng, thống nhất nhãn simulated và cập nhật hướng dẫn; không chỉ đổi tên mode rồi báo đã tích hợp thật. Không import source service của nhóm khác. UI dùng proxy cùng origin nên không cần mở CORS tùy ý.

Fixture giữ read_log để tương thích ví dụ cũ, ngoài ba công cụ bắt buộc. Không quảng bá công cụ chưa triển khai cho LLM thật. Target lms.demo.local / 192.0.2.10 chỉ là dữ liệu mẫu; G3/G4/G2 chốt target/schema được phép trước khi dùng thật.

## Hạ tầng tùy chọn

Compose có sẵn chạy 4 service mock, chỉ expose UI ở 127.0.0.1:3000. Không có TLS/auth. Nếu làm HTTPS, proxy không được buffer SSE. Không public bản demo chưa có kiểm soát truy cập ra Internet.

