# Bằng chứng kiểm thử Docker Compose + HTTPS Profile

- Thời điểm kiểm thử: `2026-12-01T14:30:32.729243+00:00`

## 1. Kiểm tra an toàn image, quyền non-root & tiện ích Linux
- UID/GID `tools`: `uid=10001(appuser) gid=10001(appuser) groups=10001(appuser)`
- Kiểm tra `ping -c 1 127.0.0.1` trong `tools`: `0% packet loss`
- Kiểm tra không đóng gói `.env` hay `certs` vào image: `CLEAN_IMAGE`
- Quyền đọc TLS cert từ container `https-proxy` (`appuser`): `CERTS_READABLE`

## 2. Kiểm thử chế độ `mock` qua HTTPS Proxy (`https://localhost:13443`)
- `/api/v1/status`: `mode=mock`, `simulated=True`, `services={"frontend": {"status": "ok", "service": "frontend", "mode": "mock", "contract_version": "0.1"}, "agent": {"status": "standalone-mock", "mode": "mock"}, "llm_gateway": {"status": "standalone-mock", "mode": "mock"}, "mcp_tools": {"status": "standalone-mock", "mode": "mock"}}`
- `POST /api/v1/chat`: `meta.simulated=True`, events=`79`, final=`('done', {'status': 'ok'})`

## 3. Chuyển sang chế độ `real` (Gemini API + MCP Streamable HTTP) qua HTTPS Proxy
- `docker compose --profile https ps` (real mode):
```text
NAME                             IMAGE                          COMMAND                  SERVICE       CREATED          STATUS                    PORTS
netops_assistant-agent-1         netops_assistant-agent         "python -m uvicorn s…"   agent         46 seconds ago   Up 32 seconds (healthy)   
netops_assistant-frontend-1      netops_assistant-frontend      "python -m uvicorn s…"   frontend      45 seconds ago   Up 21 seconds (healthy)   127.0.0.1:13000->3000/tcp
netops_assistant-https-proxy-1   netops_assistant-https-proxy   "python -m infra.htt…"   https-proxy   44 seconds ago   Up 11 seconds (healthy)   127.0.0.1:13443->3443/tcp
netops_assistant-llm-1           netops_assistant-llm           "python -m uvicorn s…"   llm           46 seconds ago   Up 43 seconds (healthy)   
netops_assistant-tools-1         netops_assistant-tools         "python -m uvicorn s…"   tools         46 seconds ago   Up 43 seconds (healthy)
```
- `/api/v1/status`: `mode=real`, `simulated=False`, `services={"frontend": {"status": "ok", "service": "frontend", "mode": "real", "contract_version": "0.1"}, "agent": {"status": "ok", "mode": "real", "contract_version": "0.1"}, "llm_gateway": {"status": "ok", "mode": "gemini", "contract_version": "0.1"}, "mcp_tools": {"status": "ok", "mode": "real", "contract_version": "0.1"}}`
- Chat 1 (`Ping 127.0.0.1`): `meta.simulated=False`, tool=`['ping_host']`, usage=`{"input_tokens": 475, "output_tokens": 163, "cost_usd": null, "simulated": false}`, final=`('done', {'status': 'ok'})`
- Chat 2 (`read_log sample`): tool=`['read_log']`, usage=`{"input_tokens": 424, "output_tokens": 264, "cost_usd": null, "simulated": false}`, final=`('done', {'status': 'ok'})`
