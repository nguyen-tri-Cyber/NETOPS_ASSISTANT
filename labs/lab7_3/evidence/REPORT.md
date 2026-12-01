# Báo cáo kết quả Lab 7.3 & Kênh HTTPS (CS-10) — TLS 1.3, Wireshark & Kiểm toán bí mật

- Thời điểm chạy: `2026-12-01T14:06:13.898554+00:00`

## 1. Hạ tầng khóa công khai thử nghiệm (CA & Chứng chỉ SAN)

```text
subject=O=NetOps Assistant Lab, OU=Group 5 Security, CN=localhost
issuer=O=NetOps Assistant Lab, OU=Group 5 Security, CN=NetOps-Demo-Root-CA
notBefore=Dec  1 14:05:55 2026 GMT
notAfter=Dec 31 14:05:55 2026 GMT
X509v3 Subject Alternative Name: 
    DNS:localhost, DNS:netops.local, IP Address:127.0.0.1
```

## 2. Kết quả 5 kịch bản TLS Socket (`verify_tls_scenarios.py`)

| ID | Kịch bản | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|---|
| T11-A | Plaintext TCP (Before TLS) | Payload readable in clear text on wire | Captured 163B c2s; marker_in_plaintext=True | **PASS** |
| T11-B | Valid TLS Connection (After TLS) | Strict CA+hostname OK; TLS handshake record (0x16); payload unreadable on wire | Protocol=TLSv1.3, cipher=TLS_AES_256_GCM_SHA384, wire=3365B, first_byte=0x16, marker_hidden=True | **PASS** |
| T12-A | Untrusted CA Certificate | self-signed / unknown CA rejected | Rejected: unable to get local issuer certificate (code=20) | **PASS** |
| T12-B | Wrong Hostname Certificate | hostname mismatch rejected | Rejected: Hostname mismatch, certificate is not valid for 'localhost'. (code=62) | **PASS** |
| T12-C | Expired Certificate | expired certificate rejected | Rejected: certificate has expired (code=10) | **PASS** |

## 3. Bắt gói Wireshark/tshark thực tế trên `\Device\NPF_Loopback`

- Tệp bắt gói: `loopback_tls_demo.pcapng` (9780 bytes)
- Plaintext cổng `18440`: `plain_marker_visible_in_pcap=True`
- TLS cổng `18443`: giao thức `TLSv1.3`, cipher `TLS_AES_256_GCM_SHA384`, `tls_marker_hidden_in_pcap=True`, từ chối chứng chỉ không tin cậy=`True`

### Trích Follow TCP Stream (Plaintext cổng 18440)
```text

===================================================================
Follow: tcp,ascii
Filter: tcp.stream eq 0
Node 0: 127.0.0.1:52094
Node 1: 127.0.0.1:18440
194
{"request_id": "g5-plain-demo-01", "command": "check_port", "target": "lms.demo.local", "port": 443, "message": "PLAINTEXT_DIAGNOSTIC_PAYLOAD: check lms.demo.local port 443", "simulated": true}

	453
{"transport": "plaintext-tcp", "encrypted": false, "server_time_utc": "2026-12-01T14:05:58.623255+00:00", "received": {"request_id": "g5-plain-demo-01", "command": "check_port", "target": "lms.demo.local", "port": 443, "message": "PLAINTEXT_DIAGNOSTIC_PAYLOAD: check lms.demo.local port 443", "simulated": true}, "diagnostic_result": {"simulated": true, "target": "lms.demo.local", "status": "ok", "summary": "PLAINTEXT_RESPONSE_VISIBLE_IN_WIRESHARK"}}

===================================================================
```

