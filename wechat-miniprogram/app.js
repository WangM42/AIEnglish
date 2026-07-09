/**
 * 小程序全局入口：
 *  - 启动时从本地缓存恢复 token / 用户信息。
 *  - 提供 globalData 供各页面读取当前登录态与 API 基址。
 *
 * 后端基址可在 `utils/config.js` 中集中修改（或根据环境切换）。
 */
const { API_BASE_URL } = require("./utils/config");

App({
  globalData: {
    apiBase: API_BASE_URL,
    token: "",
    me: null,
  },

  onLaunch() {
    try {
      const token = wx.getStorageSync("token") || "";
      const me = wx.getStorageSync("me") || null;
      this.globalData.token = token;
      this.globalData.me = me;
    } catch (_) {
      // 忽略存储读取错误
    }
  },

  saveSession(token, me) {
    this.globalData.token = token || "";
    this.globalData.me = me || null;
    try {
      wx.setStorageSync("token", this.globalData.token);
      wx.setStorageSync("me", this.globalData.me);
    } catch (_) {
      // ignore
    }
  },

  clearSession() {
    this.globalData.token = "";
    this.globalData.me = null;
    try {
      wx.removeStorageSync("token");
      wx.removeStorageSync("me");
    } catch (_) {
      // ignore
    }
  },
});
