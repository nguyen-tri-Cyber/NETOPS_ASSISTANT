import { state as s, request, requestList } from "./state.js";
import { SSEParser } from "./core.mjs";
import { syncConversation } from "./chat-view.js";
import { categoryOf, categories } from './targets.mjs';
import { overviewLatencySelection } from './overview-latency.mjs';

let historyVersion = 0,
  overviewVersion = 0,
  evidenceVersion = 0,
  aiController = null;
let conversationVersion = 0;
export function invalidateRequests() {
  historyVersion++;
  overviewVersion++;
  evidenceVersion++;
  stopAI();
}
export function stopAI() {
  const pending = s.aiMessages.at(-1);
  if (aiController && pending?.role === "assistant" && ["pending", "streaming"].includes(pending.status)) {
    pending.status = "stopped";
    pending.notice = "Đã dừng câu trả lời.";
  }
  aiController?.abort();
  aiController = null;
}

export function clearConversation(render = () => {}) {
  conversationVersion++;
  stopAI();
  Object.assign(s, {aiMessages: [], aiQuestion: "", answer: "", aiTools: [], aiUsage: null,
    aiContext: null, aiStatus: "", aiBusy: false});
  render();
  document.getElementById("chat-question")?.focus();
}

const contextKey = () => `${s.evidenceDevice || ""}:${s.incidentContext?.id || ""}${s.targetCategory ? ':' + s.targetCategory : ''}`;

export function resetEvidenceContext(notice, keepDevice = false, invalidate = true) {
  if (invalidate) {
    evidenceVersion++;
    conversationVersion++;
    stopAI();
    s.aiBusy = false;
  }
  if (!keepDevice) {
    s.evidenceDevice = "";
    s.evidence = null;
  }
  Object.assign(s, { incidentContext:null, evidenceError:"", evidenceLoading:false,
    aiContext:null, aiTools:[], aiUsage:null, answer:"", aiContextNotice:notice });
  return true;
}

export function reconcileEvidenceContext() {
  if (!s.loaded) return false;
  if (!s.evidenceDevice) {
    if (s.incidentContext || s.evidence)
      return resetEvidenceContext("Đã bỏ ngữ cảnh cũ và chuyển về tổng quan tất cả thiết bị.");
    return false;
  }
  const device = s.devices.find(d => String(d.id) === String(s.evidenceDevice));
  if (!device || (s.targetCategory && categoryOf(device) !== s.targetCategory) || device.enabled === false || device.authorized === false)
    return resetEvidenceContext("Thiết bị đang chọn không còn khả dụng. Đã chuyển về tổng quan tất cả thiết bị.");
  if (s.incidentContext) {
    if (String(s.incidentContext.device_id) !== String(device.id))
      return resetEvidenceContext("Đã bỏ ngữ cảnh sự cố không khớp với thiết bị đang chọn.", true);
    // The incident list is paginated; absence here alone does not prove deletion.
    const incident = s.incidents.find(i => i.id === s.incidentContext.id);
    if (incident) s.incidentContext = incident;
  }
  return false;
}

function historyContent(message) {
  const reads = (message.tools || []).filter(t => t.name === "query_data" && t.ok)
    .map(t => ({resource:t.data.resource, query:t.data.query, next_before_id:t.data.next_before_id}));
  if (!reads.length) return message.content.slice(0, 4000);
  let metadata = JSON.stringify(reads);
  if (metadata.length > 3000) metadata = JSON.stringify(reads.slice(-1));
  const suffix = `\nNgữ cảnh tra cứu (bộ lọc và con trỏ): ${metadata}`;
  return message.content.slice(0, Math.max(0, 4000 - suffix.length)) + suffix;
}

function completedHistory() {
  const history = [];
  for (let i = 0; i + 1 < s.aiMessages.length; i += 2) {
    const user = s.aiMessages[i], assistant = s.aiMessages[i + 1];
    if (user.role === "user" && assistant.role === "assistant" && assistant.status === "done" && assistant.content
        && user.contextKey === contextKey() && assistant.contextKey === contextKey()) {
      history.push({role: "user", content: user.content.slice(0, 4000)},
        {role: "assistant", content: historyContent(assistant)});
    }
  }
  return history.slice(-8);
}

export async function changeOverviewCategory(category, render) {
  if (!Object.hasOwn(categories, category)) return;
  s.overviewCategory = category;
  const { device } = overviewLatencySelection(s);
  await loadOverviewChecks(device?.id || "", render);
}

