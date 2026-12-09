export const state = {
  token: "",
  snmpDevice: null,
  snmpData: null,
  snmpPort: null,
  snmpError: '',
  snmpLoading: false,
  csrf: "",
  username: "",
  monitoringTab: "history",
  diagnostics: [],
  diagnosticBusy: false,
  diagnosticError: "",
  diagnosticDrafts: {},
  topology: null,
  telemetry: null,
  observabilityError: "",
  services: null,
  users: [],
  aiQuestion: "",
  aiMessages: [],
  aiTools: [],
  aiUsage: null,
  aiContext: null,
  aiContextNotice: "",
  role: null,
  mode: null,
  connected: false,
  busy: false,
  loaded: false,
  updated: null,
  devices: [],
  incidents: [],
  notifications: [],
  audit: [],
  proposals: [],
  approvalNext: null,
  approvalError: '',
  telegram: null,
  auditError: "",
  page: "overview",
  query: "",
  deviceStatus: "",
  deviceService: "",
  deviceKind: "",
  targetCategory: "",
  incidentStatus: "",
  incidentDevice: "",
  selected: "",
  hours: 24,
  checks: [],
  metrics: [],
  historyError: "",
  historyLoading: false,
  overviewDevice: "",
  overviewCategory: "",
  overviewHours: 24,
  overviewChecks: [],
  overviewFreshness: null,
  overviewChecksLoading: false,
  drawer: null,
  evidence: null,
  evidenceDevice: null,
  evidenceLoading: false,
  evidenceError: "",
  incidentContext: null,
  answer: "",
  aiStatus: "",
  aiBusy: false,
  refreshSeconds: 30,
};
export const canOperate = () =>
  state.connected && ["admin", "operator"].includes(state.role);
export const canAdmin = () => state.connected && state.role === "admin";

export class APIError extends Error {
  constructor(status, message, code = "") {
    super(message);
    this.status = status;
    this.code = code;
  }
}
const messages = {
  401: "Tên đăng nhập hoặc mật khẩu không đúng, hoặc phiên đã hết hạn. Vui lòng đăng nhập lại.",
  403: "Không đủ quyền, hoặc thiết bị chưa được cấp phép / ngoài dải mạng cho phép.",
  404: "Không tìm thấy dữ liệu. Thiết bị hoặc sự cố có thể đã bị xóa.",
  409: "Tên đã tồn tại. Hãy chọn một tên khác.",
  422: "Dữ liệu chưa hợp lệ. Kiểm tra tên, địa chỉ, cổng, đường dẫn và chu kỳ đo.",
  429: "Đã vượt giới hạn yêu cầu. Chờ một phút rồi thử lại hoặc tăng chu kỳ cập nhật.",
  500: "Backend gặp lỗi xử lý. Dữ liệu đang hiển thị có thể đã cũ.",
  502: "Không kết nối được backend. Kiểm tra dịch vụ Monitoring API.",
  503: "Hệ thống chưa sẵn sàng. Kiểm tra dịch vụ, PostgreSQL và cấu hình tài khoản quản trị ở backend.",
};
export async function request(path, options = {}) {
  let response;
  try {
    response = await fetch("/api/v2" + path, {
      ...options,
      cache: "no-store",
      credentials: "same-origin",
      signal: options.signal || AbortSignal.timeout(15000),
      headers: {
        ...(state.token ? { Authorization: "Bearer " + state.token } : {}),
        ...(state.csrf ? { "X-CSRF-Token": state.csrf } : {}),
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new APIError(
      0,
      "Mất kết nối backend hoặc yêu cầu hết thời gian chờ. Kiểm tra mạng rồi thử lại.",
    );
  }
  if (!response.ok) {
    const contextErrors = {
      AI_INCIDENT_NOT_FOUND: "Sự cố đang chọn không còn tồn tại. Đã bỏ ngữ cảnh sự cố; bạn có thể gửi lại câu hỏi.",
      AI_DEVICE_UNAVAILABLE: "Thiết bị đang chọn không còn khả dụng. Đã chuyển về tổng quan; bạn có thể gửi lại câu hỏi.",
    };
    let code = "";
    let serverMessage = '';
    if ((path === "/chat" && [403, 404].includes(response.status)) || path.startsWith('/agent/') || path.includes('/snmp/') || path.startsWith('/discovery/') || path.startsWith('/inventory')) {
      try {
        const body = await response.json();
        if (Object.hasOwn(contextErrors, body?.detail?.code)) code = body.detail.code;
        if (path.startsWith('/agent/') && typeof body?.detail === 'string') serverMessage = body.detail;
        if ((path.startsWith('/discovery/') || path.startsWith('/inventory')) && typeof body?.detail === 'string') serverMessage = body.detail;
        if (path.startsWith('/discovery/') && Array.isArray(body?.detail)) serverMessage = body.detail.map(x => `${x.loc?.slice(1).join('.')}: ${x.msg}`).join('; ');
        if (path.includes('/snmp/') && typeof body?.detail?.code === 'string') {
          code = body.detail.code;
          serverMessage = `${body.detail.message || 'SNMP chưa thành công.'} (${code})`;
        }
      } catch { /* Preserve the ordinary HTTP error for non-JSON responses. */ }
    }
    throw new APIError(
      response.status,
      serverMessage || contextErrors[code] || (response.status === 404 && path === "/session"
        ? "Không tìm thấy API xác thực phiên. Backend chưa được cập nhật cùng phiên bản giao diện hoặc cổng quản trị đang trỏ sai Monitoring API. Cần cập nhật dịch vụ monitor-api rồi thử lại."
        : messages[response.status]) ||
        `Yêu cầu không thành công (HTTP ${response.status}).`,
      code,
    );
  }
  if (options.stream) return response;
  if (response.status === 204) return null;
  try {
    return await response.json();
  } catch {
    throw new APIError(
      0,
      "Backend trả về dữ liệu không hợp lệ hoặc phản hồi bị gián đoạn. Hãy thử lại.",
    );
  }
}

export async function requestList(path) {
  const rows = await request(path);
  if (!Array.isArray(rows))
    throw new APIError(
      0,
      "Backend trả về danh sách không hợp lệ. Hãy thử đồng bộ lại.",
    );
  return rows;
}
