/**
 * 与后端 Flask API 通信：统一 baseURL、Bearer Token、超时与错误文案。
 * 开发环境经 Vite 将 /api 代理到本机 5001；生产可设 VITE_API_BASE。
 */
import axios from "axios";

/** 开发环境默认 /api，由 Vite 代理到后端，避免 localhost 与 127.0.0.1 跨域。 */
function resolveApiBaseURL() {
  const v = import.meta.env.VITE_API_BASE;
  if (typeof v === "string" && v.trim()) {
    return v.trim().replace(/\/$/, "");
  }
  if (import.meta.env.DEV) {
    return "/api";
  }
  return "http://127.0.0.1:5001/api";
}

export const api = axios.create({
  baseURL: resolveApiBaseURL(),
  timeout: 30000,
});

export function formatApiError(err) {
  if (err?.response?.data?.error) {
    return err.response.data.error;
  }
  const msg = err?.message || "";
  const code = err?.code || "";
  if (!err?.response && (code === "ECONNABORTED" || msg.toLowerCase().includes("timeout"))) {
    return "请求超时，请稍后重试（对话生成可能需要更久）。";
  }
  if (!err?.response && (code === "ERR_NETWORK" || msg === "Network Error")) {
    return (
      "无法连接后端。请确认：① 已在 backend 运行 run_backend.ps1（端口 5001）；② 前端使用 npm run dev（不要用「直接打开 dist」除非已配置 VITE_API_BASE）。"
    );
  }
  return msg || "请求失败";
}

export function setToken(token) {
  if (token) {
    api.defaults.headers.common.Authorization = `Bearer ${token}`;
  } else {
    delete api.defaults.headers.common.Authorization;
  }
}

// 刷新页面后尽早恢复 Authorization
try {
  const stored = localStorage.getItem("token");
  if (stored) setToken(stored);
} catch {
  /* ignore */
}

export async function requestRegisterCode(target) {
  const { data } = await api.post("/auth/request-register-code", { target });
  return data;
}

export async function registerParent(payload) {
  const { data } = await api.post("/auth/register-parent", payload);
  return data;
}

export async function login(payload) {
  const { data } = await api.post("/auth/login", payload);
  return data;
}

export async function forgotPassword(username) {
  const { data } = await api.post("/auth/forgot-password", { username });
  return data;
}

export async function resetPassword(payload) {
  const { data } = await api.post("/auth/reset-password", payload);
  return data;
}

export async function getMe() {
  const { data } = await api.get("/me");
  return data;
}

export async function updateMe(payload) {
  const { data } = await api.patch("/me", payload);
  return data;
}

export async function changePassword(payload) {
  const { data } = await api.post("/auth/change-password", payload);
  return data;
}

export async function parentChildren() {
  const { data } = await api.get("/parent/children");
  return data;
}

export async function addChild(payload) {
  const { data } = await api.post("/parent/children", payload);
  return data;
}

export async function updateChild(childId, payload) {
  const { data } = await api.patch(`/parent/children/${childId}`, payload);
  return data;
}

export async function deleteChild(childId) {
  const { data } = await api.delete(`/parent/children/${childId}`);
  return data;
}

export async function adminUsers() {
  const { data } = await api.get("/admin/users");
  return data;
}

export async function adminCreateUser(payload) {
  const { data } = await api.post("/admin/users", payload);
  return data;
}

export async function adminUpdateUser(userId, payload) {
  const { data } = await api.patch(`/admin/users/${userId}`, payload);
  return data;
}

export async function adminDeleteParent(parentId) {
  const { data } = await api.delete(`/admin/parents/${parentId}`);
  return data;
}

export async function adminDeleteUser(userId) {
  const { data } = await api.delete(`/admin/users/${userId}`);
  return data;
}

export async function sendInteraction(payload) {
  // DeepSeek 对话生成最坏情况可能较慢；避免前端 30s 超时导致“对话失败但后端其实还在处理”
  const { data } = await api.post("/interaction", payload, { timeout: 120000 });
  return data;
}

export async function sendInteractionAudio(formData) {
  const { data } = await api.post("/interaction/audio", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 120000,
  });
  return data;
}

export async function transcribeInteractionAudio(formData) {
  const { data } = await api.post("/interaction/transcribe", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    // 本地 Whisper 首次加载或长音频可能超过 20s
    timeout: 120000,
  });
  return data;
}

