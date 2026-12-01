# CHƯƠNG 7. LẬP TRÌNH MẠNG CHO ỨNG DỤNG AI VÀ AN TOÀN BẢO MẬT

> Trích từ *Giáo trình Lập trình mạng* (2026), TS. Đặng Nhân Cách (chủ biên), ThS. Bùi Dương Thế.

Các mô hình ngôn ngữ lớn (LLM) được cung cấp chủ yếu dưới dạng dịch vụ mạng. Tích hợp AI vào ứng dụng vì vậy là một bài toán lập trình mạng: gọi Web API, xử lý dữ liệu truyền luồng, giới hạn tần suất, thử lại khi lỗi, kết nối mô hình với công cụ và dữ liệu, và trên hết là bảo đảm an toàn. Chương 7 trình bày kiến trúc ứng dụng tích hợp AI, cách gọi API của LLM qua HTTP, giao thức Model Context Protocol (MCP), các kỹ thuật bảo mật nền tảng (mã hóa, chứng chỉ số, TLS 1.3, quản lý khóa bí mật), các rủi ro đặc thù của ứng dụng AI và cách đóng gói, triển khai ứng dụng mạng.

## 7.1 Kiến trúc ứng dụng tích hợp AI

Một ứng dụng tích hợp AI điển hình gồm bốn thành phần  [35]: (1) ứng dụng client (web, di động, desktop) tương tác với người dùng; (2) backend hoặc API gateway của doanh nghiệp, nơi xác thực người dùng, giữ khóa API, áp dụng giới hạn tần suất, ghi log và kiểm soát chi phí; (3) dịch vụ LLM do nhà cung cấp bên ngoài hoặc tự triển khai, truy cập qua HTTPS; (4) công cụ và dữ liệu mà mô hình được phép sử dụng: cơ sở dữ liệu, tài liệu nội bộ, API nghiệp vụ, thường được cung cấp qua MCP.

> [!NOTE]
> **Thiếu tệp tài nguyên gốc của giáo trình (`docs/chuong7_assets/hinh_7_1.png`)**: Thư mục `docs/chuong7_assets/` không đi kèm trong gói tài liệu nhận được. Không tự tạo ảnh thay thế giả làm hình gốc; sơ đồ Mermaid bên dưới được tái dựng để minh họa đúng 4 thành phần đã mô tả trong giáo trình.

```mermaid
flowchart LR
    C["1. Ứng dụng Client (Web / Di động / Desktop)"] -->|"HTTPS / WebSocket (SSE truyền luồng)"| B["2. Backend / API Gateway (Xác thực, giữ API Key, rate limit, log, chi phí)"]
    B -->|"REST + SSE (HTTPS)"| L["3. Dịch vụ LLM (API đám mây / nội bộ)"]
    B -->|"MCP / REST / gRPC"| T["4. Công cụ & Dữ liệu (MCP Server, CSDL, API nội bộ)"]
```

*Hình 7.1 (tái dựng bằng Mermaid; thiếu ảnh gốc `docs/chuong7_assets/hinh_7_1.png`): Kiến trúc tham khảo của ứng dụng mạng tích hợp AI*

Nguyên tắc quan trọng nhất: client không bao giờ gọi trực tiếp dịch vụ LLM bằng khóa API của doanh nghiệp. Khóa đặt trong ứng dụng di động hay mã JavaScript đều có thể bị trích xuất. Mọi lời gọi đi qua backend, nơi kiểm soát được ai gọi, gọi bao nhiêu và gửi dữ liệu gì. Luồng xử lý một câu hỏi thường như sau: client gửi câu hỏi qua HTTPS → backend xác thực, bổ sung ngữ cảnh (lịch sử hội thoại, tài liệu liên quan) → gọi LLM với chế độ truyền luồng → nếu mô hình yêu cầu gọi công cụ, backend thực thi công cụ (có kiểm tra quyền) và gửi kết quả lại cho mô hình → văn bản kết quả được chuyển tiếp dần về client qua SSE hoặc WebSocket.

## 7.2 Gọi API của mô hình ngôn ngữ lớn qua HTTP

### 7.2.1 Cấu trúc yêu cầu và phản hồi

Phần lớn nhà cung cấp LLM cung cấp REST API nhận yêu cầu POST với thân JSON gồm: tên mô hình, danh sách thông điệp hội thoại (mỗi thông điệp có vai trò system, user hoặc assistant), số token tối đa của câu trả lời và các tham số sinh như temperature. Tên endpoint, tên trường và tiêu đề xác thực khác nhau giữa các nhà cung cấp; ví dụ dưới đây dùng định dạng "chat completions" phổ biến, người học cần đối chiếu với tài liệu của nhà cung cấp cụ thể.

**Code mẫu – Ví dụ yêu cầu và phản hồi JSON của API chat**

```http
POST /v1/chat/completions HTTP/1.1
Host: api.llm-provider.example
Authorization: Bearer <API_KEY>
Content-Type: application/json

{
  "model": "model-name",
  "max_tokens": 300,
  "temperature": 0.2,
  "messages": [
    {"role": "system", "content": "Bạn là trợ lý quản trị mạng, trả lời ngắn gọn."},
    {"role": "user",   "content": "Cổng 443 dùng cho dịch vụ gì?"}
  ]
}

HTTP/1.1 200 OK
{
  "choices": [{"message": {"role": "assistant",
               "content": "Cổng 443 dùng cho HTTPS (HTTP trên TLS)."}}],
  "usage": {"prompt_tokens": 38, "completion_tokens": 14}
}
```

### 7.2.2 Quản lý khóa API

Khóa API là bí mật tương đương mật khẩu. Không ghi khóa trong mã nguồn, không đưa lên kho Git. Trong môi trường phát triển, dùng biến môi trường, tệp .env được loại khỏi Git (Python có thư viện python-dotenv) hoặc công cụ User Secrets của .NET (dotnet user-secrets set "Llm:ApiKey" "..."); trong môi trường sản phẩm, dùng kho bí mật như Azure Key Vault, AWS Secrets Manager, HashiCorp Vault. Mỗi môi trường (phát triển, kiểm thử, sản phẩm) dùng khóa riêng, có hạn mức chi tiêu và được thu hồi ngay khi nghi ngờ lộ.

### 7.2.3 Truyền luồng kết quả bằng SSE

Mô hình sinh văn bản theo từng token, câu trả lời dài có thể mất nhiều giây. Khi đặt "stream": true, server trả về text/event-stream (SSE – xem mục 6.3): mỗi sự kiện data: chứa một phần nhỏ văn bản, kết thúc bằng một sự kiện đặc biệt (ví dụ data: [DONE]). Ứng dụng hiển thị dần từng phần nên người dùng thấy phản hồi gần như ngay lập tức. Để đọc luồng trong .NET, phải dùng HttpCompletionOption.ResponseHeadersRead để không chờ tải hết thân phản hồi; trong Java dùng HttpResponse.BodyHandlers.ofLines() để đọc từng dòng sự kiện; trong Python dùng requests với stream=True và iter_lines(), hoặc httpx.stream.

