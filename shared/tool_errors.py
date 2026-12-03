"""Controlled diagnostics, safe to forward without exception text or target data."""
ERRORS = {
    'DNS_RESOLUTION_FAILED': ('measurement', 'Không phân giải được tên miền tại nguồn đo.'),
    'DNS_TIMEOUT': ('measurement', 'Phân giải DNS quá thời gian chờ.'),
    'TARGET_REJECTED': ('policy', 'Đích nằm ngoài dải mạng được phép; chưa thực hiện phép đo.'),
    'INVALID_ARGUMENTS': ('validation', 'Tham số công cụ không hợp lệ; chưa thực hiện phép đo.'),
    'TOOL_EXECUTION_FAILED': ('execution', 'Không thực thi được công cụ tại nguồn đo.'),
    'TOOL_TIMEOUT': ('execution', 'Không nhận được kết quả công cụ trong thời gian chờ.'),
    'MCP_CONNECTION_ERROR': ('execution', 'Không kết nối được dịch vụ công cụ.'),
    'MCP_TOOL_MISSING': ('execution', 'Dịch vụ không cung cấp công cụ được yêu cầu.'),
    'MCP_INVALID_RESULT': ('execution', 'Dịch vụ công cụ trả kết quả không hợp lệ.'),
    'ICMP_TIMEOUT': ('measurement', 'Không nhận được phản hồi ICMP trong thời gian chờ.'),
    'TOOL_FAILED': ('execution', 'Công cụ thất bại, chưa có kết quả đo hợp lệ.'),
}

DNS_REASONS = {
    'EAI_AGAIN': 'Bộ phân giải hệ điều hành báo lỗi tạm thời; cần kiểm tra lại resolver.',
    'EAI_NONAME': 'Bộ phân giải hệ điều hành không tìm được tên; chưa xác minh phản hồi DNS authoritative.',
    'EAI_OTHER': 'Bộ phân giải hệ điều hành báo lỗi; chưa đủ dữ liệu xác định nguyên nhân.',
}


class DiagnosticError(ValueError):
    def __init__(self, code, dns_reason=None):
        self.code = code
        self.dns_reason = dns_reason if isinstance(dns_reason, str) and dns_reason in DNS_REASONS else None
        super().__init__(ERRORS[code][1])


def error_data(code):
    code = code if isinstance(code, str) and code in ERRORS else 'TOOL_FAILED'
    return {'error_code': code, 'error_kind': ERRORS[code][0]}
