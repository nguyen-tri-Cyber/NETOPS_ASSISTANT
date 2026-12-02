# Hoàn thiện demo & Chương 7

## Ổn định vận hành 02/12/2026

- [x] Test/cache Windows, build cache local và restart policy.
- [x] Rate limit dùng DB và kiểm thử nhiều kết nối.
- [x] Phân trang lịch sử, notifications nhiều đích/backoff/retry/UI, retention dry-run.
- [x] Backup/restore, dựng sản phẩm tại 8010 và dừng bộ demo cũ sau kiểm chứng.
- [x] Review giao diện NOC, kiểm thử tổng thể, cập nhật báo cáo và lưu phiên bản Git.

- [x] Đối chiếu origin/fork; review và merge lịch sử còn thiếu, không rewrite.
  Xác nhận: ancestry và diff từng branch.
- [x] Giữ mock/connected; bổ sung real dùng Gemini và MCP SDK `/mcp`.
  Xác nhận: tests chặn mock trong real, validate tham số, `LLM_CONNECTION_ERROR` và SSE lỗi.
- [x] Gateway dùng schema 4 công cụ lab thật (`ping_host`, `dns_lookup`, `check_port`, `read_log`), retry/timeout hữu hạn, usage và token cap.
  Xác nhận: provider giả lập lỗi (`429`/`503`/`timeout`/`401`), stream dở dang (`partial_drop`) không replay.
- [x] Runner khởi động bốn service, kiểm tra MCP thật trên loopback và luồng chung.
  Xác nhận: 12/12 kịch bản E2E, integration tự động, unit tests, TLS/cert và secret scan.
- [x] README, Architecture, API Contract, Demo/Q&A và bảng Case Study/Lab/Acceptance đồng bộ với bằng chứng thực tế.
  Xác nhận: sửa liên kết hỏng, ghi rõ thiếu tệp ảnh gốc `docs/chuong7_assets/hinh_7_1.png`, `hinh_7_2.png`.

## Cổng quản trị V2 trên `feature/real-monitoring`

- [x] Hợp nhất sản phẩm: login/session/CSRF/RBAC; không còn menu Lab hay nhập token thủ công.
- [x] Chat Agent/Gemini/MCP với context PostgreSQL và incident thật, scope alias/cổng được kiểm tra.
- [x] Công cụ chẩn đoán, Topology và Telemetry có nguồn; không vẽ liên kết hoặc chỉ số giả.
- [x] Compose sản phẩm một cổng; giữ code và kiểm thử học tập V1/Chương 7.
- [x] E2E PostgreSQL, probe thật và Gemini/MCP thật trên stack riêng; docs 25–27.

- [x] Đặc tả và kế hoạch: `docs/22_PORTAL_UX_SPEC.md`, `tasks/plan.md`.
- [x] Portal chung frontend/monitoring; tám trang sidebar; Lab riêng.
- [x] Responsive, Light/Dark, onboarding, loading/empty/error/offline, tooltip và dialog.
- [x] Dữ liệu API/DB hiện tại, polling, CRUD, history/chart, filter, sự cố/AI/bằng chứng, thông báo/CSV.
- [x] RBAC backend session; token trong bộ nhớ; bảo vệ output, CSV, proxy và request race.
- [x] Python/JS/E2E PostgreSQL; axe tám trang hai theme; desktop/mobile và keyboard.
- [x] Hướng dẫn triển khai/sử dụng, hợp đồng API và báo cáo kiểm thử cập nhật.

## Phần Chương 7 đã kiểm chứng trên nhánh `PM_Tri`

- [x] G1: `/api/v1/status` health/mode badge, hiển thị `read_log`, tokens/TTFT/latency/chi phí thật và cảnh báo bảo mật trên UI.
- [x] G2: console non-stream/stream, TTFT/tổng thời gian, usage và ước tính chi phí theo đơn giá chính thức; server giả lập `429`/`503`/`Retry-After`/`timeout`/không retry `401`/không replay (`labs/lab7_1/`).
- [x] G2/G4: luồng Gemini thật → MCP thật → UI (`12/12` E2E tại `labs/case_study/evidence/INTEGRATION_12_REPORT.md`).
- [x] G3/G4: `read_log` thật giới hạn trong `services/mcp_tools/lab_logs/`, bảo vệ đường dẫn/kích thước/redaction.
- [x] G3: Inspector 2.17.0 `stdio` & `Streamable HTTP`, JSON-RPC và MCP headers; xác nhận `mcp==2.3.0` hỗ trợ cả `initialize()` (`2025-11-25`) và `discover()` (`2026-07-28`) (`labs/lab7_2/`).
- [x] G4/G5: risk table OWASP Top 10 for LLM, đánh giá prompt injection không false-positive (`6/6` E2E + `7/7` guard proofs tại `labs/case_study/`).
- [x] G1/G5 (TLS HTTPS & Docker): kiểm chứng SSE qua HTTPS proxy (`infra/https_proxy/https_sse_proxy.py`); kiểm chứng runtime `docker compose --profile https up --build -d --wait` ở cả `mock` và `real`, non-root `appuser`, `iputils-ping`, không baked secret (`labs/case_study/evidence/docker_verification.md`).
- [x] G5: TLS 1.3 socket, bắt gói `tshark` loopback trước/sau (`loopback_tls_demo.pcapng`), phân tích gợi ý AI sửa cert (`labs/lab7_3/`).
- [x] G5: secret scan working tree + lịch sử Git (`scan_secrets.py --scan-history`); tổng hợp báo cáo `docs/12_CHAPTER7_FINAL_REPORT.md` và kịch bản vấn đáp `docs/13_DEMO_AND_QA_SCRIPT.md`.
- [ ] Tất cả: sinh viên trực tiếp demo & vấn đáp trước lớp (chờ buổi bảo vệ).
