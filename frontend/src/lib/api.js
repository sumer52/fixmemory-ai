const RAW_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").trim();
export const API_BASE = RAW_BASE.replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(message, { status = 0, code = "request_failed", details = [], network = false } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.network = network;
  }
}

function extractMessage(body, status) {
  if (body && typeof body === "object") {
    if (body.error && typeof body.error === "object") {
      return {
        message: body.error.message || `Request failed (HTTP ${status}).`,
        code: body.error.code || "request_failed",
        details: Array.isArray(body.error.details) ? body.error.details : [],
      };
    }
    if (Array.isArray(body.detail)) {
      const details = body.detail.map((item) => {
        const loc = Array.isArray(item.loc) ? item.loc.filter((part) => part !== "body").join(".") : "";
        return loc ? `${loc}: ${item.msg}` : item.msg;
      });
      return { message: "Please check the form fields.", code: "validation_error", details };
    }
    if (typeof body.detail === "string") {
      return { message: body.detail, code: "request_failed", details: [] };
    }
  }
  return { message: `Request failed (HTTP ${status}).`, code: "request_failed", details: [] };
}

async function request(path, { method = "GET", body, signal, timeoutMs = 330000 } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener("abort", () => controller.abort(), { once: true });
  }
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers: { Accept: "application/json", ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
  } catch (error) {
    clearTimeout(timer);
    if (error?.name === "AbortError") {
      throw new ApiError("The request took too long or was cancelled. Try again.", { code: "timeout", network: true });
    }
    throw new ApiError(
      `Cannot reach the FixMemory API at ${API_BASE}. Check that the backend is running and VITE_API_BASE_URL is correct.`,
      { code: "network_error", network: true }
    );
  }
  clearTimeout(timer);

  let data = null;
  const text = await response.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!response.ok) {
    const info = extractMessage(data, response.status);
    throw new ApiError(info.message, { status: response.status, code: info.code, details: info.details });
  }
  return data;
}

export const api = {
  health: () => request("/api/health", { timeoutMs: 20000 }),
  config: () => request("/api/config", { timeoutMs: 20000 }),
  samples: () => request("/api/demo/samples?limit=8", { timeoutMs: 20000 }),
  analyze: (incident, useMemory) =>
    request("/api/incidents/analyze", { method: "POST", body: { incident, use_memory: useMemory } }),
  incidents: (limit = 50) => request(`/api/incidents?limit=${limit}`, { timeoutMs: 30000 }),
  incident: (id) => request(`/api/incidents/${id}`, { timeoutMs: 30000 }),
  feedback: (incidentId, payload) =>
    request(`/api/incidents/${incidentId}/feedback`, { method: "POST", body: payload, timeoutMs: 120000 }),
  retryFeedback: (feedbackId) => request(`/api/feedback/${feedbackId}/retry`, { method: "POST", timeoutMs: 120000 }),
  memoryEvents: (limit = 60) => request(`/api/memory/events?limit=${limit}`, { timeoutMs: 30000 }),
  memoryStats: () => request("/api/memory/stats", { timeoutMs: 30000 }),
  seedMemory: (limit = 24) => request("/api/memory/seed", { method: "POST", body: { limit }, timeoutMs: 300000 }),
  reflect: (focus) => request("/api/patterns/reflect", { method: "POST", body: { focus }, timeoutMs: 300000 }),
  latestPatterns: () => request("/api/patterns/latest", { timeoutMs: 30000 }),
  benchmarkDatasets: () => request("/api/benchmark/datasets", { timeoutMs: 30000 }),
  latestBenchmark: () => request("/api/benchmark/latest", { timeoutMs: 30000 }),
  runBenchmark: (limit = 12) => request("/api/benchmark/run", { method: "POST", body: { limit }, timeoutMs: 900000 }),
};
