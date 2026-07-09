/**
 * 个人资料 tab：显示当前家长账号信息，并允许修改姓名 / 邮箱 / 手机号、改密码、退出登录。
 */
const api = require("../../utils/api");
const { toast } = require("../../utils/format");

Page({
  data: {
    me: {},
    form: { full_name: "", email: "", phone: "" },
    roleText: "",
    apiBase: "",
  },

  onShow() {
    const app = getApp();
    if (!app.globalData.token) {
      wx.reLaunch({ url: "/pages/login/login" });
      return;
    }
    this.setData({ apiBase: app.globalData.apiBase || "" });
    this.loadMe();
  },

  async loadMe() {
    try {
      const me = await api.getMe();
      const roleMap = { parent: "家长", child: "孩子", admin: "管理员" };
      this.setData({
        me,
        roleText: roleMap[me.role] || me.role || "-",
        form: {
          full_name: me.full_name || "",
          email: me.email || "",
          phone: me.phone || "",
        },
      });
      const app = getApp();
      app.saveSession(app.globalData.token, me);
    } catch (e) {
      toast(e.message || "加载失败");
    }
  },

  onInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`form.${field}`]: e.detail.value });
  },

  async saveProfile() {
    try {
      const res = await api.updateMe({
        full_name: (this.data.form.full_name || "").trim(),
        email: (this.data.form.email || "").trim() || null,
        phone: (this.data.form.phone || "").trim() || null,
      });
      toast("已保存", "success");
      const app = getApp();
      app.saveSession(app.globalData.token, res);
      this.setData({ me: res });
    } catch (e) {
      toast(e.message || "保存失败");
    }
  },

  goChangePassword() {
    wx.navigateTo({ url: "/pages/change-password/change-password" });
  },

  logout() {
    wx.showModal({
      title: "退出登录",
      content: "确认退出当前账号？",
      success: (r) => {
        if (!r.confirm) return;
        const app = getApp();
        app.clearSession();
        wx.reLaunch({ url: "/pages/login/login" });
      },
    });
  },
});