export async function analyzeVision(payload) {
  const { data } = await api.post("/vision/analyze", payload);
  return data;
}

export async function getChildLearningProfile() {
  const { data } = await api.get("/child/learning-profile");
  return data;
}

export async function evaluatePronunciation(formData) {
  const { data } = await api.post("/child/pronunciation/evaluate", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 120000,
  });
  return data;
}

export async function listDialogueSessions() {
  const { data } = await api.get("/child/dialogue-sessions");
  return data;
}

export async function getDialogueSession(sessionId) {
  const { data } = await api.get(`/child/dialogue-sessions/${sessionId}`);
  return data;
}

export async function endDialogueSession(sessionId) {
  const { data } = await api.post(`/child/dialogue-sessions/${sessionId}/end`);
  return data;
}

export async function sendLearningHeartbeat(logId, seconds = 30) {
  const { data } = await api.post("/child/learning-heartbeat", { log_id: logId, seconds });
  return data;
}

export async function getParentChildLearningSummary(childId, days = 30) {
  const { data } = await api.get(`/parent/children/${childId}/learning-summary`, { params: { days } });
  return data;
}

export async function getChildTimeLimits() {
  const { data } = await api.get("/child/time-limits");
  return data;
}

function _triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 200);
}

export async function getParentChildLearningTrend(childId, days = 30) {
  const { data } = await api.get(`/parent/children/${childId}/learning-trend`, { params: { days } });
  return data;
}

export async function getParentChildLearningReport(childId, period = "week") {
  const { data } = await api.get(`/parent/children/${childId}/learning-report`, { params: { period } });
  return data;
}

export async function downloadParentChildExport(childId, days = 30) {
  const res = await api.get(`/parent/children/${childId}/learning-export`, { params: { days }, responseType: "blob" });
  _triggerDownload(res.data, `child_${childId}_learning.xlsx`);
}

export async function getAdminSystemStats(days = 30) {
  const { data } = await api.get("/admin/system-stats", { params: { days } });
  return data;
}

export async function downloadAdminExport(days = 30) {
  const res = await api.get("/admin/system-export", { params: { days }, responseType: "blob" });
  _triggerDownload(res.data, "system_learning_records.xlsx");
}

// ── Task API ──

export async function createTask(payload) {
  const { data } = await api.post("/parent/tasks", payload);
  return data;
}

export async function listParentTasks(childId) {
  const params = childId ? { child_id: childId } : {};
  const { data } = await api.get("/parent/tasks", { params });
  return data;
}

export async function updateTask(taskId, payload) {
  const { data } = await api.patch(`/parent/tasks/${taskId}`, payload);
  return data;
}

export async function deleteTask(taskId) {
  const { data } = await api.delete(`/parent/tasks/${taskId}`);
  return data;
}

export async function listChildTasks() {
  const { data } = await api.get("/child/tasks");
  return data;
}

export async function updateChildTaskStatus(taskId, status) {
  const { data } = await api.patch(`/child/tasks/${taskId}/status`, { status });
  return data;
}

// ── Points & Rewards ──

export async function listParentRewards() {
  const { data } = await api.get("/parent/rewards");
  return data;
}

export async function createParentReward(payload) {
  const { data } = await api.post("/parent/rewards", payload);
  return data;
}

export async function updateParentReward(rewardId, payload) {
  const { data } = await api.patch(`/parent/rewards/${rewardId}`, payload);
  return data;
}

export async function deleteParentReward(rewardId) {
  const { data } = await api.delete(`/parent/rewards/${rewardId}`);
  return data;
}

export async function getParentChildPoints(childId) {
  const { data } = await api.get(`/parent/children/${childId}/points`);
  return data;
}

export async function listParentRedemptions(status) {
  const params = status ? { status } : {};
  const { data } = await api.get("/parent/redemptions", { params });
  return data;
}

export async function updateParentRedemption(redemptionId, payload) {
  const { data } = await api.patch(`/parent/redemptions/${redemptionId}`, payload);
  return data;
}

export async function getChildPoints() {
  const { data } = await api.get("/child/points");
  return data;
}

export async function listChildRewards() {
  const { data } = await api.get("/child/rewards");
  return data;
}

export async function redeemChildReward(rewardId) {
  const { data } = await api.post(`/child/rewards/${rewardId}/redeem`);
  return data;
}

export async function listChildRedemptions() {
  const { data } = await api.get("/child/redemptions");
  return data;
}
