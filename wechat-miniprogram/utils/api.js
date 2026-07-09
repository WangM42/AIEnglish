/**
 * 统一封装 wx.request：
 *  - 自动拼接 API 基址与 Bearer token；
 *  - 解析后端 {error: ...} 错误文案并友好提示；
 *  - 401 时清空本地登录态并跳回登录页。
 */
const { API_BASE_URL } = require("./config");

function getApp_() {
  // 避免在 utils 中与 App 循环依赖
  return getApp();
}

function buildUrl(path, params) {
  let url = path.startsWith("http") ? path : API_BASE_URL + path;
  if (params && typeof params === "object") {
    const qs = Object.keys(params)
      .filter((k) => params[k] !== undefined && params[k] !== null && params[k] !== "")
      .map((k) => `${encodeURIComponent(k)}=${encodeURIComponent(params[k])}`)
      .join("&");
    if (qs) url += (url.includes("?") ? "&" : "?") + qs;
  }
  return url;
}

function formatError(res, err) {
  if (res && res.data && res.data.error) return res.data.error;
  if (res && res.statusCode) {
    if (res.statusCode === 401) return "登录已失效，请重新登录";
    if (res.statusCode === 403) return "没有权限执行该操作";
    if (res.statusCode >= 500) return "服务器异常，请稍后再试";
  }
  if (err && err.errMsg) {
    if (err.errMsg.includes("timeout")) return "请求超时，请稍后再试";
    if (err.errMsg.includes("fail")) return "无法连接后端，请检查网络与 API 基址配置";
  }
  return "请求失败";
}

function handleUnauthorized() {
  const app = getApp_();
  if (app && typeof app.clearSession === "function") app.clearSession();
  // 避免重复跳转
  const pages = getCurrentPages();
  const current = pages.length ? pages[pages.length - 1].route : "";
  if (current && !current.endsWith("login/login")) {
    wx.reLaunch({ url: "/pages/login/login" });
  }
}

// 微信 wx.request 官方 method 列表里没有 PATCH，部分基础库 / 真机环境会以
// `request:fail` 直接失败（前端会展示「无法连接后端」）。这里把 PATCH 统一改写
// 成 POST + X-HTTP-Method-Override 头，后端在 before_request 里再翻回 PATCH。
function request(method, path, { data, params, header, timeout } = {}) {
  const app = getApp_();
  const token = (app && app.globalData && app.globalData.token) || "";
  const fullHeader = { "Content-Type": "application/json", ...(header || {}) };
  if (token) fullHeader.Authorization = `Bearer ${token}`;

  let realMethod = method;
  if (method === "PATCH") {
    fullHeader["X-HTTP-Method-Override"] = "PATCH";
    realMethod = "POST";
  }

  return new Promise((resolve, reject) => {
    wx.request({
      url: buildUrl(path, params),
      method: realMethod,
      data,
      header: fullHeader,
      timeout: timeout || 30000,
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data);
          return;
        }
        if (res.statusCode === 401) handleUnauthorized();
        const msg = formatError(res);
        const error = new Error(msg);
        error.response = res;
        reject(error);
      },
      fail(err) {
        const msg = formatError(null, err);
        const error = new Error(msg);
        error.cause = err;
        reject(error);
      },
    });
  });
}

const http = {
  get: (path, opts) => request("GET", path, opts),
  post: (path, data, opts) => request("POST", path, { ...(opts || {}), data }),
  patch: (path, data, opts) => request("PATCH", path, { ...(opts || {}), data }),
  del: (path, opts) => request("DELETE", path, opts),
};

// ── Auth ─────────────────────────────────────────────
const login = (payload) => http.post("/auth/login", payload);
const requestRegisterCode = (target) => http.post("/auth/request-register-code", { target });
const registerParent = (payload) => http.post("/auth/register-parent", payload);
const forgotPassword = (username) => http.post("/auth/forgot-password", { username });
const resetPassword = (payload) => http.post("/auth/reset-password", payload);
const changePassword = (payload) => http.post("/auth/change-password", payload);
const getMe = () => http.get("/me");
const updateMe = (payload) => http.patch("/me", payload);

// ── Parent / children ────────────────────────────────
const listChildren = () => http.get("/parent/children");
const addChild = (payload) => http.post("/parent/children", payload);
const updateChild = (childId, payload) => http.patch(`/parent/children/${childId}`, payload);
const deleteChild = (childId) => http.del(`/parent/children/${childId}`);
const getChildLearningSummary = (childId, days = 30) =>
  http.get(`/parent/children/${childId}/learning-summary`, { params: { days } });
const getChildLearningTrend = (childId, days = 30) =>
  http.get(`/parent/children/${childId}/learning-trend`, { params: { days } });
const getChildLearningReport = (childId, period = "week") =>
  http.get(`/parent/children/${childId}/learning-report`, { params: { period } });

// ── Tasks ────────────────────────────────────────────
const listParentTasks = (childId) =>
  http.get("/parent/tasks", { params: childId ? { child_id: childId } : undefined });
const createTask = (payload) => http.post("/parent/tasks", payload);
const updateTask = (taskId, payload) => http.patch(`/parent/tasks/${taskId}`, payload);
const deleteTask = (taskId) => http.del(`/parent/tasks/${taskId}`);

// ── Rewards / Points ─────────────────────────────────
const listParentRewards = () => http.get("/parent/rewards");
const createParentReward = (payload) => http.post("/parent/rewards", payload);
const updateParentReward = (rewardId, payload) =>
  http.patch(`/parent/rewards/${rewardId}`, payload);
const deleteParentReward = (rewardId) => http.del(`/parent/rewards/${rewardId}`);
const listParentRedemptions = (status) =>
  http.get("/parent/redemptions", { params: status ? { status } : undefined });
const updateParentRedemption = (redemptionId, payload) =>
  http.patch(`/parent/redemptions/${redemptionId}`, payload);
const getParentChildPoints = (childId) =>
  http.get(`/parent/children/${childId}/points`);

module.exports = {
  http,
  formatError,
  login,
  requestRegisterCode,
  registerParent,
  forgotPassword,
  resetPassword,
  changePassword,
  getMe,
  updateMe,
  listChildren,
  addChild,
  updateChild,
  deleteChild,
  getChildLearningSummary,
  getChildLearningTrend,
  getChildLearningReport,
  listParentTasks,
  createTask,
  updateTask,
  deleteTask,
  listParentRewards,
  createParentReward,
  updateParentReward,
  deleteParentReward,
  listParentRedemptions,
  updateParentRedemption,
  getParentChildPoints,
};