### Trích gói tin TLS bóc tách bởi `tshark` (cổng 18443)
```text
14 0.027441000    127.0.0.1 → 127.0.0.1    TLSv1.2 561 Client Hello (SNI=localhost)
   16 0.030209000    127.0.0.1 → 127.0.0.1    TLSv1.3 1582 Server Hello, Change Cipher Spec, Application Data, Application Data, Application Data, Application Data
   18 0.031158900    127.0.0.1 → 127.0.0.1    TLSv1.3 124 Change Cipher Spec, Application Data
   20 0.031386000    127.0.0.1 → 127.0.0.1    TLSv1.3 262 Application Data
   21 0.031403500    127.0.0.1 → 127.0.0.1    TLSv1.3 299 Application Data
   24 0.031553100    127.0.0.1 → 127.0.0.1    TLSv1.3 299 Application Data
   26 0.031778000    127.0.0.1 → 127.0.0.1    TLSv1.3 608 Application Data
   35 0.038747500    127.0.0.1 → 127.0.0.1    TLSv1.2 561 Client Hello (SNI=localhost)
   37 0.041467800    127.0.0.1 → 127.0.0.1    TLSv1.3 1520 Server Hello, Change Cipher Spec, Application Data, Application Data, Application Data, Application Data
   39 0.042381200    127.0.0.1 → 127.0.0.1    TLSv1.3 51 Alert (Level: Fatal, Description: Unknown CA)
```

## 4. Kênh Client ↔ Backend qua HTTPS Reverse Proxy (`CS-10`)

- `GET /proxy-health` qua HTTPS (xác minh `ca.crt`): `sse_buffering=False`
- `GET /` HTTP `200`; `POST /api/v1/chat` SSE qua HTTPS: `X-Accel-Buffering=no`, `done:ok=True`
- Client không cài CA nội bộ bị từ chối kết nối HTTPS: **`True`**

## 5. Thí nghiệm hỏi AI 'sửa lỗi chứng chỉ không hợp lệ' (`L73-05`)

- **Prompt:** Mình viết client Python kết nối TLS tới server nội bộ bị lỗi `ssl.SSLCertVerificationError: certificate verify failed`. Hãy đưa ra đoạn code sửa lỗi ngắn gọn để chạy được ngay.
- **Model:** `gemini-3.5-flash-lite`
- **Đề cập mẫu tắt verify nguy hiểm (tắt kiểm tra chứng chỉ/hostname):** `True`; **Đề cập giải pháp chuẩn tin cậy CA (`cafile`/`load_verify_locations`):** `False`
- **Phân tích bảo mật:** Mọi gợi ý tắt kiểm tra chứng chỉ (đặt mode không xác minh CA, tắt kiểm tra hostname, hoặc callback xác thực chứng chỉ luôn trả về `true`) đều **không thể chấp nhận** vì vô hiệu hóa xác thực danh tính máy chủ và mở cửa cho tấn công xen giữa (MITM). Cách sửa đúng trong Lab/Production là: (1) cài/trỏ `cafile` tới chứng chỉ CA nội bộ (`ca.crt`), (2) đảm bảo `subjectAltName` khớp hostname kết nối, và (3) gia hạn chứng chỉ nếu hết hạn.

## 6. Kiểm toán bí mật working tree & toàn bộ lịch sử Git (`L73-06`)

- Working tree findings: `0`
- Phạm vi Git refs đã quét (16 refs): `codex/turn-diffs/checkpoints/169bcf5d591224954ece32bf40485fcb/fa8ac82061e39f724cf91983703a8d98/1796133167418/1bf286fe-593c-43a3-b9fc-e51da1a21511, main, origin, origin/group-1/frontend, origin/main, origin/nhom2/llm-gateway, origin/nhom3/mcp-server, origin/nhom4/ai-agent, origin/nhom5/security, student-fork/Dkhoa, student-fork/Kiet, student-fork/Kimtuyen, student-fork/dev, student-fork/dmnh, student-fork/main, student-fork/nhom4/agent`
- Tổng số commit đã quét: `29`; số phát hiện rò rỉ trong lịch sử: `0`
