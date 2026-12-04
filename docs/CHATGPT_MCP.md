# Kết nối ChatGPT web với MCP local

ChatGPT dùng server quản trị `chatgpt-mcp`, đọc tên/IP thật và toàn bộ dữ liệu vận hành.
Ngoài năm công cụ cũ, có `get_data_catalog`, `query_data`, `read_admin_metadata`,
`get_system_status`, `list_log_sources`, `read_log`. Xem [phạm vi và nghiệm thu](CHATGPT_ADMIN_READ.md).
Các công cụ đọc kết quả đã lưu; không thực hiện phép đo mới hoặc sửa thiết bị.
Server `monitor-mcp` của agent nội bộ giữ phạm vi bằng chứng cũ.
Ngoài 11 công cụ đọc, có `get_action_catalog`, `propose_action`, `get_action_status`.
`propose_action` chỉ ghi hàng đợi đề xuất; thao tác quản trị chỉ được thực hiện sau
khi người dùng đăng nhập admin và nhập lại mật khẩu trên portal.
Xem [AI quản trị có phê duyệt](AGENT_APPROVALS.md).

## Chuẩn bị tài khoản

1. Tạo tunnel tại https://platform.openai.com/settings/organization/tunnels.
   Liên kết đúng tổ chức Platform và workspace ChatGPT, giữ nguyên Tunnel ID.
2. Tạo runtime API key tại https://platform.openai.com/settings/organization/api-keys.
   Chọn Restricted, Tunnels Read + Use; không dùng admin key cho daemon.
   Principal của key cũng phải có quyền Tunnels Read + Use; tạo tunnel cần Manage.
3. Kiểm tra tài khoản ChatGPT được phép thêm custom MCP tại
   https://chatgpt.com/plugins. Quyền ChatGPT và Platform được quản lý riêng.

## Chạy trên Windows

Mở Docker Desktop. Lần đầu trên máy mới, chuẩn bị `.env` cho các dịch vụ chính,
sau đó thiết lập kết nối ChatGPT (không khởi động container):

```powershell
cd D:\Nam4\NETOPS_ASSISTANT
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\chatgpt-tunnel.ps1 -Action Setup
# Sau khi thiết lập, dùng một lệnh cho toàn bộ NetOps và ChatGPT:
docker compose up -d --build --wait
# Dừng và xóa tất cả container; giữ database:
docker compose down
```

Script hỏi Tunnel ID và API key bằng ô nhập ẩn. Không gửi key vào chat.
ID được lưu tại `data/chatgpt-tunnel/tunnel-id.txt` và biến `NETOPS_TUNNEL_ID` trong
`.env`, để lệnh Compose thông thường chạy được cả trong terminal mới. Key lưu dạng văn bản bí mật
tại `data/chatgpt-tunnel/runtime.key`, được mount chỉ đọc dưới dạng Docker secret.
Thư mục `data/` đã bị loại khỏi Git và Docker build context. Người có quyền đọc
file trên máy hoặc quản trị Docker vẫn có thể truy cập key. Không chia sẻ thư mục này.
Token quản trị riêng tự sinh trong `data/chatgpt-tunnel/mcp-authorization.key`,
mount dưới dạng Docker secret vào chatgpt-mcp và tunnel-client; không dùng token của agent.

Image chính thức được ghim ở `ghcr.io/openai/tunnel-client:v0.0.22`.
File `compose.yaml` chứa toàn bộ 10 dịch vụ, gồm `chatgpt-mcp` và `chatgpt-tunnel`, không mở
cổng MCP hay database ra Internet. Giao diện quản trị tunnel chỉ mở trên
loopback tại http://localhost:8012/ui. Dữ liệu trả về cho công cụ được gửi tới ChatGPT.
OAuth discovery được tắt cho backend dùng static token; tunnel-client bổ sung
Bearer token khi gọi backend. Kết nối ChatGPT dùng No authentication ở tầng MCP
trong phạm vi tunnel riêng đã được kiểm soát bởi tổ chức/workspace.

Kiểm tra giao diện trên, xác nhận readiness và active polling. Container ở trạng
thái Up chưa chứng minh xác thực với OpenAI thành công.
Script tự build image ứng dụng khi khởi động MCP quản trị. Phiên PostgreSQL của
MCP quản trị đặt `default_transaction_read_only=on`; UI và worker giữ quyền hiện có.

