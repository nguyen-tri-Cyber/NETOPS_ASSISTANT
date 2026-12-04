# Tái cấu trúc quản lý mục tiêu

Đặc tả: [TARGET_MANAGEMENT](../docs/TARGET_MANAGEMENT.md).

Thứ tự: mô hình/migration → CRUD và lọc → hai workspace và dashboard →
sự cố/cảnh báo/MCP/AI → regression, build, migration và xác minh vận hành.
Giữ thay đổi đang có về hội thoại dịch vụ. Không dùng target_scope để phân nhóm.
Mọi thay đổi schema là bổ sung, backup trước cập nhật PostgreSQL.

## AI quản trị có phê duyệt

Đặc tả: [AGENT_APPROVALS](../docs/AGENT_APPROVALS.md).
Thứ tự: hợp đồng/model/migration → controller có xác thực và kiểm thử → MCP đề xuất
→ panel duyệt portal → backup, deploy và kiểm chứng. Dùng endpoint nghiệp vụ sẵn có;
MCP không có endpoint duyệt hoặc mật khẩu admin. Phạm vi chỉ NETOPS_ASSISTANT.
