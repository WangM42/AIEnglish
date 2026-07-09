/**
 * 修改密码：需要旧密码 + 新密码 + 确认。保存成功后返回上一页并重新登录。
 */
const api = require("../../utils/api");
const { toast } = require("../../utils/format");

Page({
  data: {
    form: { old_password: "", new_password: "", confirm: "" },
  },

  onInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`form.${field}`]: e.detail.value });
  },

  back() { wx.navigateBack(); },

  async submit() {
    const { old_password, new_password, confirm } = this.data.form;
    if (!old_password || !new_password) { toast("请完整填写"); return; }
    if (new_password.length < 6) { toast("新密码至少 6 位"); return; }
    if (new_password !== confirm) { toast("两次输入的新密码不一致"); return; }
    try {
      await api.changePassword({ old_password, new_password });
      toast("密码已更新，请重新登录", "success");
      const app = getApp();
      app.clearSession();
      setTimeout(() => wx.reLaunch({ url: "/pages/login/login" }), 800);
    } catch (e) {
      toast(e.message || "修改失败");
    }
  },
});
