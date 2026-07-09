/**
 * 家长首页：Dashboard
 *  - 孩子概览：直接跳转到孩子详情；
 *  - 最近任务：最多展示 5 条最近创建的任务，点击跳到编辑页。
 */
const api = require("../../utils/api");
const { formatDateTime, toast } = require("../../utils/format");

Page({
  data: {
    me: {},
    children: [],
    recentTasks: [],
    statusText: { pending: "待开始", in_progress: "进行中", completed: "已完成" },
  },

  onShow() {
    const app = getApp();
    if (!app.globalData.token) {
      wx.reLaunch({ url: "/pages/login/login" });
      return;
    }
    this.setData({ me: app.globalData.me || {} });
    this.loadAll();
  },

  onPullDownRefresh() {
    this.loadAll().finally(() => wx.stopPullDownRefresh());
  },

  goChild(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: `/pages/child-detail/child-detail?id=${id}` });
  },

  goTask(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: `/pages/task-edit/task-edit?id=${id}` });
  },

  async loadAll() {
    try {
      const [childRes, taskRes] = await Promise.all([
        api.listChildren(),
        api.listParentTasks(),
      ]);
      const children = (childRes && childRes.children) || [];
      const tasks = ((taskRes && taskRes.tasks) || []).slice(0, 5).map((t) => ({
        ...t,
        deadline_display: formatDateTime(t.deadline),
      }));
      this.setData({ children, recentTasks: tasks });
    } catch (e) {
      toast(e.message || "加载失败");
    }
  },
});
