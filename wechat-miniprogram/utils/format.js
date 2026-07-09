/**
 * 常用的文案与时间格式化工具，供多页面复用。
 */
const EMOTION_LABELS = {
  happy: "开心", sad: "难过", angry: "生气", neutral: "平静",
  surprised: "惊讶", fearful: "害怕", disgusted: "厌恶",
};

const STATUS_LABELS = {
  pending: "待开始",
  in_progress: "进行中",
  completed: "已完成",
};

const DIFF_LABELS = { 1: "简单", 2: "中等", 3: "困难" };

function pad(n) { return String(n).padStart(2, "0"); }

function formatDateTime(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function emotionLabel(key) {
  return EMOTION_LABELS[key] || key || "-";
}

function statusLabel(key) {
  return STATUS_LABELS[key] || key;
}

function diffLabel(value) {
  return DIFF_LABELS[value] || value;
}

function toast(title, icon = "none") {
  wx.showToast({ title, icon, duration: 2000 });
}

function trendText(t) {
  if (t === "improving") return "上升";
  if (t === "declining") return "下降";
  if (t === "stable") return "稳定";
  return "暂无数据";
}

module.exports = {
  formatDateTime,
  emotionLabel,
  statusLabel,
  diffLabel,
  toast,
  trendText,
};
