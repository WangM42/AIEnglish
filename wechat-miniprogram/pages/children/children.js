/**
 * 家长端「孩子」tab：
 *  - 添加新孩子（后端默认生成账号，密码由后端策略决定）；
 *  - 查看、启停、删除已有孩子；
 *  - 进入详情页可编辑英语水平 / 难度 / 时长上限并查看学习数据。
 */
const api = require("../../utils/api");
const { toast } = require("../../utils/format");

Page({
  data: {
    form: { username: "", full_name: "" },
    children: [],
  },

  onShow() {
    const app = getApp();
    if (!app.globalData.token) {
      wx.reLaunch({ url: "/pages/login/login" });
      return;
    }
    this.refresh();
  },

  onPullDownRefresh() {
    this.refresh().finally(() => wx.stopPullDownRefresh());
  },

  onInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`form.${field}`]: e.detail.value });
  },

  resetForm() {
    this.setData({ form: { username: "", full_name: "" } });
  },

  async submitAdd() {
    const { username, full_name } = this.data.form;
    if (!username.trim()) { toast("请输入用户名"); return; }
    try {
      await api.addChild({
        username: username.trim(),
        full_name: full_name.trim() || undefined,
      });
      toast("添加成功", "success");
      this.resetForm();
      this.refresh();
    } catch (e) {
      toast(e.message || "添加失败");
    }
  },

  async refresh() {
    try {
      const res = await api.listChildren();
      this.setData({ children: (res && res.children) || [] });
    } catch (e) {
      toast(e.message || "加载失败");
    }
  },

  openDetail(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: `/pages/child-detail/child-detail?id=${id}` });
  },

  async toggleActive(e) {
    const id = Number(e.currentTarget.dataset.id);
    // 不依赖 dataset 里的 active（部分基础库会把布尔型序列化成字符串），
    // 直接从当前数据里读取真实的 is_active，避免 !"false" === false 的坑。
    const current = (this.data.children || []).find((c) => c.id === id);
    if (!current) {
      toast("找不到该孩子");
      return;
    }
    const nextActive = !current.is_active;
    try {
      await api.updateChild(id, { is_active: nextActive });
      toast(nextActive ? "已启用" : "已禁用", "success");
      this.refresh();
    } catch (err) {
      toast(err.message || "操作失败");
    }
  },

  removeChild(e) {
    const id = e.currentTarget.dataset.id;
    wx.showModal({
      title: "确认删除",
      content: "删除后该孩子的所有学习记录与任务也会一并删除，确认继续？",
      confirmColor: "#E53935",
      success: async (r) => {
        if (!r.confirm) return;
        try {
          await api.deleteChild(id);
          toast("已删除", "success");
          this.refresh();
        } catch (err) {
          toast(err.message || "删除失败");
        }
      },
    });
  },
});
