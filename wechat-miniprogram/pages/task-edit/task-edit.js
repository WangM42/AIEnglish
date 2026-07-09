/**
 * 发布 / 编辑任务页面：
 *  - 无 id 参数视为新建（child 默认选中第一个）；
 *  - 带 id 参数视为编辑，加载任务详情并支持更新 / 删除；
 *  - 截止日期拆分为日期 + 时间两个 picker，拼装后以 ISO 字符串下发。
 */
const api = require("../../utils/api");
const { toast } = require("../../utils/format");

const DIFF_VALUES = [1, 2, 3];
const DIFF_LABELS = ["简单", "中等", "困难"];
const REMIND_VALUES = [1, 6, 12, 24, 48];
const REMIND_LABELS = ["1小时前", "6小时前", "12小时前", "1天前", "2天前"];
const STATUS_KEYS = ["pending", "in_progress", "completed"];
const STATUS_LABELS = ["待开始", "进行中", "已完成"];

function pad(n) { return String(n).padStart(2, "0"); }

function splitDeadline(iso) {
  if (!iso) return { date: "", time: "" };
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return { date: "", time: "" };
  const date = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const time = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  return { date, time };
}

function combineDeadline(date, time) {
  if (!date) return null;
  const t = time || "00:00";
  const iso = `${date}T${t}:00`;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return iso;
}

Page({
  data: {
    isEdit: false,
    taskId: null,
    children: [],
    childNames: [],
    childIndex: 0,

    diffLabels: DIFF_LABELS,
    diffIndex: 0,
    remindLabels: REMIND_LABELS,
    remindIndex: 3,
    statusLabels: STATUS_LABELS,
    statusIndex: 0,

    form: { title: "", requirements: "" },
    deadlineDate: "",
    deadlineTime: "",
  },

  async onLoad(options) {
    const app = getApp();
    if (!app.globalData.token) {
      wx.reLaunch({ url: "/pages/login/login" });
      return;
    }
    const taskId = options.id ? Number(options.id) : null;
    this.setData({ isEdit: !!taskId, taskId });
    await this.loadChildren();
    if (taskId) await this.loadTask(taskId);
  },

  async loadChildren() {
    try {
      const res = await api.listChildren();
      const children = (res && res.children) || [];
      this.setData({
        children,
        childNames: children.map((c) => c.full_name || c.username),
      });
    } catch (e) {
      toast(e.message || "加载孩子失败");
    }
  },

  async loadTask(taskId) {
    try {
      const res = await api.listParentTasks();
      const tasks = (res && res.tasks) || [];
      const task = tasks.find((t) => t.id === taskId);
      if (!task) { toast("任务不存在"); return; }
      const childIdx = Math.max(0, this.data.children.findIndex((c) => c.id === task.child_id));
      const { date, time } = splitDeadline(task.deadline);
      const diffIndex = Math.max(0, DIFF_VALUES.indexOf(task.difficulty));
      const statusIndex = Math.max(0, STATUS_KEYS.indexOf(task.status));
      const remindIndex = Math.max(0, REMIND_VALUES.indexOf(task.remind_before_hours || 24));
      this.setData({
        form: {
          title: task.title || "",
          requirements: task.requirements || "",
        },
        childIndex: childIdx,
        diffIndex,
        statusIndex,
        remindIndex,
        deadlineDate: date,
        deadlineTime: time,
      });
    } catch (e) {
      toast(e.message || "加载任务失败");
    }
  },

  onFormInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`form.${field}`]: e.detail.value });
  },
  onChildChange(e) { this.setData({ childIndex: Number(e.detail.value) }); },
  onDiffChange(e) { this.setData({ diffIndex: Number(e.detail.value) }); },
  onRemindChange(e) { this.setData({ remindIndex: Number(e.detail.value) }); },
  onStatusChange(e) { this.setData({ statusIndex: Number(e.detail.value) }); },
  onDeadlineDate(e) { this.setData({ deadlineDate: e.detail.value }); },
  onDeadlineTime(e) { this.setData({ deadlineTime: e.detail.value }); },

  back() { wx.navigateBack(); },

  async submit() {
    const { isEdit, taskId, form, children, childIndex } = this.data;
    if (!children.length) { toast("请先添加孩子"); return; }
    const child = children[childIndex];
    if (!child) { toast("请选择孩子"); return; }
    if (!form.title.trim()) { toast("请输入任务名称"); return; }

    const payload = {
      title: form.title.trim(),
      requirements: (form.requirements || "").trim(),
      difficulty: DIFF_VALUES[this.data.diffIndex] || 1,
      deadline: combineDeadline(this.data.deadlineDate, this.data.deadlineTime),
    };

    try {
      if (isEdit && taskId) {
        payload.status = STATUS_KEYS[this.data.statusIndex] || "pending";
        await api.updateTask(taskId, payload);
        toast("已保存", "success");
      } else {
        payload.child_id = child.id;
        payload.remind_before_hours = REMIND_VALUES[this.data.remindIndex] || 24;
        await api.createTask(payload);
        toast("发布成功", "success");
      }
      setTimeout(() => wx.navigateBack(), 300);
    } catch (e) {
      toast(e.message || "提交失败");
    }
  },

  removeTask() {
    const { taskId } = this.data;
    if (!taskId) return;
    wx.showModal({
      title: "确认删除",
      content: "删除后不可恢复，确定继续吗？",
      confirmColor: "#E53935",
      success: async (r) => {
        if (!r.confirm) return;
        try {
          await api.deleteTask(taskId);
          toast("已删除", "success");
          setTimeout(() => wx.navigateBack(), 300);
        } catch (e) {
          toast(e.message || "删除失败");
        }
      },
    });
  },
});
