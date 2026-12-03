# Dùng Zoho QuickML cho trợ lý AI

Gateway hỗ trợ `LLM_MODE=zoho` bên cạnh `gemini`.
Tích hợp theo Connection Details và Sample Request/Response của endpoint GLM trong ảnh:
POST body chỉ có `prompt`; nội dung trả lời ở `data[].data`, số token ở `usage`.

## 1. Phân biệt hai loại thông tin xác thực

- **Endpoint key**: giá trị `x-quickml-endpoint-key` trong Connection Details.
- **OAuth access token**: thay cho `<access-token>` trong header
  `Authorization: Zoho-oauthtoken <access-token>`.

Tạo endpoint mới chỉ cung cấp endpoint key; vẫn cần OAuth token có scope
`QuickML.deployment.READ`. Không dùng endpoint key làm access token.
[Tài liệu xác thực QuickML](https://docs.catalyst.zoho.com/en/quickml/help/pipeline-endpoints/).

## 2. Lấy OAuth token khi mới tạo endpoint

1. Mở [Zoho API Console](https://api-console.zoho.com/), đăng nhập cùng tài khoản
   và đúng data center của Catalyst project.
2. Tạo **Self Client** và lưu Client ID/Client Secret tại nơi riêng tư.
3. Trong **Generate Code**, nhập scope `QuickML.deployment.READ`, chọn thời hạn
   và tạo grant code. Grant code khác access token và chỉ dùng để đổi token.
4. Dùng Postman hoặc API client gửi POST tới `https://accounts.zoho.com/oauth/v2/token`
   với các trường `grant_type=authorization_code`, `code`, `client_id`, `client_secret`.
   Dùng accounts domain tương ứng nếu tài khoản thuộc data center khác.
5. Lấy `access_token` trong JSON trả về để điền `.env`. Giữ `refresh_token` nếu Zoho trả về
   để có thể xin token mới sau này; không đưa Client Secret hoặc token vào Git hay frontend.

Tham khảo: [đăng ký Self Client](https://docs.catalyst.zoho.com/en/tutorials/ecommerce-bot/nodejs/register-client/),
[đổi grant code thành token](https://docs.catalyst.zoho.com/en/tutorials/invoice-notifier/python/refresh-token/).
API client nên lưu các giá trị nhạy cảm trong biến riêng, không xuất chúng vào log chia sẻ.

## 3. Cấu hình riêng trong `.env`

```dotenv
LLM_MODE=zoho
ZOHO_ENDPOINT_URL=https://console.catalyst.zoho.com/quickml/v1/project/167167000000021001/genai/endpoints/glm-flash-47/generate
ZOHO_ORG_ID=949567243
ZOHO_ENVIRONMENT=Development
ZOHO_ENDPOINT_KEY=<endpoint-key-trong-Connection-Details>
ZOHO_ACCESS_TOKEN=<access-token-vua-lay>
```

Các ID/URL trên lấy từ ảnh bạn cung cấp. Mỗi môi trường dùng đúng endpoint key,
organization và access token có quyền truy cập project đó.
Process environment có ưu tiên cao hơn `.env`; một biến rỗng được truyền qua Docker
sẽ không tự lấy lại giá trị từ file bên trong container.

Nếu chưa có token, giữ chế độ Gemini hiện tại; chỉ chuyển `LLM_MODE=zoho` khi đủ thông tin.
Để tự gia hạn access token, điền thêm `ZOHO_CLIENT_ID`, `ZOHO_CLIENT_SECRET` và
`ZOHO_REFRESH_TOKEN` vào `.env`. `ZOHO_ACCOUNTS_URL` mặc định là `https://accounts.zoho.com`;
đổi sang accounts domain đúng data center khi cần.
Gateway lưu token đã gia hạn trong bộ nhớ, tái sử dụng tới gần hạn và đồng bộ các yêu cầu
gia hạn trong cùng tiến trình. Khi access token ban đầu bị từ chối bằng HTTP 401,
gateway gia hạn và thử lại tối đa một lần trong giới hạn tổng 3 lần gọi QuickML.
Nếu thiếu bộ thông tin refresh, ứng dụng tiếp tục dùng access token được cấp sẵn và báo lỗi khi hết hạn.
Token mới không được ghi ngược vào `.env`; sau khi khởi động lại, gateway có thể tự gia hạn lại.
Nếu refresh token hoặc quyền truy cập bị thu hồi thì cần cấp lại thông tin xác thực.
[OAuth Self Client của Zoho](https://www.zoho.com/developer/oauth/self-client/authorization-code-flow.html).

## 4. Chạy ứng dụng

Chỉ có một bản sản phẩm. Đặt `LLM_MODE=zoho` trong `.env`, điền OAuth và endpoint,
rồi chạy `docker compose up -d --build --wait`. Mở http://localhost:8010.
Không có runner Python demo hay env-file sản phẩm thứ hai.
Secrets chỉ được truyền cho gateway, không frontend/agent/MCP.

## 5. Hợp đồng API và giới hạn

- Giữ nguyên `/v1/plan` và `/v1/answer`, không cần sửa frontend.
- QuickML nhận prompt gồm system/user messages và dữ liệu công cụ. Không đưa thông tin
  xác thực vào prompt. Thông tin câu hỏi/kết quả công cụ vẫn được gửi tới nhà cung cấp AI như trước.
- `/v1/plan` yêu cầu mô hình trả JSON `{"calls":[{"name":"dns_lookup","arguments":{"host":"localhost"}}]}`.
  Gateway vẫn xác thực tên công cụ được phép, schema và tối đa 3 calls;
  lớp thực thi tiếp tục kiểm tra allowlist mạng.
- `/v1/answer` chờ QuickML hoàn thành, sau đó phát một SSE delta chứa câu trả lời,
  rồi `usage` và `done`. Đây là phản hồi có bộ đệm, không phải token streaming từ Zoho.
- `LLM_MAX_TOKENS` dành cho Gemini. Tham số sinh của Zoho được cấu hình tại endpoint;
  không gửi trường ngoài sample request `{"prompt":"..."}`.
- Token usage dùng số liệu provider trả về; thiếu thì là `null`. Chỉ tính giá khi cấu hình
  `LLM_INPUT_COST_PER_1M_USD`/`LLM_OUTPUT_COST_PER_1M_USD` đúng với provider đang dùng.
- Tối đa 3 lần thử cho lỗi mạng/429/5xx trước khi nhận phản hồi; không phát lại nội dung đã trả.
  Lỗi 401/403 không retry, không lộ response body từ provider và không đổi sang dữ liệu mock.
- Thiếu cấu hình trả HTTP 503. Lỗi kế hoạch trả 502; lỗi sinh câu trả lời sau khi bắt đầu
  SSE trả `error` + `done(status=error)`.

Nguồn: [QuickML LLM Serving endpoints](https://docs.catalyst.zoho.com/en/quickml/help/endpoints/llm-serving-endpoint/).
Endpoint này là dịch vụ AI; sử dụng nó không yêu cầu triển khai toàn bộ ứng dụng lên Zoho AppSail.

## Kiểm thử

```powershell
.venv\Scripts\python.exe -m pytest tests/test_zoho_provider.py tests/test_gateway_provider.py tests/test_env_config.py -q
```

Test dùng HTTP mock transport để kiểm tra request headers/body, chuyển đổi response,
token usage, lỗi, retry, xác thực tool calls và cache/gia hạn OAuth.

Đã kiểm tra endpoint thật ngày 03/12/2026: đổi authorization code lấy token thành công,
QuickML trả HTTP 200; `/v1/answer` hoàn tất SSE với số token thực tế và `/v1/plan`
trả kế hoạch `dns_lookup(host=localhost)` hợp lệ. Đã xác minh dùng refresh token để lấy
access token mới và gọi QuickML thành công. Kiểm tra này không thực thi công cụ mạng.
Client Secret, access token và refresh token chỉ được lưu trong `.env` bị Git bỏ qua.
