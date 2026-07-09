/**
 * 奖励发布 / 编辑页：
 *  - 选择本地图片（wx.chooseMedia）后用 wx.getFileSystemManager 读成 base64 data URL，
 *    直接随其他字段一起 POST 给后端，避免额外的文件上传接口；
 *  - 不带 id 视为新建；带 id 加载详情，支持保存 / 删除。
 */
const api = require("../../utils/api");
const { toast } = require("../../utils/format");

const IMG_MIME_BY_EXT = {
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
  gif: "image/gif",
  webp: "image/webp",
};

function readAsDataUrl(tempPath) {
  return new Promise((resolve, reject) => {
    const ext = (tempPath.split(".").pop() || "").toLowerCase();
    const mime = IMG_MIME_BY_EXT[ext] || "image/jpeg";
    wx.getFileSystemManager().readFile({
      filePath: tempPath,
      encoding: "base64",
      success: (res) => resolve(`data:${mime};base64,${res.data}`),
      fail: reject,
    });
  });
}

Page({
  data: {
    isEdit: false,
    rewardId: null,
    children: [],
    childNames: ["全部孩子"],
    childIndex: 0,
    form: {
      title: "",
      description: "",
      cost_points: 10,
      stock: -1,
      image_url: "",
      is_active: true,
    },
  },

  async onLoad(options) {
    const app = getApp();
    if (!app.globalData.token) {
      wx.reLaunch({ url: "/pages/login/login" });
      return;
    }
    const id = options.id ? Number(options.id) : null;
    this.setData({ isEdit: !!id, rewardId: id });
    await this.loadChildren();
    if (id) await this.loadDetail(id);
  },

  async loadChildren() {
    try {
      const res = await api.listChildren();
      const children = (res && res.children) || [];
      this.setData({
        children,
        childNames: ["全部孩子", ...children.map((c) => c.full_name || c.username)],
      });
    } catch (e) {
      toast(e.message || "加载孩子失败");
    }
  },

  async loadDetail(rewardId) {
    try {
      const res = await api.listParentRewards();
      const item = ((res && res.rewards) || []).find((r) => r.id === rewardId);
      if (!item) { toast("奖励不存在"); return; }
      const childIdx = item.child_user_id
        ? Math.max(1, this.data.children.findIndex((c) => c.id === item.child_user_id) + 1)
        : 0;
      this.setData({
        childIndex: childIdx >= 0 ? childIdx : 0,
        form: {
          title: item.title || "",
          description: item.description || "",
          cost_points: item.cost_points || 10,
          stock: item.stock,
          image_url: item.image_url || "",
          is_active: !!item.is_active,
        },
      });
    } catch (e) {
      toast(e.message || "加载失败");
    }
  },

  onInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`form.${field}`]: e.detail.value });
  },

  onIntInput(e) {
    const field = e.currentTarget.dataset.field;
    const v = parseInt(e.detail.value, 10);
    this.setData({ [`form.${field}`]: Number.isNaN(v) ? 0 : v });
  },

  onChildChange(e) {
    this.setData({ childIndex: Number(e.detail.value) });
  },

  toggleActive() {
    this.setData({ "form.is_active": !this.data.form.is_active });
  },

  clearImage() {
    this.setData({ "form.image_url": "" });
  },

  chooseImage() {
    wx.chooseMedia({
      count: 1,
      mediaType: ["image"],
      sizeType: ["compressed"],
      sourceType: ["album", "camera"],
      success: async (res) => {
        const file = res.tempFiles && res.tempFiles[0];
        if (!file) return;
        if (file.size > 1.5 * 1024 * 1024) {
          toast("图片偏大，建议压缩到 1.5MB 以内");
        }
        try {
          const dataUrl = await readAsDataUrl(file.tempFilePath);
          this.setData({ "form.image_url": dataUrl });
        } catch (err) {
          toast("图片读取失败");
        }
      },
    });
  },

  back() { wx.navigateBack(); },

  _buildPayload() {
    const child = this.data.childIndex > 0 ? this.data.children[this.data.childIndex - 1] : null;
    return {
      title: (this.data.form.title || "").trim(),
      description: (this.data.form.description || "").trim(),
      cost_points: Math.max(1, Number(this.data.form.cost_points) || 1),
      stock: Number.isFinite(Number(this.data.form.stock))
        ? Number(this.data.form.stock)
        : -1,
      child_user_id: child ? child.id : null,
      image_url: this.data.form.image_url || "",
      is_active: !!this.data.form.is_active,
    };
  },

  async submit() {
    const payload = this._buildPayload();
    if (!payload.title) { toast("请填写奖励名称"); return; }
    try {
      if (this.data.isEdit && this.data.rewardId) {
        await api.updateParentReward(this.data.rewardId, payload);
        toast("已保存", "success");
      } else {
        await api.createParentReward(payload);
        toast("已上架", "success");
      }
      setTimeout(() => wx.navigateBack(), 300);
    } catch (e) {
      toast(e.message || "提交失败");
    }
  },

  removeReward() {
    if (!this.data.rewardId) return;
    wx.showModal({
      title: "确认删除",
      content: "删除后不可恢复。",
      confirmColor: "#E53935",
      success: async (r) => {
        if (!r.confirm) return;
        try {
          await api.deleteParentReward(this.data.rewardId);
          toast("已删除", "success");
          setTimeout(() => wx.navigateBack(), 300);
        } catch (e) {
          toast(e.message || "删除失败");
        }
      },
    });
  },
});