export async function loadOverviewChecks(deviceId, render) {
  const version = ++overviewVersion,
    token = s.token,
    id = overviewLatencySelection(s).devices.some(d => String(d.id) === String(deviceId))
      ? String(deviceId) : "";
  s.overviewDevice = id;
  s.overviewChecks = [];
  s.overviewChecksLoading = !!id;
  render();
  if (!id) {
    return;
  }
  try {
    const checks = await requestList(`/devices/${id}/checks?limit=100`);
    if (version !== overviewVersion || token !== s.token) return;
    s.overviewChecks = checks;
  } catch {
    if (version === overviewVersion && token === s.token)
      s.overviewChecks = [];
  } finally {
    if (version === overviewVersion && token === s.token) {
      s.overviewChecksLoading = false;
      if (s.page === "overview") render();
    }
  }
}

export async function loadHistory(render) {
  const version = ++historyVersion,
    token = s.token,
    id = s.selected;
  s.checks = [];
  s.metrics = [];
  s.historyError = "";
  s.historyLoading = !!id;
  render();
  if (!id) return;
  try {
    const [checks, metrics] = await Promise.all([
      requestList(`/devices/${id}/checks?limit=500`),
      requestList(`/devices/${id}/metrics?limit=500`),
    ]);
    if (version !== historyVersion || token !== s.token) return;
    s.checks = checks;
    s.metrics = metrics;
  } catch (error) {
    if (version === historyVersion && token === s.token)
      s.historyError = error.message;
  } finally {
    if (version === historyVersion && token === s.token) {
      s.historyLoading = false;
      render();
    }
  }
}

export async function loadEvidence(id, incident, render, { refresh = false } = {}) {
  if (refresh && s.aiBusy) return;
  if (!refresh && (String(id || "") !== String(s.evidenceDevice || "") || incident?.id !== s.incidentContext?.id))
    clearConversation();
  if (!refresh) stopAI();
  const version = ++evidenceVersion,
    token = s.token;
  s.evidenceDevice = String(id || "");
  s.incidentContext = id ? incident || null : null;
  if (!refresh) {
    s.evidence = null;
    s.answer = "";
    s.aiTools = [];
    s.aiUsage = null;
    s.aiContext = null;
    s.aiStatus = "";
    s.aiBusy = false;
    s.aiContextNotice = "";
  }
  s.evidenceError = "";
  s.evidenceLoading = !!id && !s.evidence;
  render();
  if (!id) return;
  try {
    const data = await request(`/devices/${id}/evidence`);
    if (
      !data?.evidence ||
      !Array.isArray(data.evidence.checks) ||
      !data.assessment
    )
      throw Error("Backend trả về bằng chứng không hợp lệ. Hãy thử tải lại.");
    if (version === evidenceVersion && token === s.token) s.evidence = data;
  } catch (error) {
    if (version === evidenceVersion && token === s.token) {
      if ([403, 404].includes(error.status))
        resetEvidenceContext("Thiết bị đang chọn không còn khả dụng. Đã chuyển về tổng quan tất cả thiết bị.", false, false);
      else s.evidenceError = error.message;
    }
  } finally {
    if (version === evidenceVersion && token === s.token) {
      s.evidenceLoading = false;
      render();
    }
  }
}