```powershell
powershell -NoProfile -File .\scripts\chatgpt-tunnel.ps1 -Action Status
powershell -NoProfile -File .\scripts\chatgpt-tunnel.ps1 -Action Stop
# Stop ở trên chỉ dừng hai dịch vụ ChatGPT. Dừng toàn bộ sản phẩm:
docker compose down
# Nhập lại cả Tunnel ID và key nếu cần đổi thông tin:
powershell -NoProfile -File .\scripts\chatgpt-tunnel.ps1 -ResetCredentials
```

## Thêm trên ChatGPT

Tại https://chatgpt.com/plugins, chọn thêm custom MCP server, tên NetOps Local,
Connection: Tunnel, chọn tunnel đã tạo. Chọn No authentication cho cấu hình
static credential được bổ sung ở tunnel-client; không dán token nội bộ vào form.
Nếu giao diện/policy không cho tùy chọn này, kiểm tra quyền thay vì tắt bảo vệ MCP.
Cài kết nối, mở hội thoại mới, gõ `@` và chọn NetOps Local.

Thử: “Dùng list_devices của NetOps Local để liệt kê các mục tiêu.” Sau đó:
“Lấy 5 mẫu độ trễ và kết quả HTTP mới nhất của device-11.”
Chỉ coi kết nối hoàn tất khi ChatGPT gọi được công cụ và trả dữ liệu thật.
Sau khi nâng cấp, mở chi tiết NetOps và chọn Refresh/làm mới công cụ, kiểm tra
nhận đủ 14 công cụ rồi bắt đầu hội thoại mới.
Thử: “Dùng get_data_catalog rồi liệt kê tên thật, host, cấu hình và trạng thái
của mọi mục tiêu, kể cả tạm dừng; sau đó lấy audit và thông báo lỗi gần nhất.”

## Kiến trúc và xử lý lỗi

ChatGPT → OpenAI Tunnel → tunnel-client → chatgpt-mcp → PostgreSQL (chỉ đọc).
Tunnel tạo kết nối HTTPS đi ra OpenAI; không cần VPS hay mở cổng router.
Không thay provider Zoho/Gemini của portal. Không dùng Docker socket trong container.
Chọn overlay riêng để người không dùng ChatGPT vẫn chạy stack cũ bình thường.

- 401/403 từ OpenAI: kiểm tra runtime key, tổ chức và Tunnels Read + Use.
- Tunnel không xuất hiện: kiểm tra liên kết với đúng workspace ChatGPT.
- MCP không kết nối: bảo đảm stack gốc đang chạy và hai dịch vụ dùng chung
  file secret `data/chatgpt-tunnel/mcp-authorization.key`.
- Dừng tunnel: ChatGPT không đọc được dữ liệu; portal và worker vẫn hoạt động.

## Thử phê duyệt AI

1. Trong ChatGPT: “Dùng get_action_catalog rồi lập đề xuất đổi chu kỳ kiểm tra của
   mục tiêu tôi chọn thành 120 giây. Chưa thực hiện.” AI phải đọc cấu hình hiện tại
   rồi gọi propose_action; không gửi mật khẩu vào chat.
2. Mở http://localhost:8010/#settings, đăng nhập admin. Trong Phê duyệt AI,
   bấm Tải lại, mở đề xuất, kiểm tra cấu hình trước/sau, mục tiêu và hạn.
3. Chọn Xem & phê duyệt, nhập mật khẩu admin, bấm Duyệt & thực hiện. Hoặc chọn
   Từ chối. Nếu tạo tài khoản, mật khẩu tài khoản mới cũng chỉ nhập tại đây.
4. Trở lại ChatGPT, yêu cầu get_action_status theo ID. Chỉ succeeded là thành công;
   pending/executing/failed không được diễn giải là đã xong. Không tự chạy lại
   executing khi tiến trình gián đoạn; đối chiếu audit trước khi lập đề xuất mới.

Nguồn: https://developers.openai.com/api/docs/guides/secure-mcp-tunnels
và https://github.com/openai/tunnel-client/blob/master/docs/deployment/docker.md.
