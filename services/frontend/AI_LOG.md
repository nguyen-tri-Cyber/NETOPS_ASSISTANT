# NHẬT KÝ SỬ DỤNG AI – NHÓM 1 (FRONTEND)

## 1. Thông tin chung
- **Dự án:** NetOps Assistant – Nhóm 1 (Frontend)
- **Học phần:** Chương 7 – Lập trình mạng cho ứng dụng AI và an toàn bảo mật
- **Thời gian thực hiện:** 30/11/2026
- **Công cụ AI hỗ trợ:** Antigravity AI Assistant

## 2. Nhật ký chi tiết

| Thời gian | Mục tiêu / Yêu cầu | Prompt tóm tắt | Đóng góp của AI | Đánh giá & Điều chỉnh của Nhóm |
|---|---|---|---|---|
| 30/11/2026 - 21:18 | Tiếp nhận đề bài và phân tích Checklist PM giao | Đọc checklist.txt, ảnh sơ đồ branch và phân tích nhiệm vụ Nhóm 1 | Tóm tắt các nhiệm vụ cốt lõi: REST API, SSE streaming, hiển thị công cụ mạng, kiểm thử độc lập bằng Mock API. | Xác nhận đúng phạm vi của Leader 1 / Nhóm 1, chuẩn bị branch `group-1/frontend`. |
| 30/11/2026 - 21:20 | Khởi tạo nhánh Git theo quy chuẩn | Tạo nhánh `group-1/frontend` và kiểm tra cấu trúc mã nguồn ban đầu | Phát hiện lỗi tương thích môi trường Python 3.9 với cú pháp `type | NoneType` trong contracts, đề xuất cài đặt `eval_type_backport` và `from __future__ import annotations`. | Nhóm phê duyệt giải pháp giúp toàn bộ test suite chạy thông suốt trên Python 3.9. |
| 30/11/2026 - 21:23 | Nâng cấp giao diện Web UI (`services/frontend/index.html`) | Thiết kế giao diện NetOps hiện đại, hỗ trợ thẻ trực quan cho Ping/DNS/Port, gợi ý câu hỏi nhanh, bộ đếm ký tự, phím tắt Ctrl+Enter | Tái cấu trúc CSS/HTML, bổ sung Network Tools Visualizer, thẻ trạng thái, bộ đệm phân tích SSE không phụ thuộc thư viện ngoài. | Giữ nguyên 100% tính tương thích ngược với các ID và hàm kiểm thử tự động của dự án. |
| 30/11/2026 - 21:25 | Xây dựng bộ test mở rộng (Unit tests & Node stream tests) | Viết ca kiểm thử tự động cho Frontend Python và JavaScript | Sinh test case chia cắt chunk tại từng byte UTF-8 tiếng Việt, test xử lý lỗi ngắt luồng bất thường, test API Contract. | Đã chạy thực tế: 10/10 test Python và 8/8 test Node.js vượt qua (Pass). |
| 30/11/2026 - 21:26 | Soạn thảo tài liệu bàn giao và kịch bản demo | Lập tài liệu README, KNOWLEDGE, EVIDENCE và DEMO_GUIDE | Soạn thảo chi tiết các tài liệu giải thích kiến thức kỹ thuật và quy trình chạy. | Hoàn thiện đầy đủ theo đúng mục V trong Checklist của PM. |

## 3. Tự đánh giá
- Sử dụng AI đúng quy định: Hỗ trợ sinh mã nguồn, rà soát lỗi cú pháp, viết tài liệu và tối ưu hóa UI.
- Thành viên nhóm đã đọc hiểu toàn bộ mã nguồn sinh ra, nắm vững luồng xử lý SSE và sẵn sàng trình bày trước hội đồng/giảng viên.