export async function diagnose(render, question = null) {
  if (s.aiBusy) return;
  const submitted = question === null
    ? "Phân tích tình trạng hiện tại, các sự cố và bằng chứng đo. Nêu nguyên nhân còn cần kiểm chứng."
    : question.trim();
  if (!submitted) return;
  reconcileEvidenceContext();
  const messages = completedHistory();
  const scope = contextKey();
  stopAI();
  const controller = new AbortController();
  aiController = controller;
  const version = evidenceVersion,
    token = s.token,
    chatVersion = conversationVersion;
  const current = () => version === evidenceVersion && token === s.token && chatVersion === conversationVersion;
  const timer = setTimeout(() => controller.abort("timeout"), 180000);
  s.aiBusy = true;
  s.answer = "";
  s.aiTools = [];
  s.aiUsage = null;
  s.aiContext = null;
  s.aiStatus = "Đang đọc dữ liệu và phân tích yêu cầu…";
  s.aiQuestion = "";
  const assistant = {role: "assistant", content: "", status: "pending", tools: [], usage: null, notice: "", contextKey:scope};
  s.aiMessages.push({role: "user", content: submitted, status: "done", contextKey:scope}, assistant);
  s.aiMessages = s.aiMessages.slice(-40);
  render();
  syncConversation(true);
  document.getElementById("chat-question")?.focus();
  let done = false,
    failed = false,
    reader;
  try {
    const response = await request("/chat", {
      method: "POST",
      body: JSON.stringify({
        question: submitted,
        ...(s.targetCategory ? {target_category:s.targetCategory} : {}),
        messages,
        ...(s.evidenceDevice ? { device_id: Number(s.evidenceDevice) } : {}),
        ...(s.incidentContext ? { incident_id: s.incidentContext.id } : {}),
      }),
      stream: true,
      signal: controller.signal,
    });
    reader = response.body.getReader();
    const parser = new SSEParser((event, data) => {
      if (!current()) return;
      if (event === "meta") assistant.source = data.source;
      if (event === "context") s.aiContext = data;
      if (event === "tool_start") s.aiTools.push({ ...data, running: true });
      if (event === "tool_result") {
        const at = s.aiTools.findIndex((t) => t.call_id === data.call_id);
        if (at >= 0) s.aiTools[at] = { ...data, running: false };
        else s.aiTools.push({ ...data, running: false });
      }
      if (event === "usage") {
        s.aiUsage = data;
        if (data.provider) {
          s.services ||= {};
          s.services.gateway = {...s.services.gateway, available: true, mode: data.provider, model: data.model};
        }
      }
      if (event === "notice") s.aiStatus = data.message;
      if (
        event === "evidence" &&
        data?.evidence &&
        Array.isArray(data.evidence.checks) &&
        data.assessment
      )
        s.evidence = data;
      if (event === "delta" && !failed) {
        s.answer += data.text || "";
        s.aiStatus = "Đang nhận phân tích…";
      }
      if (event === "error") {
        failed = true;
        s.aiStatus =
          data.message ||
          "AI không khả dụng hoặc luồng bị lỗi. Bằng chứng đo vẫn có sẵn; bạn có thể thử phân tích lại.";
      }
      if (event === "done") {
        done = true;
        if (!failed)
          s.aiStatus =
            data.status === "ok"
              ? "Phân tích hoàn tất. Kiểm chứng các gợi ý trước khi xử lý."
              : "Phân tích không hoàn tất. Bằng chứng đo vẫn có sẵn.";
      }
      assistant.content = s.answer;
      assistant.tools = s.aiTools;
      assistant.usage = s.aiUsage;
      assistant.status = failed ? "error" : done ? "done" : s.answer ? "streaming" : "pending";
      if (failed || event === "notice") assistant.notice = s.aiStatus;
      syncConversation();
    });
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      parser.push(chunk.value);
    }
    parser.finish();
    if (current() && !done && !failed)
      s.aiStatus =
        "Luồng AI bị gián đoạn. Phân tích nhận được chưa đầy đủ; bằng chứng đo vẫn có sẵn.";
  } catch (error) {
    if (current() && ["AI_INCIDENT_NOT_FOUND", "AI_DEVICE_UNAVAILABLE"].includes(error.code))
      resetEvidenceContext(error.message, error.code === "AI_INCIDENT_NOT_FOUND", false);
    if (current())
      s.aiStatus = controller.signal.aborted
        ? controller.signal.reason === "timeout"
          ? "AI hết thời gian chờ. Bằng chứng đo vẫn có sẵn."
          : "Đã dừng phân tích. Bằng chứng đo vẫn có sẵn."
        : error instanceof SyntaxError
          ? "Luồng AI trả dữ liệu không hợp lệ. Bằng chứng đo vẫn có sẵn."
          : error.message;
  } finally {
    clearTimeout(timer);
    reader?.releaseLock();
    if (aiController === controller) aiController = null;
    if (current()) {
      s.aiBusy = false;
      s.aiTools = s.aiTools.map((tool) =>
        tool.running ? { ...tool, running: false, incomplete: true } : tool,
      );
      assistant.tools = s.aiTools;
      if (!done || failed) {
        assistant.status = controller.signal.aborted ? "stopped" : "error";
        assistant.notice = s.aiStatus;
      }
      render();
      document.getElementById("chat-question")?.focus();
    }
  }
}
