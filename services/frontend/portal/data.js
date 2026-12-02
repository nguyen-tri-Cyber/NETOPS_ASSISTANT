import { state as s, request, requestList } from "./state.js";
import { SSEParser, renderMarkdown } from "./core.mjs";
import { toolCards, usageView } from "./chat-view.js";

let historyVersion = 0,
  overviewVersion = 0,
  evidenceVersion = 0,
  aiController = null;
export function invalidateRequests() {
  historyVersion++;
  overviewVersion++;
  evidenceVersion++;
  stopAI();
}
export function stopAI() {
  aiController?.abort();
  aiController = null;
}

export async function loadOverviewChecks(deviceId, render) {
  const version = ++overviewVersion,
    token = s.token,
    id = String(deviceId || "");
  s.overviewDevice = id;
  s.overviewChecks = [];
  s.overviewChecksLoading = !!id;
  if (!id) {
    render();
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

export async function loadEvidence(id, incident, render) {
  stopAI();
  const version = ++evidenceVersion,
    token = s.token;
  s.evidenceDevice = String(id || "");
  s.incidentContext = incident;
  s.evidence = null;
  s.answer = "";
  s.aiTools = [];
  s.aiUsage = null;
  s.aiContext = null;
  s.aiStatus = "";
  s.aiBusy = false;
  s.evidenceError = "";
  s.evidenceLoading = !!id;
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
    if (version === evidenceVersion && token === s.token)
      s.evidenceError = error.message;
  } finally {
    if (version === evidenceVersion && token === s.token) {
      s.evidenceLoading = false;
      render();
    }
  }
}

export async function diagnose(render, question = null) {
  if (s.aiBusy) return;
  stopAI();
  const controller = new AbortController();
  aiController = controller;
  const version = evidenceVersion,
    token = s.token;
  const timer = setTimeout(() => controller.abort("timeout"), 180000);
  s.aiBusy = true;
  s.answer = "";
  s.aiTools = [];
  s.aiUsage = null;
  s.aiContext = null;
  s.aiStatus = "Đang kết nối Gemini và phân tích bằng chứng…";
  render();
  let done = false,
    failed = false,
    reader;
  try {
    const response = await request("/chat", {
      method: "POST",
      body: JSON.stringify({
        question:
          question?.trim() ||
          "Phân tích tình trạng hiện tại, các sự cố và bằng chứng đo. Nêu nguyên nhân còn cần kiểm chứng.",
        ...(s.evidenceDevice ? { device_id: Number(s.evidenceDevice) } : {}),
        ...(s.incidentContext ? { incident_id: s.incidentContext.id } : {}),
      }),
      stream: true,
      signal: controller.signal,
    });
    reader = response.body.getReader();
    const parser = new SSEParser((event, data) => {
      if (version !== evidenceVersion || token !== s.token) return;
      if (event === "context") s.aiContext = data;
      if (event === "tool_start") s.aiTools.push({ ...data, running: true });
      if (event === "tool_result") {
        const at = s.aiTools.findIndex((t) => t.call_id === data.call_id);
        if (at >= 0) s.aiTools[at] = { ...data, running: false };
        else s.aiTools.push({ ...data, running: false });
      }
      if (event === "usage") s.aiUsage = data;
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
      const answer = document.getElementById("ai-answer"),
        status = document.getElementById("ai-status");
      if (answer) {
        answer.innerHTML = renderMarkdown(s.answer);
        answer.hidden = !s.answer;
      }
      if (status) {
        status.textContent = s.aiStatus;
        status.hidden = false;
      }
      const tools = document.getElementById("ai-tools");
      if (tools) tools.innerHTML = toolCards();
      const usage = document.getElementById("ai-usage");
      if (usage) {
        usage.innerHTML = usageView();
        usage.hidden = !s.aiUsage;
      }
    });
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      parser.push(chunk.value);
    }
    parser.finish();
    if (!done && !failed)
      s.aiStatus =
        "Luồng AI bị gián đoạn. Phân tích nhận được chưa đầy đủ; bằng chứng đo vẫn có sẵn.";
  } catch (error) {
    if (version === evidenceVersion && token === s.token)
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
    if (version === evidenceVersion && token === s.token) {
      s.aiBusy = false;
      s.aiTools = s.aiTools.map((tool) =>
        tool.running ? { ...tool, running: false, incomplete: true } : tool,
      );
      render();
    }
  }
}
