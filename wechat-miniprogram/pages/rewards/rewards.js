/**
 * 家长端「奖励」Tab：
 *  - 展示已上架的奖励 & 兑换申请；
 *  - 新增 / 编辑跳到 reward-edit；
 *  - 兑换申请可直接标记为已发放或拒绝（自动退积分 + 恢复库存）。
 */
const api = require("../../utils/api");
const { formatDateTime, toast } = require("../../utils/format");

Page({
  data: {
    rewards: [],
    redemptions: [],
    filteredRedemptions: [],
    statusMap: { pending: "待处理", delivered: "已发放", rejected: "已拒绝" },
  },

  onShow() {
    const app = getApp();
    if (!app.globalData.token) {
      wx.reLaunch({ url: "/pages/login/login" });
      return;
    }
    this.loadAll();
  },

  onPullDownRefresh() {
    this.loadAll().finally(() => wx.stopPullDownRefresh());
  },

  async loadAll() {
    try {
      const [rwd, red] = await Promise.all([
        api.listParentRewards(),
        api.listParentRedemptions(),
      ]);
      const redemptions = ((red && red.redemptions) || []).map((r) => ({
        ...r,
        created_display: formatDateTime(r.created_at),
      }));
      this.setData({
        rewards: (rwd && rwd.rewards) || [],
        redemptions,
        filteredRedemptions: redemptions.filter((r) => r.status === "pending"),
      });
    } catch (e) {
      toast(e.message || "加载失败");
    }
  },

  goCreate() {
    wx.navigateTo({ url: "/pages/reward-edit/reward-edit" });
  },

  goEdit(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: `/pages/reward-edit/reward-edit?id=${id}` });
  },

  goRedemptions() {
    wx.navigateTo({ url: "/pages/redemptions/redemptions" });
  },

  async deliver(e) {
    const id = e.currentTarget.dataset.id;
    try {
      await api.updateParentRedemption(id, { status: "delivered" });
      toast("已标记为发放", "success");
      this.loadAll();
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
          this.loadAll();
        } catch (err) {
          toast(err.message || "操作失败");
        }
      },
    });
  },
});
