/**
 * 登录 / 家长注册 / 找回密码。
 * 登录成功后切换到首页 tab（需要是家长角色；其他角色提示拒绝）。
 */
const api = require("../../utils/api");
const { toast } = require("../../utils/format");

Page({
  data: {
    username: "",
    password: "",
    rememberMe: true,
    loggingIn: false,
    showRegister: false,
    showReset: false,
    reg: {
      username: "", password: "", full_name: "",
      verify_target: "", verify_code: "",
      email: "", phone: "",
    },
    regCodeDemo: "",
    rst: { username: "", token: "", new_password: "" },
    rstTokenDemo: "",
  },

  onShow() {
    const app = getApp();
    if (app.globalData.token && app.globalData.me && app.globalData.me.role === "parent") {
      wx.switchTab({ url: "/pages/home/home" });
    }
    try {
      const saved = wx.getStorageSync("rememberedUsername") || "";
      if (saved && !this.data.username) this.setData({ username: saved });
    } catch (_) { /* ignore */ }
  },

  onInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [field]: e.detail.value });
  },

  onRegInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`reg.${field}`]: e.detail.value });
  },

  onRstInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`rst.${field}`]: e.detail.value });
  },

  toggleRemember() {
    this.setData({ rememberMe: !this.data.rememberMe });
  },

  toggleRegister() {
    this.setData({ showRegister: !this.data.showRegister });
  },

  toggleReset() {
    this.setData({ showReset: !this.data.showReset });
  },

  async handleLogin() {
    const { username, password, rememberMe } = this.data;
    if (!username.trim() || !password) {
      toast("请输入用户名和密码");
      return;
    }
    this.setData({ loggingIn: true });
    try {
      const res = await api.login({
        username: username.trim(),
        password,
        remember_me: !!rememberMe,
      });
      if (!res || !res.token || !res.user) {
        toast("登录响应异常");
        return;
      }
      if (res.user.role !== "parent") {
        toast("本小程序仅限家长使用");
        return;
      }
      const app = getApp();
      app.saveSession(res.token, res.user);
      try {
        if (rememberMe) wx.setStorageSync("rememberedUsername", username.trim());
        else wx.removeStorageSync("rememberedUsername");
      } catch (_) { /* ignore */ }
      toast("登录成功", "success");
      setTimeout(() => wx.switchTab({ url: "/pages/home/home" }), 300);
    } catch (e) {
      toast(e.message || "登录失败");
    } finally {
      this.setData({ loggingIn: false });
    }
  },

  async requestCode() {
    const target = this.data.reg.verify_target.trim();
    if (!target) { toast("请先填写邮箱或手机号"); return; }
    try {
      const res = await api.requestRegisterCode(target);
      this.setData({ regCodeDemo: res.code || "" });
      toast(res.code ? `测试验证码：${res.code}` : "验证码已发送");
    } catch (e) {
      toast(e.message || "获取验证码失败");
    }
  },

  async submitRegister() {
    const r = this.data.reg;
    if (!r.username || !r.password || !r.verify_target || !r.verify_code) {
      toast("请完整填写必填项");
      return;
    }
    try {
      await api.registerParent({
        username: r.username.trim(),
        password: r.password,
        full_name: r.full_name.trim(),
        verify_target: r.verify_target.trim(),
        verify_code: r.verify_code.trim(),
        email: r.email.trim() || undefined,
        phone: r.phone.trim() || undefined,
      });
      toast("注册成功，请登录", "success");
      this.setData({ showRegister: false });
    } catch (e) {
      toast(e.message || "注册失败");
    }
  },

  async requestReset() {
    const u = this.data.rst.username.trim();
    if (!u) { toast("请输入用户名"); return; }
    try {
      const res = await api.forgotPassword(u);
      this.setData({ rstTokenDemo: res.token || "" });
      toast(res.token ? "已生成测试Token" : "已受理");
    } catch (e) {
      toast(e.message || "申请失败");
    }
  },

  async submitReset() {
    const r = this.data.rst;
    if (!r.username || !r.token || !r.new_password) {
      toast("请完整填写");
      return;
    }
    try {
      await api.resetPassword({
        username: r.username.trim(),
        token: r.token.trim(),
        new_password: r.new_password,
      });
      toast("密码重置成功", "success");
      this.setData({ showReset: false });
    } catch (e) {
      toast(e.message || "重置失败");
    }
  },
});