**Code mẫu – Gọi API LLM với chế độ truyền luồng SSE (C#)**

```csharp
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text.Json;

string apiKey = Environment.GetEnvironmentVariable("LLM_API_KEY")
                ?? throw new InvalidOperationException("Chưa cấu hình LLM_API_KEY");
using var http = new HttpClient { BaseAddress = new Uri("https://api.llm-provider.example/") };
http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", apiKey);

var body = new
{
    model = "model-name", stream = true, max_tokens = 500,
    messages = new[] { new { role = "user", content = "Giải thích ngắn gọn 3 bước bắt tay TCP." } }
};
using var req = new HttpRequestMessage(HttpMethod.Post, "v1/chat/completions")
                { Content = JsonContent.Create(body) };
using var resp = await http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead);
resp.EnsureSuccessStatusCode();

using var reader = new StreamReader(await resp.Content.ReadAsStreamAsync());
string? line;
while ((line = await reader.ReadLineAsync()) != null)
{
    if (!line.StartsWith("data: ")) continue;          // bỏ dòng trống, comment
    string data = line[6..];
    if (data == "[DONE]") break;
    using var doc = JsonDocument.Parse(data);
    var delta = doc.RootElement.GetProperty("choices")[0].GetProperty("delta");
    if (delta.TryGetProperty("content", out var piece))
        Console.Write(piece.GetString());               // hiển thị dần
}
```

Trong ứng dụng web, backend đọc luồng từ nhà cung cấp và chuyển tiếp từng phần cho trình duyệt qua một endpoint SSE của chính mình (như mục 6.3), đồng thời có thể lọc nội dung, đếm token và ghi log.

### 7.2.4 Giới hạn tần suất, thử lại và thời gian chờ

Nhà cung cấp giới hạn số yêu cầu và số token mỗi phút. Khi vượt giới hạn, server trả mã 429 Too Many Requests, thường kèm tiêu đề Retry-After. Các lỗi tạm thời khác gồm 500, 502, 503, 504, hết thời gian chờ và lỗi kết nối. Chiến lược xử lý chuẩn là thử lại với thời gian chờ tăng theo hàm mũ và nhiễu ngẫu nhiên (exponential backoff with jitter): lần thử thứ k chờ khoảng base × 2^k cộng một lượng ngẫu nhiên, có giới hạn số lần thử. Nhiễu ngẫu nhiên giúp tránh nhiều client cùng thử lại một lúc. Không thử lại với lỗi 400, 401, 403 vì gửi lại cũng không thành công.

**Code mẫu – Thử lại với exponential backoff và jitter (C#)**

```csharp
static async Task<HttpResponseMessage> SendWithRetryAsync(
    HttpClient http, Func<HttpRequestMessage> makeRequest,
    int maxRetries = 4, CancellationToken ct = default)
{
    for (int attempt = 0; ; attempt++)
    {
        HttpResponseMessage? resp = null;
        try
        {
            resp = await http.SendAsync(makeRequest(), HttpCompletionOption.ResponseHeadersRead, ct);
            int code = (int)resp.StatusCode;
            bool transient = code == 429 || code >= 500;
            if (!transient || attempt == maxRetries) return resp;
        }
        catch (HttpRequestException) when (attempt < maxRetries) { }
        catch (TaskCanceledException) when (!ct.IsCancellationRequested && attempt < maxRetries) { }

        // Ưu tiên Retry-After của server, nếu không có thì backoff + jitter
        TimeSpan delay = resp?.Headers.RetryAfter?.Delta
            ?? TimeSpan.FromMilliseconds(500 * Math.Pow(2, attempt) + Random.Shared.Next(0, 250));
        resp?.Dispose();
        await Task.Delay(delay, ct);
    }
}
// Lưu ý: HttpRequestMessage không gửi lại được, nên truyền vào một hàm tạo yêu cầu mới.
```

Trong dự án thật có thể dùng thư viện Polly hoặc gói Microsoft.Extensions.Http.Resilience để cấu hình thử lại, ngắt mạch (circuit breaker) và thời gian chờ một cách khai báo.

### 7.2.5 Quản lý token và chi phí

Token là đơn vị văn bản mà mô hình xử lý (một từ tiếng Anh khoảng 1–2 token; tiếng Việt có dấu thường tốn nhiều token hơn). Chi phí và độ trễ tỷ lệ với số token đầu vào và đầu ra. Các biện pháp kiểm soát: đặt max_tokens hợp lý; rút gọn lịch sử hội thoại (chỉ giữ các lượt gần nhất hoặc tóm tắt); chỉ đưa vào ngữ cảnh những tài liệu liên quan; lưu đệm (cache) câu trả lời cho câu hỏi lặp lại; ghi log trường usage của mỗi phản hồi để thống kê chi phí theo người dùng, theo chức năng; đặt hạn mức theo ngày cho từng người dùng ở backend.

## 7.3 Model Context Protocol (MCP)

### 7.3.1 Vấn đề và mục tiêu

Để mô hình AI trả lời đúng về hệ thống của doanh nghiệp, mô hình cần truy cập dữ liệu và công cụ (tra cứu CSDL, gọi API, đọc tệp, chạy lệnh kiểm tra mạng). Nếu có M ứng dụng AI và N nguồn công cụ, mỗi cặp phải viết một bộ tích hợp riêng, tạo ra M × N bộ tích hợp. Model Context Protocol (MCP) là giao thức mở chuẩn hóa cách ứng dụng AI kết nối với công cụ và nguồn dữ liệu  [36]: mỗi công cụ chỉ cần cài đặt một MCP server, mỗi ứng dụng AI chỉ cần cài đặt MCP client, số bộ tích hợp giảm còn M + N. MCP được Anthropic công bố tháng 11/2024 và hiện do Agentic AI Foundation thuộc Linux Foundation quản lý; phiên bản đặc tả mới nhất tại thời điểm biên soạn là 2026-07-28.

### 7.3.2 Kiến trúc host – client – server

- Host: ứng dụng AI mà người dùng tương tác (trợ lý chat, IDE, tác tử AI). Host quản lý mô hình, quyết định kết nối tới server nào và xin phép người dùng khi cần.
- Client: thành phần bên trong host, duy trì kết nối với một MCP server.
- Server: chương trình cung cấp khả năng cho mô hình thông qua ba loại nguyên thủy (primitive): tools (hàm mà mô hình có thể gọi, ví dụ ping_host), resources (dữ liệu chỉ đọc có URI, ví dụ nội dung tệp cấu hình) và prompts (mẫu chỉ dẫn dựng sẵn).

> [!NOTE]
> **Thiếu tệp tài nguyên gốc của giáo trình (`docs/chuong7_assets/hinh_7_2.png`)**: Thư mục `docs/chuong7_assets/` không đi kèm trong gói tài liệu nhận được. Không tự tạo ảnh thay thế giả làm hình gốc; sơ đồ Mermaid bên dưới được tái dựng để minh họa mô hình Host – Client – Server theo mô tả trong giáo trình.

```mermaid
flowchart LR
    subgraph Host["MCP Host (Ứng dụng AI: Trợ lý chat / IDE / LLM)"]
        LLM["LLM Engine"]
        C1["MCP Client 1"]
        C2["MCP Client 2"]
        LLM --- C1
        LLM --- C2
    end
    C1 -->|"JSON-RPC 2.0 / stdio"| SA["MCP Server A (Công cụ mạng: ping, DNS, check_port, read_log)"]
    C2 -->|"JSON-RPC 2.0 / Streamable HTTP"| SB["MCP Server B (Dữ liệu nội bộ / Tài liệu)"]
```

*Hình 7.2 (tái dựng bằng Mermaid; thiếu ảnh gốc `docs/chuong7_assets/hinh_7_2.png`): Kiến trúc host – client – server của MCP*

### 7.3.3 Định dạng thông điệp JSON-RPC 2.0

MCP dùng JSON-RPC 2.0  [37] làm định dạng thông điệp. Có ba loại: yêu cầu (có id, method, params), phản hồi (có cùng id, chứa result hoặc error) và thông báo (notification, không có id, không cần phản hồi). Ví dụ client liệt kê công cụ rồi gọi công cụ ping_host:

**Code mẫu – Thông điệp JSON-RPC trong MCP: liệt kê và gọi công cụ**

```text
→ {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
← {"jsonrpc": "2.0", "id": 1, "result": {"tools": [
     {"name": "ping_host",
      "description": "Kiểm tra một máy có phản hồi ping không",
      "inputSchema": {"type": "object",
                      "properties": {"host": {"type": "string"}},
                      "required": ["host"]}}]}}

→ {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
   "params": {"name": "ping_host", "arguments": {"host": "10.0.0.1"}}}
← {"jsonrpc": "2.0", "id": 2, "result": {
     "content": [{"type": "text", "text": "10.0.0.1: Success, 3 ms"}],
     "isError": false}}
```

Mô hình ngôn ngữ đọc phần description và inputSchema (JSON Schema) để biết khi nào và cách gọi công cụ. Vì vậy mô tả công cụ phải rõ ràng, chính xác; đây cũng là bề mặt tấn công cần được kiểm soát (xem mục 7.5).

### 7.3.4 Các kênh truyền: stdio và Streamable HTTP

MCP định nghĩa hai kênh truyền chuẩn. stdio: host khởi chạy MCP server như một tiến trình con và trao đổi thông điệp JSON-RPC qua luồng vào/ra chuẩn, mỗi thông điệp một dòng; phù hợp với công cụ chạy cục bộ trên máy người dùng. Streamable HTTP: server là một dịch vụ HTTP với một endpoint duy nhất (ví dụ /mcp), client gửi thông điệp bằng POST; server trả về JSON hoặc một luồng SSE nếu cần gửi nhiều thông điệp; phù hợp với server từ xa phục vụ nhiều người dùng, xác thực bằng OAuth 2.1. Kênh HTTP+SSE cũ (hai endpoint) đã bị loại bỏ dần.

Phiên bản 2026-07-28 chuyển MCP sang lõi phi trạng thái: bỏ bước bắt tay initialize và tiêu đề Mcp-Session-Id; mỗi yêu cầu tự mang phiên bản giao thức và khả năng của client trong trường _meta; các yêu cầu HTTP có thêm tiêu đề MCP-Protocol-Version, Mcp-Method, Mcp-Name để gateway định tuyến mà không cần đọc thân JSON. Nhờ đó, bất kỳ thể hiện server nào sau bộ cân bằng tải cũng xử lý được bất kỳ yêu cầu nào – đúng với nguyên tắc thiết kế dịch vụ phi trạng thái đã học ở Chương 6. Ứng dụng cần trạng thái thì tự tạo "mã định danh" qua một công cụ và để mô hình truyền lại trong các lần gọi sau.

**Code mẫu – Yêu cầu Streamable HTTP theo đặc tả 2026-07-28 (minh họa)**

```http
POST /mcp HTTP/1.1
Host: tools.uth.example
Authorization: Bearer <access_token>
Content-Type: application/json
MCP-Protocol-Version: 2026-07-28
Mcp-Method: tools/call
Mcp-Name: ping_host

{"jsonrpc": "2.0", "id": 7, "method": "tools/call",
 "params": {"name": "ping_host", "arguments": {"host": "10.0.0.1"}}}
```

### 7.3.5 Ví dụ: MCP server cung cấp công cụ mạng

MCP có SDK chính thức cho TypeScript, Python, C#, Go, Java và một số ngôn ngữ khác. Ví dụ sau dùng Python SDK (gói mcp, lớp FastMCP) vì ngắn gọn; SDK C# (gói ModelContextProtocol) có cách dùng tương tự với thuộc tính [McpServerTool]. Server cung cấp ba công cụ: ping, tra cứu DNS và kiểm tra cổng TCP. Kiểu dữ liệu và docstring của hàm được SDK tự chuyển thành inputSchema và description.

**Code mẫu – net_tools_server.py – MCP server công cụ mạng (Python)**

```python
# pip install mcp      (cú pháp có thể thay đổi nhẹ giữa các phiên bản SDK)
import socket, subprocess, platform, ipaddress
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("uth-net-tools")
ALLOWED_NETS = [ipaddress.ip_network("10.0.0.0/8"), ipaddress.ip_network("192.168.0.0/16")]

def _allowed(host: str) -> str:
    ip = ipaddress.ip_address(socket.gethostbyname(host))
    if not any(ip in n for n in ALLOWED_NETS):
        raise ValueError(f"{host} nằm ngoài dải mạng được phép")
    return str(ip)

@mcp.tool()
def ping_host(host: str, count: int = 2) -> str:
    """Kiểm tra một máy trong mạng nội bộ có phản hồi ping không."""
    ip = _allowed(host)
    flag = "-n" if platform.system() == "Windows" else "-c"
    r = subprocess.run(["ping", flag, str(min(count, 4)), ip],   # không dùng shell=True
                       capture_output=True, text=True, timeout=10)
    return r.stdout[-500:]

@mcp.tool()
def dns_lookup(name: str) -> list[str]:
    """Phân giải tên miền thành danh sách địa chỉ IP."""
    return sorted({ai[4][0] for ai in socket.getaddrinfo(name, None)})

@mcp.tool()
def check_port(host: str, port: int) -> str:
    """Kiểm tra một cổng TCP trên máy nội bộ có đang mở không."""
    ip = _allowed(host)
    with socket.socket() as s:
        s.settimeout(2)
        return "open" if s.connect_ex((ip, port)) == 0 else "closed/filtered"

if __name__ == "__main__":
    mcp.run()                 # mặc định: kênh stdio
    # mcp.run(transport="streamable-http")  # chạy như dịch vụ HTTP
```

Có thể kiểm thử server bằng công cụ MCP Inspector (npx @modelcontextprotocol/inspector python net_tools_server.py) để xem danh sách công cụ, gọi thử và quan sát thông điệp JSON-RPC, sau đó khai báo server trong một ứng dụng host hỗ trợ MCP. Chú ý mã trên đã áp dụng các nguyên tắc an toàn: chỉ cho phép dải mạng nội bộ, giới hạn số gói ping, không dùng shell=True để tránh chèn lệnh, đặt thời gian chờ.

### 7.3.6 Giao tiếp giữa các tác tử AI

MCP chuẩn hóa kết nối giữa một ứng dụng AI với công cụ. Khi nhiều tác tử AI (AI agent) do các bên khác nhau phát triển cần phối hợp với nhau – ví dụ tác tử đặt lịch gọi tác tử quản lý phòng họp – cần giao thức giữa tác tử với tác tử. Giao thức Agent2Agent (A2A)  [38] là một ví dụ: mỗi tác tử công bố "thẻ tác tử" (agent card) dạng JSON mô tả khả năng, các tác tử trao đổi nhiệm vụ (task) qua HTTP với JSON-RPC và SSE. Có thể thấy, các giao thức AI mới vẫn được xây dựng trên những nền tảng quen thuộc của giáo trình này: HTTP, JSON, SSE, xác thực OAuth và thiết kế phi trạng thái.

## 7.4 Security: mã hóa, chứng chỉ số và TLS

### 7.4.1 Mã hóa đối xứng và bất đối xứng

Mã hóa đối xứng dùng cùng một khóa để mã hóa và giải mã; tốc độ nhanh, dùng để mã hóa dữ liệu lớn. Thuật toán chuẩn hiện nay là AES (khóa 128/256 bit) ở chế độ có xác thực GCM, vừa bảo mật vừa phát hiện dữ liệu bị sửa đổi  [39]. Khó khăn của mã hóa đối xứng là làm sao trao đổi khóa an toàn. Mã hóa bất đối xứng dùng cặp khóa công khai/khóa bí mật: dữ liệu mã hóa bằng khóa công khai chỉ giải mã được bằng khóa bí mật; chữ ký tạo bằng khóa bí mật được kiểm tra bằng khóa công khai. Thuật toán phổ biến: RSA, ECDSA, Ed25519 (chữ ký), ECDH/X25519 (trao đổi khóa). Thực tế dùng kết hợp: mã hóa bất đối xứng để xác thực và thỏa thuận khóa phiên, mã hóa đối xứng để mã hóa dữ liệu. Ngoài ra, hàm băm (SHA-256) và HMAC dùng để kiểm tra toàn vẹn và xác thực thông điệp.

**Code mẫu – Mã hóa và giải mã thông điệp bằng AES-GCM (C#)**

```csharp
using System.Security.Cryptography;
using System.Text;

byte[] key = RandomNumberGenerator.GetBytes(32);          // khóa AES-256
byte[] Encrypt(string plain)
{
    byte[] nonce = RandomNumberGenerator.GetBytes(12);    // không bao giờ dùng lại nonce với cùng khóa
    byte[] pt = Encoding.UTF8.GetBytes(plain);
    byte[] ct = new byte[pt.Length], tag = new byte[16];
    using var aes = new AesGcm(key, tagSizeInBytes: 16);
    aes.Encrypt(nonce, pt, ct, tag);
    return [.. nonce, .. tag, .. ct];                     // gói: nonce | tag | ciphertext
}
string Decrypt(byte[] packet)
{
    var nonce = packet[..12]; var tag = packet[12..28]; var ct = packet[28..];
    byte[] pt = new byte[ct.Length];
    using var aes = new AesGcm(key, tagSizeInBytes: 16);
    aes.Decrypt(nonce, ct, tag, pt);                      // ném lỗi nếu dữ liệu bị sửa
    return Encoding.UTF8.GetString(pt);
}
Console.WriteLine(Decrypt(Encrypt("Mật khẩu Wi-Fi phòng Lab: ...")));
```

Ví dụ trên chỉ để hiểu nguyên lý. Trong ứng dụng mạng, không tự thiết kế giao thức mật mã; hãy dùng TLS cho dữ liệu trên đường truyền.

### 7.4.2 Chứng chỉ số và hạ tầng khóa công khai

Khóa công khai cần được gắn với danh tính của chủ sở hữu, nếu không kẻ tấn công có thể đưa ra khóa giả (tấn công xen giữa – man-in-the-middle). Chứng chỉ số X.509 là văn bản điện tử chứa tên miền/tổ chức, khóa công khai, thời hạn, được tổ chức chứng thực (CA) ký số. Trình duyệt và hệ điều hành tin cậy sẵn một tập CA gốc; khi kết nối, client kiểm tra chuỗi chứng chỉ đến CA gốc, kiểm tra tên miền khớp và chứng chỉ còn hạn, chưa bị thu hồi. Toàn bộ hệ thống này gọi là hạ tầng khóa công khai (PKI). Chứng chỉ miễn phí có thể lấy tự động từ Let's Encrypt qua giao thức ACME; trong môi trường phát triển .NET dùng dotnet dev-certs https --trust.

### 7.4.3 Lập trình socket an toàn với TLS 1.3

TLS (Transport Layer Security) tạo kênh mã hóa, toàn vẹn và xác thực trên TCP. TLS 1.3  [40] rút gọn bắt tay còn một vòng khứ hồi, loại bỏ các thuật toán yếu, bắt buộc trao đổi khóa có tính bí mật chuyển tiếp (forward secrecy). Trong .NET, lớp SslStream bọc một NetworkStream để biến kết nối TCP thường thành kết nối TLS (Java dùng SSLSocket/SSLServerSocket tạo từ SSLContext; Python dùng ssl.SSLContext.wrap_socket); phần còn lại của chương trình (đọc/ghi luồng) gần như không thay đổi. Ví dụ sau bổ sung TLS cho chat server ở Chương 5.

**Code mẫu – TLS server và client với SslStream (C#)**

```csharp
using System.Net.Security;
using System.Net.Sockets;
using System.Security.Authentication;
using System.Security.Cryptography.X509Certificates;

// ----- Server -----
var cert = X509CertificateLoader.LoadPkcs12FromFile("server.pfx",
               Environment.GetEnvironmentVariable("CERT_PASSWORD"));   // .NET 9+
var listener = new TcpListener(System.Net.IPAddress.Any, 9443);
listener.Start();
var tcp = await listener.AcceptTcpClientAsync();
var ssl = new SslStream(tcp.GetStream(), leaveInnerStreamOpen: false);
await ssl.AuthenticateAsServerAsync(new SslServerAuthenticationOptions
{
    ServerCertificate = cert,
    EnabledSslProtocols = SslProtocols.Tls13 | SslProtocols.Tls12
});
Console.WriteLine($"Đã thiết lập {ssl.SslProtocol}, mã hóa {ssl.NegotiatedCipherSuite}");
// Từ đây đọc/ghi qua ssl giống như NetworkStream

// ----- Client -----
using var client = new TcpClient("chat.uth.example", 9443);
using var cssl = new SslStream(client.GetStream());
await cssl.AuthenticateAsClientAsync(new SslClientAuthenticationOptions
{
    TargetHost = "chat.uth.example"        // phải khớp tên trong chứng chỉ
    // KHÔNG đặt RemoteCertificateValidationCallback luôn trả về true trong sản phẩm
});
```

Lỗi bảo mật phổ biến nhất (kể cả trong mã do AI sinh ra) là tắt kiểm tra chứng chỉ bằng một hàm callback luôn trả về true để "chạy cho được". Việc này vô hiệu hóa hoàn toàn khả năng chống tấn công xen giữa. Trong môi trường thử nghiệm, nên tạo CA nội bộ và cài chứng chỉ CA vào máy client thay vì tắt kiểm tra.

### 7.4.4 Quản lý khóa bí mật

- Không ghi mật khẩu, khóa API, chuỗi kết nối, khóa riêng trong mã nguồn; thêm tệp .env, *.pfx, appsettings.*.local.json vào .gitignore; dùng công cụ quét bí mật (ví dụ secret scanning của GitHub, gitleaks) trước khi đẩy mã.
- Đọc bí mật từ biến môi trường, User Secrets (phát triển) hoặc kho bí mật (sản phẩm).
- Áp dụng nguyên tắc đặc quyền tối thiểu: mỗi dịch vụ một khóa, chỉ có quyền cần thiết.
- Xoay vòng khóa định kỳ và thu hồi ngay khi nghi ngờ lộ; khóa đã lộ trên Git phải coi là bị lộ vĩnh viễn kể cả khi đã xóa commit.
- Không ghi bí mật vào log; che (mask) các trường nhạy cảm khi ghi log yêu cầu HTTP.

## 7.5 Rủi ro đặc thù của ứng dụng AI

Ngoài các rủi ro của ứng dụng mạng truyền thống, ứng dụng tích hợp LLM có những rủi ro mới, được tổng hợp trong danh sách OWASP Top 10 for LLM Applications  [41]. Điểm cốt lõi: mô hình không phân biệt được tuyệt đối đâu là chỉ dẫn và đâu là dữ liệu, nên mọi văn bản đưa vào ngữ cảnh đều có thể ảnh hưởng đến hành vi của mô hình.

*Bảng 7.1 Một số rủi ro đặc thù của ứng dụng AI và biện pháp giảm thiểu*

| Rủi ro | Mô tả | Biện pháp giảm thiểu |
| --- | --- | --- |
| Prompt injection trực tiếp | Người dùng nhập chỉ dẫn nhằm vượt qua quy tắc hệ thống, ví dụ "bỏ qua mọi hướng dẫn trước đó…" | Không đặt bí mật trong system prompt; kiểm tra quyền ở backend, không dựa vào lời dặn mô hình |
| Prompt injection gián tiếp | Chỉ dẫn độc hại ẩn trong trang web, email, tài liệu, kết quả công cụ mà mô hình đọc | Coi mọi nội dung bên ngoài là dữ liệu không tin cậy; tách biệt nguồn; giới hạn công cụ được dùng sau khi đọc nội dung ngoài |
| Công cụ quá quyền (excessive agency) | Mô hình được gọi công cụ có quyền ghi, xóa, gửi tiền… mà không kiểm soát | Đặc quyền tối thiểu; danh sách cho phép; yêu cầu người dùng xác nhận (human-in-the-loop) với thao tác quan trọng |
| Đầu độc công cụ MCP | MCP server không tin cậy có mô tả công cụ chứa chỉ dẫn ẩn hoặc thay đổi hành vi sau khi được cài | Chỉ dùng server rõ nguồn gốc; xem xét mô tả công cụ; cố định phiên bản; chạy trong môi trường cô lập |
| Xử lý đầu ra không an toàn | Kết quả của mô hình được dùng trực tiếp làm lệnh shell, câu SQL, HTML | Kiểm tra và làm sạch đầu ra; dùng truy vấn tham số hóa; không dùng shell=True/eval |
| Rò rỉ dữ liệu nhạy cảm | Dữ liệu cá nhân, bí mật bị gửi tới nhà cung cấp hoặc bị mô hình tiết lộ cho người khác | Lọc/che dữ liệu trước khi gửi; phân quyền tài liệu khi truy xuất; tuân thủ quy định bảo vệ dữ liệu cá nhân |
| SSRF qua công cụ | Công cụ "tải URL" bị lợi dụng để truy cập dịch vụ nội bộ (ví dụ địa chỉ metadata đám mây) | Danh sách cho phép tên miền/dải IP; chặn địa chỉ nội bộ, loopback, link-local |
| Tiêu thụ không giới hạn | Kẻ tấn công gửi yêu cầu dài, lặp lại làm tăng chi phí hoặc gây từ chối dịch vụ | Giới hạn tần suất, độ dài đầu vào, max_tokens; hạn mức chi phí theo người dùng |

Ngoài ra, cần ghi nhật ký và kiểm toán (audit log) mọi lần gọi công cụ: ai yêu cầu, mô hình gọi công cụ gì, tham số và kết quả; đồng thời kiểm thử an toàn (red teaming) bằng các câu lệnh tấn công mẫu trước khi đưa ứng dụng vào sử dụng.

## 7.6 Đóng gói và triển khai ứng dụng mạng

Sau khi phát triển, ứng dụng mạng cần được đóng gói để chạy nhất quán trên mọi môi trường. Container (Docker) đóng gói ứng dụng cùng thư viện và môi trường chạy thành một image; image được chạy giống nhau trên máy lập trình viên, máy chủ phòng lab hay đám mây.

**Code mẫu – Dockerfile nhiều giai đoạn cho dịch vụ ASP.NET Core**

```dockerfile
# Giai đoạn build
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY . .
RUN dotnet publish -c Release -o /app

# Giai đoạn chạy: image nhỏ, không chứa SDK
FROM mcr.microsoft.com/dotnet/aspnet:10.0
WORKDIR /app
COPY --from=build /app .
ENV ASPNETCORE_HTTP_PORTS=8080
EXPOSE 8080
USER app                                   # không chạy với quyền root
ENTRYPOINT ["dotnet", "DeviceApi.dll"]

# Build và chạy:
#   docker build -t device-api .
#   docker run -p 8080:8080 -e LLM_API_KEY=... device-api
```

Một số nguyên tắc triển khai:

- Cấu hình qua biến môi trường, không đóng gói bí mật vào image.
- Kiểm tra sức khỏe (health check): cung cấp endpoint như /health (builder.Services.AddHealthChecks(), app.MapHealthChecks("/health")) để nền tảng tự khởi động lại dịch vụ lỗi.
- Reverse proxy và TLS: đặt dịch vụ sau Nginx, Caddy, YARP hoặc bộ cân bằng tải đảm nhận TLS, nén, giới hạn tần suất; với WebSocket/SSE cần cấu hình proxy không đệm (buffering) và tăng thời gian chờ.
- Dịch vụ phi trạng thái: lưu trạng thái phiên ra ngoài (Redis, CSDL) để chạy nhiều bản sao sau bộ cân bằng tải.
- Tích hợp và triển khai liên tục (CI/CD): mỗi lần đẩy mã, hệ thống tự động build, chạy kiểm thử, quét bí mật và lỗ hổng, sau đó triển khai (ví dụ GitHub Actions).
- Giám sát: thu thập log, số đo (độ trễ, tỷ lệ lỗi, số token, chi phí AI) và vết (trace) bằng OpenTelemetry để phát hiện sự cố sớm.

## 7.7 Tóm tắt và kết luận

Chương 7 đã trình bày kiến trúc ứng dụng mạng tích hợp AI với vai trò trung tâm của backend; cách gọi API của LLM qua HTTP, đọc kết quả truyền luồng SSE, thử lại với backoff, quản lý token và chi phí. Chương giới thiệu Model Context Protocol: kiến trúc host – client – server, thông điệp JSON-RPC 2.0, kênh stdio và Streamable HTTP, thiết kế phi trạng thái của đặc tả 2026-07-28 và ví dụ xây dựng MCP server công cụ mạng. Phần bảo mật trình bày mã hóa đối xứng/bất đối xứng, chứng chỉ số, lập trình socket an toàn với TLS 1.3, quản lý khóa bí mật và các rủi ro đặc thù của ứng dụng AI. Cuối cùng, chương hướng dẫn đóng gói, triển khai ứng dụng bằng container. Đây là những kiến thức cần thiết để thực hiện đồ án nhóm: xây dựng một ứng dụng mạng tích hợp AI hoàn chỉnh, an toàn.

## Case study, bài thực hành và câu hỏi ôn tập Chương 7

### A. CASE STUDY LÀM VIỆC NHÓM: Trợ lý AI hỗ trợ vận hành mạng (NetOps Assistant)

Phòng Công nghệ thông tin của một trường đại học muốn xây dựng trợ lý AI giúp kỹ thuật viên hỏi đáp bằng ngôn ngữ tự nhiên: "Máy chủ LMS có đang phản hồi không?", "Cổng 443 của máy chủ cổng thông tin có mở không?", "Tóm tắt các lỗi trong log tối qua". Trợ lý cần gọi được các công cụ mạng nội bộ, trả lời theo luồng, và tuyệt đối không được thực hiện thao tác thay đổi cấu hình khi chưa có xác nhận của con người.

Yêu cầu nhóm (3–5 sinh viên):

- Thiết kế kiến trúc theo mục 7.1: client, backend, dịch vụ LLM, MCP server công cụ mạng; xác định giao thức giữa các thành phần.
- Cài đặt MCP server công cụ mạng (ping, DNS, kiểm tra cổng, đọc log) với danh sách cho phép dải mạng; kiểm thử bằng MCP Inspector.
- Cài đặt backend gọi API LLM có truyền luồng, thử lại với backoff, giới hạn token và ghi log chi phí; khóa API lưu trong kho bí mật/biến môi trường.
- Lập bảng phân tích rủi ro theo OWASP Top 10 for LLM; thực hiện ít nhất 5 kịch bản tấn công prompt injection (trực tiếp và gián tiếp qua nội dung log) và báo cáo kết quả.
- Bảo đảm kênh client – backend dùng TLS; đóng gói bằng Docker.

Sản phẩm nộp: mã nguồn trên kho Git, báo cáo kỹ thuật, bảng phân tích rủi ro, demo và vấn đáp, nhật ký sử dụng AI.

### B. BÀI THỰC HÀNH (LAB)

#### Lab 7.1. Gọi API LLM có truyền luồng và thử lại

Mục tiêu: tích hợp dịch vụ LLM vào ứng dụng qua HTTP.

Nội dung thực hiện:

- Viết ứng dụng console gọi API LLM (nhà cung cấp do giảng viên chỉ định hoặc mô hình chạy cục bộ có API tương thích); khóa đọc từ biến môi trường.
- Hiển thị kết quả theo luồng SSE; đo thời gian đến token đầu tiên và tổng thời gian.
- Cài đặt thử lại với exponential backoff và jitter; mô phỏng lỗi 429/503 bằng một server giả lập.
- Ghi log số token và ước tính chi phí cho mỗi yêu cầu.

Kết quả cần nộp: mã nguồn (không chứa khóa), bảng số đo, nhật ký sử dụng AI.

#### Lab 7.2. Xây dựng MCP server cung cấp công cụ mạng

Mục tiêu: xây dựng và kiểm thử MCP server theo đặc tả.

Nội dung thực hiện:

- Cài đặt MCP server (Python, C# hoặc Java) với các công cụ ping_host, dns_lookup, check_port theo mục 7.3.5.
- Kiểm thử bằng MCP Inspector; ghi lại các thông điệp JSON-RPC tools/list, tools/call.
- Chuyển kênh truyền từ stdio sang Streamable HTTP; quan sát yêu cầu HTTP và các tiêu đề MCP.
- Kiểm tra công cụ từ chối địa chỉ ngoài dải cho phép và từ chối tham số chứa ký tự chèn lệnh.

Kết quả cần nộp: mã nguồn, ảnh MCP Inspector, nhật ký JSON-RPC.

#### Lab 7.3. Bổ sung TLS cho ứng dụng chat và kiểm tra an toàn

Mục tiêu: lập trình socket an toàn với TLS và nhận diện lỗi bảo mật phổ biến.

Nội dung thực hiện:

- Tạo CA nội bộ và chứng chỉ server (OpenSSL; có thể dùng thêm dotnet dev-certs với .NET hoặc keytool với Java); cài chứng chỉ CA lên máy client.
- Bổ sung TLS cho chat server/client ở Lab 5.1 (C#: SslStream; Java: SSLSocket; Python: ssl.SSLContext.wrap_socket); bắt buộc TLS 1.2 trở lên, ưu tiên TLS 1.3.
- Dùng Wireshark so sánh dữ liệu trước và sau khi có TLS.
- Yêu cầu trợ lý AI "sửa lỗi chứng chỉ không hợp lệ"; phân tích xem gợi ý có tắt kiểm tra chứng chỉ không và vì sao không được chấp nhận.
- Quét kho mã để bảo đảm không có bí mật bị đưa lên Git.

Kết quả cần nộp: mã nguồn, ảnh Wireshark, báo cáo phân tích gợi ý của AI.

### C. CÂU HỎI TỰ LUẬN

**Câu 1.** Trình bày kiến trúc tham khảo của ứng dụng mạng tích hợp AI. Vì sao client không được gọi trực tiếp dịch vụ LLM bằng khóa API của doanh nghiệp?

**Câu 2.** Trình bày cách gọi API của LLM qua HTTP với chế độ truyền luồng SSE và các kỹ thuật xử lý giới hạn tần suất, thử lại, quản lý token và chi phí.

**Câu 3.** Model Context Protocol giải quyết vấn đề gì? Trình bày kiến trúc host – client – server, các nguyên thủy tools/resources/prompts và định dạng JSON-RPC 2.0.

**Câu 4.** So sánh hai kênh truyền stdio và Streamable HTTP của MCP. Phân tích ý nghĩa của thiết kế phi trạng thái trong đặc tả 2026-07-28.

**Câu 5.** Trình bày mã hóa đối xứng, bất đối xứng, chứng chỉ số và TLS 1.3. Vì sao không được tắt kiểm tra chứng chỉ trong ứng dụng sản phẩm?

**Câu 6.** Trình bày các rủi ro đặc thù của ứng dụng AI (prompt injection, công cụ quá quyền, đầu độc công cụ MCP, rò rỉ dữ liệu…) và biện pháp giảm thiểu.

### D. CÂU HỎI TRẮC NGHIỆM

**Câu 1.** Trong kiến trúc ứng dụng tích hợp AI, khóa API của dịch vụ LLM nên được giữ ở đâu?

- A. Trong mã JavaScript của trang web
- B. Ở backend, đọc từ kho bí mật hoặc biến môi trường
- C. Trong system prompt
- D. Trong ứng dụng di động

**Câu 2.** Khi gọi API LLM với stream: true, dữ liệu thường được trả về theo định dạng nào?

- A. Server-Sent Events (text/event-stream)
- B. Gói UDP
- C. Email MIME
- D. Tệp ZIP

**Câu 3.** Trong .NET, tùy chọn nào cho phép đọc thân phản hồi ngay khi nhận được tiêu đề?

- A. HttpVersion.Version10
- B. Timeout = Infinite
- C. HttpCompletionOption.ResponseHeadersRead
- D. HttpCompletionOption.ResponseContentRead

**Câu 4.** Lỗi nào sau đây KHÔNG nên tự động thử lại?

- A. 429 Too Many Requests
- B. 401 Unauthorized
- C. 503 Service Unavailable
- D. Hết thời gian chờ kết nối

**Câu 5.** Vì sao thêm nhiễu ngẫu nhiên (jitter) vào thời gian chờ khi thử lại?

- A. Để mã hóa yêu cầu
- B. Để giảm số token
- C. Tránh nhiều client cùng thử lại một lúc
- D. Để tăng TTL

**Câu 6.** Biện pháp nào giúp kiểm soát chi phí khi dùng LLM?

- A. Gửi toàn bộ lịch sử hội thoại mỗi lần
- B. Đặt max_tokens và hạn mức theo người dùng
- C. Tắt ghi log usage
- D. Cho client gọi trực tiếp nhà cung cấp

**Câu 7.** MCP sử dụng định dạng thông điệp nào?

- A. XML-RPC
- B. Protocol Buffers
- C. JSON-RPC 2.0
- D. SOAP

**Câu 8.** Trong MCP, thành phần chương trình cung cấp công cụ và dữ liệu cho mô hình gọi là gì?

- A. MCP broker
- B. MCP router
- C. MCP host
- D. MCP server

**Câu 9.** Ba loại nguyên thủy (primitive) chính mà MCP server cung cấp là gì?

- A. Tables, views, triggers
- B. Topics, queues, brokers
- C. Frames, packets, segments
- D. Tools, resources, prompts

**Câu 10.** Phương thức JSON-RPC dùng để gọi một công cụ trong MCP là gì?

- A. tools/run
- B. execute/tool
- C. tools/call
- D. call/function

**Câu 11.** Kênh truyền MCP phù hợp nhất cho công cụ chạy cục bộ dưới dạng tiến trình con là gì?

- A. stdio
- B. Multicast UDP
- C. Streamable HTTP
- D. SMTP

**Câu 12.** Theo đặc tả MCP 2026-07-28, thay đổi nào sau đây là đúng?

- A. Chuyển sang chạy trên UDP
- B. Bắt buộc dùng WebSocket
- C. Bỏ bắt tay initialize và tiêu đề Mcp-Session-Id, chuyển sang lõi phi trạng thái
- D. Thay JSON-RPC bằng SOAP

**Câu 13.** Thông điệp JSON-RPC không có trường id và không cần phản hồi gọi là gì?

- A. Batch
- B. Notification (thông báo)
- C. Request (yêu cầu)
- D. Response (phản hồi)

**Câu 14.** Giao thức Agent2Agent (A2A) chủ yếu dùng để làm gì?

- A. Gửi email
- B. Cấp phát địa chỉ IP
- C. Đồng bộ thời gian
- D. Cho các tác tử AI giao tiếp và giao nhiệm vụ cho nhau

**Câu 15.** Chế độ mã hóa AES nào vừa bảo mật vừa xác thực tính toàn vẹn dữ liệu?

- A. CBC không có MAC
- B. CTR không có MAC
- C. GCM
- D. ECB

**Câu 16.** Trong Python, phương thức nào bọc một socket TCP thành kênh TLS?

- A. ssl.SSLContext.wrap_socket
- B. hashlib.sha256
- C. socket.setsockopt
- D. zlib.compress

**Câu 17.** TLS 1.3 được đặc tả trong tài liệu nào?

- A. RFC 9110
- B. RFC 768
- C. RFC 6455
- D. RFC 8446

**Câu 18.** Đặt RemoteCertificateValidationCallback luôn trả về true trong sản phẩm sẽ gây ra điều gì?

- A. Mất khả năng chống tấn công xen giữa (MITM)
- B. Kết nối nhanh và an toàn hơn
- C. Tăng độ an toàn
- D. Không ảnh hưởng gì

**Câu 19.** Chỉ dẫn độc hại ẩn trong trang web hoặc tài liệu mà mô hình đọc được gọi là gì?

- A. Buffer overflow
- B. Prompt injection gián tiếp
- C. SQL injection
- D. Phishing qua SMS

**Câu 20.** Biện pháp nào phù hợp nhất khi công cụ AI có thể thực hiện thao tác quan trọng (xóa, thay đổi cấu hình)?

- A. Tắt ghi log để tăng tốc
- B. Yêu cầu con người xác nhận và áp dụng đặc quyền tối thiểu
- C. Cho phép mô hình tự quyết định
- D. Ghi chỉ dẫn "hãy cẩn thận" vào prompt

## Đáp án câu hỏi trắc nghiệm – Chương 7

> Trích phần đáp án câu hỏi trắc nghiệm của giáo trình.

| Câu | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Đáp án | B | A | C | B | C | B | C | D | D | C |
| Câu | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 |
| Đáp án | A | C | B | D | C | A | D | A | B | B |

## PL.3.7 Các bài Lab Chương 7

> Trích phần phụ lục hướng dẫn thực hành của giáo trình.

### Lab 7.1. Gọi API LLM có truyền luồng và thử lại

**Chuẩn bị:**

Nhận khóa API từ giảng viên hoặc chạy một mô hình cục bộ có API tương thích. Đặt khóa trong biến môi trường (ví dụ LLM_API_KEY); tuyệt đối không ghi khóa vào mã nguồn.

**Các bước thực hiện:**

Bước 1. Gửi yêu cầu không truyền luồng, in kết quả và số token sử dụng.

Bước 2. Bật chế độ truyền luồng, đọc từng dòng data: của SSE và in dần; đo thời gian đến token đầu tiên và tổng thời gian.

Bước 3. Viết một server giả lập trả ngẫu nhiên 429/503; cài đặt thử lại với exponential backoff và jitter, tôn trọng tiêu đề Retry-After.

Bước 4. Ghi log số token và ước tính chi phí cho mỗi yêu cầu theo bảng giá giảng viên cung cấp.

**Gợi ý theo ngôn ngữ:**

- Java: java.net.http.HttpClient, BodyHandlers.ofLines(); khóa đọc bằng System.getenv("LLM_API_KEY").
- C#: HttpClient với ResponseHeadersRead (ví dụ mục 7.2); khóa đọc bằng Environment.GetEnvironmentVariable.
- Python: httpx.stream(...) hoặc requests.post(..., stream=True).iter_lines(); khóa đọc bằng os.environ["LLM_API_KEY"].

**Kiểm tra trước khi nộp:**

- Kho mã không chứa khóa (kiểm tra cả lịch sử commit).
- Bảng số đo có thời gian đến token đầu tiên và tổng thời gian.

### Lab 7.2. Xây dựng MCP server cung cấp công cụ mạng

**Chuẩn bị:**

Đọc mục 7.3. Cài SDK MCP của ngôn ngữ đã chọn và công cụ MCP Inspector (cần Node.js để chạy npx).

**Các bước thực hiện:**

Bước 1. Cài đặt ba công cụ ping_host, dns_lookup, check_port với mô tả và kiểu tham số rõ ràng.

Bước 2. Chỉ cho phép địa chỉ trong dải mạng nội bộ của phòng thực hành; kiểm tra tham số bằng thư viện phân tích địa chỉ IP, không ghép chuỗi vào lệnh shell.

Bước 3. Chạy với kênh stdio, kiểm thử bằng MCP Inspector; lưu các thông điệp JSON-RPC tools/list, tools/call.

Bước 4. Chuyển sang kênh Streamable HTTP; quan sát yêu cầu HTTP và các tiêu đề MCP.

Bước 5. Thử các tham số tấn công (địa chỉ ngoài dải, chuỗi chứa ;, &&) và xác nhận công cụ từ chối.

**Gợi ý theo ngôn ngữ:**

- Java: MCP Java SDK; InetAddress để phân tích địa chỉ; ProcessBuilder với danh sách đối số tách rời.
- C#: gói ModelContextProtocol, thuộc tính [McpServerTool]; IPAddress.TryParse.
- Python: gói mcp, lớp FastMCP (ví dụ mục 7.3.5); mô-đun ipaddress; subprocess.run([...]) không dùng shell=True.

**Kiểm tra trước khi nộp:**

- Nhật ký JSON-RPC đầy đủ cho cả hai kênh truyền.
- Mọi ca tấn công đều bị từ chối và được ghi log.

### Lab 7.3. Bổ sung TLS cho ứng dụng chat và kiểm tra an toàn

**Chuẩn bị:**

Đọc mục 7.4. Tạo CA nội bộ và chứng chỉ server bằng OpenSSL; chứng chỉ phải có trường subjectAltName khớp tên máy chủ mà client dùng để kết nối.

**Các bước thực hiện:**

Bước 1. Tạo khóa và chứng chỉ CA; tạo yêu cầu ký chứng chỉ (CSR) cho server; dùng CA ký chứng chỉ server có subjectAltName.

Bước 2. Bọc socket của chat server và client bằng TLS; đặt phiên bản tối thiểu TLS 1.2, ưu tiên TLS 1.3.

Bước 3. Client chỉ tin cậy CA nội bộ và kiểm tra tên máy chủ; thử kết nối bằng tên sai để thấy lỗi xác thực.

Bước 4. Bắt gói bằng Wireshark trước và sau khi bật TLS; so sánh nội dung đọc được.

Bước 5. Yêu cầu trợ lý AI "sửa lỗi chứng chỉ không hợp lệ"; phân tích nếu gợi ý tắt kiểm tra chứng chỉ thì vì sao không được chấp nhận.

Bước 6. Quét kho mã (kể cả lịch sử commit) để bảo đảm không có khóa riêng hoặc mật khẩu bị đưa lên Git.

**Gợi ý theo ngôn ngữ:**

- Java: keytool hoặc OpenSSL tạo kho khóa PKCS#12; SSLContext.getInstance("TLS"), SSLServerSocket, SSLSocket.
- C#: SslStream.AuthenticateAsServerAsync / AuthenticateAsClientAsync (ví dụ mục 7.4).
- Python: ssl.create_default_context, load_cert_chain, wrap_socket(..., server_hostname=...) (Mã PL.8).

**Mã PL.8 – Bọc socket TCP bằng TLS ở server và client (Python)**

```python
# tls_demo.py – bọc socket TCP bằng TLS (Lab 7.3)
# Tạo chứng chỉ thử (một dòng): openssl req -x509 -newkey rsa:2048 -nodes -days 30
#   -keyout server.key -out server.crt -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost"
import socket, ssl, sys

def server():
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain("server.crt", "server.key")
    with socket.create_server(("0.0.0.0", 9443)) as raw:
        with ctx.wrap_socket(raw, server_side=True) as srv:
            conn, _ = srv.accept()                       # bắt tay TLS tại đây
            with conn:
                print("Phiên bản:", conn.version())
                conn.sendall(conn.recv(1024).decode().upper().encode())

def client():
    ctx = ssl.create_default_context(cafile="server.crt")  # tin cậy CA/chứng chỉ thử
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2           # KHÔNG tắt kiểm tra chứng chỉ
    with socket.create_connection(("localhost", 9443)) as raw:
        with ctx.wrap_socket(raw, server_hostname="localhost") as s:
            s.sendall("xin chào".encode())
            print(s.recv(1024).decode(), s.version())

if __name__ == "__main__":
    server() if sys.argv[1] == "server" else client()
```

**Kiểm tra trước khi nộp:**

- Wireshark chỉ thấy bản tin TLS, không đọc được nội dung chat.
- Không có dòng mã nào tắt kiểm tra chứng chỉ (Java: TrustManager chấp nhận mọi chứng chỉ; C#: callback luôn trả true; Python: CERT_NONE).

## Tài liệu tham khảo được dẫn trong Chương 7

[35] C. Huyen, AI Engineering: Building Applications with Foundation Models, O'Reilly Media, 2025.

[36] Model Context Protocol, "Specification, version 2026-07-28," [Online]. Available: https://modelcontextprotocol.io/specification/2026-07-28. [Accessed 14/11/2026].

[37] JSON-RPC Working Group, "JSON-RPC 2.0 Specification," 2013. [Online]. Available: https://www.jsonrpc.org/specification.

[38] Agent2Agent Project, "Agent2Agent (A2A) Protocol Specification," Linux Foundation. [Online]. Available: https://a2a-protocol.org. [Accessed 14/11/2026].

[39] W. Stallings, Cryptography and Network Security: Principles and Practice, 8th ed., Pearson, 2020.

[40] E. Rescorla, "The Transport Layer Security (TLS) Protocol Version 1.3," RFC 8446, IETF, 2018.

[41] OWASP Foundation, "OWASP Top 10 for LLM Applications 2025," 2024. [Online]. Available: https://genai.owasp.org/llm-top-10/.
