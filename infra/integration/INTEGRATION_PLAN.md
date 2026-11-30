# Kế Hoạch Điều Phối Tích Hợp Liên Nhóm – Nhóm 5 (30/11–04/12/2026)

> Vai trò Nhóm 5 theo `docs/00_HANDOFF_CHECKLIST.md`: **Chủ trì lịch nối module, kiểm thử luồng chung, rà soát bí mật (T13) và tổng hợp danh sách lỗi**. Mỗi nhóm tự kết nối và sửa lỗi trong thư mục của mình; Nhóm 5 không sửa chéo mã nguồn của nhóm khác.

## 1. Lịch trình tích hợp (5 ngày)

| Ngày | Mốc tích hợp | Nhóm tham gia | Công cụ / Lệnh kiểm tra | Trạng thái |
|---|---|---|---|---|
| **30/11** | Kiểm thử kết nối bộ khung Starter (`connected` mock) & hoàn thiện bộ demo TLS + quét API Key | Nhóm 5 | `python infra/integration/check_integration.py --mode starter-mock` | Hoàn thành (Starter-Mock) |
| **01/12** | Chốt cổng chạy, biến môi trường, MCP URL (`/mcp`) và danh sách 3 tool (`ping_host`, `dns_lookup`, `check_port`) | PM + 5 Leader | Đối chiếu `docs/03_API_CONTRACT.md` | Theo lịch lớp |
| **02/12** | Nối thử từng cặp module: **G1 ↔ G4**, **G4 ↔ G2**, **G4 ↔ G3** | G1, G2, G3, G4, G5 | `python infra/integration/check_integration.py --mode live` | Chờ bản tích hợp các nhóm |
| **03/12** | Chạy luồng chung thật **T10**: UI → Agent → LLM thật → MCP thật → UI; quét bí mật T13; chốt lỗi | Cả 5 nhóm | `check_integration.py --mode live` + `scan_secrets.py` | Chờ chạy chung |
| **04/12** | Demo chung & thuyết trình (5–10 phút/nhóm) | Cả 5 nhóm | Demo TLS riêng + Minh chứng Wireshark + Luồng chung | Mốc báo cáo |

## 2. Checklist kết nối từng cặp (Pairwise Integration)

### Cặp 1: Frontend (Nhóm 1) ↔ AI Agent (Nhóm 4)
- [ ] `GET http://127.0.0.1:3000/health` và `GET http://127.0.0.1:8000/health` trả `status: ok`, `contract_version: "0.1"`.
- [ ] `FRONTEND_MODE=connected`, `AGENT_BASE_URL=http://127.0.0.1:8000`.
- [ ] Gửi câu hỏi từ UI nhận đủ các event SSE: `meta`, `tool_start`, `tool_result`, `delta`, `done`.
- [ ] Ngắt Agent: UI hiển thị lỗi `AGENT_UNAVAILABLE` và kết thúc bằng `done(status=error)`.

### Cặp 2: AI Agent (Nhóm 4) ↔ LLM Gateway (Nhóm 2)
- [ ] `POST /v1/plan` nhận `question`, `allowed_tools` → trả tối đa 3 tool calls hợp lệ.
- [ ] `POST /v1/answer` nhận `question`, `results` → trả SSE `delta`, `usage`, `done`.
- [ ] API Key chỉ đặt qua biến môi trường của Nhóm 2; kiểm tra bằng `python infra/security_check/scan_secrets.py`.

### Cặp 3: AI Agent (Nhóm 4) ↔ MCP Server (Nhóm 3)
- [ ] Agent kết nối MCP Streamable HTTP tại `/mcp` bằng MCP Client SDK.
- [ ] Gọi được tối thiểu 1 công cụ thật (`ping_host`, `dns_lookup`, hoặc `check_port`) đến mục tiêu lab được phép.
- [ ] Đích ngoài phạm vi lab bị từ chối rõ ràng (`isError: true`).

### Luồng chung đầy đủ (T10)
- [ ] Khởi động 4 service của 4 nhóm (3000, 8000, 8001, 8002).
- [ ] Chạy kiểm tra tự động:
  ```powershell
  python infra/integration/check_integration.py --mode live --markdown
  ```
- [ ] Xác nhận `meta.simulated == false` và `tool_result.simulated == false` cho ca đo thật (không ghi nhận mock là Pass của T10).

## 3. Mẫu ghi nhận lỗi liên nhóm (Bug Log Template)

Khi phát hiện lệch contract hoặc lỗi tích hợp, Nhóm 5 ghi nhận theo mẫu sau và chuyển cho đúng **Owner** (không tự sửa code nhóm khác):

| Mã lỗi | Ngày | Module nghi ngờ (Owner) | Bước tái hiện / Input | Expected | Actual | `request_id` | Trạng thái |
|---|---|---|---|---|---|---|---|
| BUG-01 | _dd/mm_ | _G1/G2/G3/G4_ | _POST /api/v1/chat {...}_ | _..._ | _..._ | _uuid_ | _Mở / Đã sửa_ |
