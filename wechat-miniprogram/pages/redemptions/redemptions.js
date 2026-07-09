/**
 * 兑换记录列表页：按状态筛选 + 对待处理条目执行「已发放」/「拒绝」。
 */
const api = require("../../utils/api");
const { formatDateTime, toast } = require("../../utils/format");

const STATUS_KEYS = ["", "pending", "delivered", "rejected"];
const STATUS_LABELS = ["全部", "待处理", "已发放", "已拒绝"];

Page({
  data: {
    statusIndex: 0,
    statusLabels: STATUS_LABELS,
    statusMap: { pending: "待处理", delivered: "已发放", rejected: "已拒绝" },
    items: [],
  },

  onShow() {
    const app = getApp();
    if (!app.globalData.token) {
      wx.reLaunch({ url: "/pages/login/login" });
      return;
    }
    this.load();
  },

  onPullDownRefresh() {
    this.load().finally(() => wx.stopPullDownRefresh());
  },

  onStatusChange(e) {
    this.setData({ statusIndex: Number(e.detail.value) }, () => this.load());
  },

  async load() {
    try {
      const status = STATUS_KEYS[this.data.statusIndex];
      const res = await api.listParentRedemptions(status || undefined);
      const items = ((res && res.redemptions) || []).map((r) => ({
        ...r,
        created_display: formatDateTime(r.created_at),
      }));
      this.setData({ items });
    } catch (e) {
      toast(e.message || "加载失败");
    }
  },

  async deliver(e) {
    const id = e.currentTarget.dataset.id;
    try {
      await api.updateParentRedemption(id, { status: "delivered" });
      toast("已标记为发放", "success");
      this.load();
    } catch (err) {
      toast(err.message || "操作失败");
    }
  },

  reject(e) {
    const id = e.currentTarget.dataset.id;
    wx.showModal({
      title: "确认拒绝？",
      content: "拒绝后会退回孩子积分并恢复库存。",
      confirmColor: "#E53935",
      success: async (r) => {
        if (!r.confirm) return;
        try {
          await api.updateParentRedemption(id, { status: "rejected" });
          toast("已拒绝并退还积分", "success");
          this.load();
        } catch (err) {
          toast(err.message || "操作失败");
        }
      },
    });
  },
});
