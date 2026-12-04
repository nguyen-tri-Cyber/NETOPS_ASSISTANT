"""Controlled definitions shared by evidence, MCP and grounded answers."""
import math

MEASUREMENT_INSTRUCTIONS = (
    'Latency is protocol-specific: ICMP RTT is not HTTP(S) response time. '
    'Never average latency across different protocols. Report the measured time range, '
    'sample count, outcome filter and timeout population with statistics. Null timeout '
    'latencies are excluded, never zero. ICMP no-reply percentage is only this ICMP '
    'sample; it does not establish TCP/HTTPS packet loss or a root cause. '
    'Do not assign incident severity from relative chart bar lengths without a configured threshold.'
)

_DEFINITIONS = {
    'icmp': ('RTT ping', 'RTT của các gói có Echo Reply; không gồm DNS hay khởi chạy lệnh.',
             'Không phản hồi ICMP không chứng minh TCP/HTTPS mất gói. Mẫu ít không đại diện độ ổn định dài hạn.'),
    'http': ('Thời gian phản hồi HTTP', 'TCP và chờ dòng trạng thái HTTP, kể cả GET dự phòng; không gồm DNS hoặc tải toàn trang.',
             'Không phải RTT ping hoặc thời gian tải trang trong trình duyệt.'),
    'https': ('Thời gian phản hồi HTTPS', 'TCP, TLS và chờ dòng trạng thái HTTP, kể cả GET dự phòng; không gồm DNS hoặc tải toàn trang.',
              'Không phải RTT ping. Mỗi lượt mở kết nối mới; chưa xác định bước nào chậm nếu thiếu số đo từng bước.'),
    'tcp': ('Thời gian kiểm tra TCP', 'DNS, mở và đóng kết nối TCP tại nguồn giám sát.',
            'Không chứng minh đăng nhập hoặc chức năng ứng dụng hoạt động.'),
    'dns': ('Thời gian kiểm tra DNS', 'Theo chế độ: phân giải tại nguồn đo hoặc truy vấn máy chủ DNS đã khai báo.',
            'Không phải RTT ICMP và không xác minh toàn bộ hệ thống DNS.'),
    'tls': ('Thời gian bắt tay TLS', 'TCP, tạo ngữ cảnh và bắt tay TLS; không gồm DNS.',
            'Không đo HTTP hay tải toàn bộ nội dung ứng dụng.'),
}


def measurement_for(protocol):
    label, includes, limitation = _DEFINITIONS.get(protocol, ('Chưa rõ phép đo', 'Chưa xác định.', 'Không gộp với giao thức khác.'))
    return {'protocol':protocol, 'label':label, 'unit':'ms', 'includes':includes, 'limitation':limitation}


def measurement_definitions():
    return {key:measurement_for(key) for key in _DEFINITIONS}


def ping_description(data):
    if data.get('sample_complete') is False:
        return 'Phép đo ping chưa hoàn tất; chưa đủ thống kê gói gửi/nhận để tính tỷ lệ không phản hồi ICMP.'
    text = 'Có phản hồi ping.' if data.get('reachable') else 'Không nhận được phản hồi ping; chưa đủ để đánh giá dịch vụ web.'
    sent, replies, rtt = data.get('packets_sent'), data.get('echo_replies'), data.get('rtt_ms')
    if type(sent) is int and type(replies) is int and 0 <= replies <= sent and sent > 0:
        percent = round(100 * (sent - replies) / sent, 2)
        text += f' ICMP nhận {replies}/{sent} gói; không phản hồi {percent:g}% trong mẫu này.'
    if type(rtt) in (int, float) and math.isfinite(rtt) and rtt >= 0:
        text += f' RTT {rtt:g} ms, chỉ tính gói có phản hồi.'
    if type(sent) is int or type(rtt) in (int, float):
        text += ' Không suy ra tỷ lệ mất gói TCP/HTTPS hoặc nguyên nhân gốc từ mẫu ICMP này.'
    return text
