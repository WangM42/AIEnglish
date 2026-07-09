/**
 * 任务列表 tab：
 *  - 按孩子、状态筛选；
 *  - 点击某条任务进入编辑页；
 *  - 右上角可发布新任务。
 */
const api = require("../../utils/api");
const { formatDateTime, toast } = require("../../utils/format");

const STATUS_KEYS = ["all", "pending", "in_progress", "completed"];
const STATUS_LABELS = ["全部状态", "待开始", "进行中", "已完成"];

Page({
  data: {
    children: [],
    childNames: ["全部孩子"],
    childFilterIndex: 0,
    statusLabels: STATUS_LABELS,
    statusFilterIndex: 0,

    tasks: [],
    filteredTasks: [],

    statusTextMap: { pending: "待开始", in_progress: "进行中", completed: "已完成" },
    diffMap: { 1: "简单", 2: "中等", 3: "困难" },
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
      const [childRes, taskRes] = await Promise.all([
        api.listChildren(),
        api.listParentTasks(),
      ]);
      const children = (childRes && childRes.children) || [];
      const childNames = ["全部孩子", ...children.map((c) => c.full_name || c.username)];
      const tasks = ((taskRes && taskRes.tasks) || []).map((t) => ({
        ...t,
        deadline_display: formatDateTime(t.deadline),
        created_display: formatDateTime(t.created_at),
      }));
      this.setData({ children, childNames, tasks });
      this.applyFilter();
    } catch (e) {
      toast(e.message || "加载失败");
    }
  },

  onChildFilter(e) {
    this.setData({ childFilterIndex: Number(e.detail.value) }, () => this.applyFilter());
  },

  onStatusFilter(e) {
    this.setData({ statusFilterIndex: Number(e.detail.value) }, () => this.applyFilter());
  },

  applyFilter() {
    const { tasks, children, childFilterIndex, statusFilterIndex } = this.data;
    let result = tasks;
    if (childFilterIndex > 0) {
      const c = children[childFilterIndex - 1];
      if (c) result = result.filter((t) => t.child_id === c.id);
    }
    const status = STATUS_KEYS[statusFilterIndex];
    if (status && status !== "all") {
      result = result.filter((t) => t.status === status);
    }
    this.setData({ filteredTasks: result });
  },

  goCreate() {
    wx.navigateTo({ url: "/pages/task-edit/task-edit" });
  },

  goEdit(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: `/pages/task-edit/task-edit?id=${id}` });
  },
});
