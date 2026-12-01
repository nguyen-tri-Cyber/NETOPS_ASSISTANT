import { state as s, request, requestList } from "./state.js";
import { SSEParser } from "./core.mjs";

let historyVersion = 0,
  evidenceVersion = 0,
  aiController = null;
export function invalidateRequests() {
  historyVersion++;
  evidenceVersion++;
  stopAI();
}
export function stopAI() {
  aiController?.abort();
  aiController = null;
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

export async function diagnose(render) {
  if (s.aiBusy || !s.evidenceDevice) return;
  stopAI();
  const controller = new AbortController();
  aiController = controller;
  const version = evidenceVersion,
    token = s.token;
  const timer = setTimeout(() => controller.abort("timeout"), 90000);
  s.aiBusy = true;
  s.answer = "";
  s.aiStatus = "Đang kết nối Gemini và phân tích bằng chứng…";
  render();
  let done = false,
    failed = false,
    reader;
  try {
    const response = await request(`/devices/${s.evidenceDevice}/diagnose`, {
      method: "POST",
      stream: true,
      signal: controller.signal,
    });
    reader = response.body.getReader();
    const parser = new SSEParser((event, data) => {
      if (version !== evidenceVersion || token !== s.token) return;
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
        answer.textContent = s.answer;
        answer.hidden = !s.answer;
      }
      if (status) {
        status.textContent = s.aiStatus;
        status.hidden = false;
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
      render();
    }
  }
}
