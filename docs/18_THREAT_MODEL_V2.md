# Threat model V2

| Đe dọa | Kiểm soát hiện có | Giới hạn |
|---|---|---|
| SSRF/quét đích ngoài phạm vi | Admin nhập `authorized`; worker/API kiểm tra CIDR sau DNS resolution, pin IP cho TCP/HTTP/TLS; MCP V2 chỉ đọc DB | Admin vẫn phải xác nhận quyền sở hữu ngoài hệ thống; CIDR lab cần cấu hình đúng |
| DNS rebinding | Kiểm tra mọi IP trả về và kết nối IP đã pin | DNS probe tới resolver có cấu hình không kiểm chứng câu trả lời nguồn khác |
| Prompt injection/dữ liệu nhạy cảm tới LLM | Chỉ gửi trường đo đã lọc, alias device, không host/IP/body/log/key; Gateway có system prompt chống injection | Output AI vẫn cần con người đánh giá; chưa có kiểm thử Gemini live V2 |
| Truy cập trái phép | Bearer role-token trên toàn `/api/v2`; MCP token riêng; DB/MCP không publish; rate limit | Token chia sẻ theo vai trò, chưa có user identity/rotation/session; rate limit in-memory theo process |
| Lộ secrets | Env runtime, `.env` gitignored, không ghi token trong audit/response | Cần TLS reverse proxy hoặc VPN khi truy cập từ máy khác; chưa kiểm chứng VPS |
| Cảnh báo trùng/mất cảnh báo | Unique notification/event, trạng thái gửi, tối đa 3 lần thử; incident partial unique index | Delivery ít nhất một lần, có thể duplicate sau crash; không có backoff lâu/queue ngoài DB |
| Fault injection ngoài lab | `LAB_MODE=1`, mạng Docker `internal`, không publish lab port; không mount Docker socket cho AI | Chưa kiểm chứng Docker overlay lab do giới hạn build môi trường |
| Certificate giả/sai | TLS mặc định verify chain+hostname; không `verify=False` | Chưa có kịch bản chứng chỉ hết hạn V2 qua Docker lab |

Không expose API V2 ra Internet trực tiếp. Khi dùng VPS, chỉ bind địa chỉ VPN sau khi VPN và reverse proxy TLS đã được cấu hình/kiểm tra. Phần này chưa được kiểm chứng thực địa.
