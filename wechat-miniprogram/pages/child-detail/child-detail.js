/**
 * 孩子详情：编辑英语水平 / 难度 / 时长上限；查看学习汇总、趋势、报告。
 * （小程序环境下不支持 Excel 下载，所以没提供导出按钮。）
 */
const api = require("../../utils/api");
const { emotionLabel, trendText, toast } = require("../../utils/format");

const LEVEL_KEYS = ["beginner", "intermediate", "advanced"];
const LEVEL_LABELS = ["初级", "中级", "高级"];
const TIER_VALUES = [1, 2, 3];
const TIER_LABELS = ["初（简单）", "中", "高（挑战）"];
const DAYS_OPTIONS = [7, 30, 90, 365];
const PERIOD_KEYS = ["day", "week", "month"];
const PERIOD_LABELS = ["日报", "周报", "月报"];

Page({
  data: {
    childId: null,
    child: null,

    levelLabels: LEVEL_LABELS,
    tierLabels: TIER_LABELS,
    daysLabels: DAYS_OPTIONS.map((d) => `近${d}天`),
    daysOptions: DAYS_OPTIONS,
    periodLabels: PERIOD_LABELS,

    levelIndex: 0,
    tierIndex: 0,
    dailyInput: "",
    weeklyInput: "",
    daysIndex: 1,
    periodIndex: 1,

    summary: null,
    report: null,
    trend: null,
    pointsBalance: 0,
    pointsTransactions: [],

    errorWords: [],
    emotionList: [],
    trendRows: [],
    progressTrendText: "",
  },

  onLoad(options) {
    const id = Number(options.id);
    if (!id) {
      toast("缺少孩子 ID");
      setTimeout(() => wx.navigateBack(), 500);
      return;
    }
    this.setData({ childId: id });
    this.loadAll();
  },

  async loadAll() {
    try {
      const childRes = await api.listChildren();
      const child = ((childRes && childRes.children) || []).find(
        (c) => c.id === this.data.childId,
      );
      if (!child) {
        toast("找不到该孩子");
        setTimeout(() => wx.navigateBack(), 500);
        return;
      }
      const L = child.learning || {};
      const levelIndex = Math.max(0, LEVEL_KEYS.indexOf(L.english_level || "beginner"));
      const tierIndex = Math.max(0, TIER_VALUES.indexOf(Number(L.difficulty_tier) || 1));
      this.setData({
        child,
        levelIndex,
        tierIndex,
        dailyInput: L.max_daily_minutes ? String(L.max_daily_minutes) : "",
        weeklyInput: L.max_weekly_minutes ? String(L.max_weekly_minutes) : "",
      });
      wx.setNavigationBarTitle({ title: child.full_name || child.username || "孩子详情" });

      await Promise.all([
        this.loadSummary(),
        this.loadReport(),
        this.loadTrend(),
        this.loadPoints(),
      ]);
    } catch (e) {
      toast(e.message || "加载失败");
    }
  },

  async loadPoints() {
    try {
      const res = await api.getParentChildPoints(this.data.childId);
      this.setData({
        pointsBalance: res.balance || 0,
        pointsTransactions: (res.transactions || []).slice(0, 10),
      });
    } catch (e) {
      /* silent */
    }
  },

  async loadSummary() {
    try {
      const days = DAYS_OPTIONS[this.data.daysIndex];
      const s = await api.getChildLearningSummary(this.data.childId, days);
      const errorWords = (s.top_error_words || []).map((it) => ({
        word: it[0],
        count: it[1],
      }));
      const emotionList = Object.keys(s.emotion_distribution || {}).map((k) => ({
        key: k,
        label: emotionLabel(k),
        count: s.emotion_distribution[k],
      }));
      this.setData({ summary: s, errorWords, emotionList });
    } catch (e) {
      toast(e.message || "汇总加载失败");
    }
  },

  async loadReport() {
    try {
      const period = PERIOD_KEYS[this.data.periodIndex];
      const r = await api.getChildLearningReport(this.data.childId, period);
      this.setData({
        report: {
          ...r,
          weaknesses: r.weaknesses || [],
          suggestions: r.suggestions || [],
        },
        progressTrendText: trendText(r.progress && r.progress.score_trend),
      });
    } catch (e) {
      toast(e.message || "报告加载失败");
    }
  },

  async loadTrend() {
    try {
      const days = DAYS_OPTIONS[this.data.daysIndex];
      const t = await api.getChildLearningTrend(this.data.childId, days);
      const dates = t.dates || [];
      const durations = t.duration_minutes || [];
      const turns = t.dialogue_turns || [];
      const scores = t.pronunciation_scores || [];
      const maxDuration = Math.max(1, ...durations);
      const rows = dates.map((date, i) => ({
        date,
        duration: Math.round(durations[i] || 0),
        turns: turns[i] || 0,
        score: scores[i] === null || scores[i] === undefined ? null : Math.round(scores[i]),
        durationPct: Math.round(((durations[i] || 0) / maxDuration) * 100),
      }));
      this.setData({ trend: t, trendRows: rows });
    } catch (e) {
      toast(e.message || "趋势加载失败");
    }
  },

  onLevelChange(e) { this.setData({ levelIndex: Number(e.detail.value) }); },
  onTierChange(e) { this.setData({ tierIndex: Number(e.detail.value) }); },
  onDailyInput(e) { this.setData({ dailyInput: e.detail.value }); },
  onWeeklyInput(e) { this.setData({ weeklyInput: e.detail.value }); },

  onDaysChange(e) {
    this.setData({ daysIndex: Number(e.detail.value) });
    this.loadSummary();
    this.loadTrend();
  },

  onPeriodChange(e) {
    this.setData({ periodIndex: Number(e.detail.value) });
    this.loadReport();
  },

  async saveLearning() {
    const payload = {
      english_level: LEVEL_KEYS[this.data.levelIndex] || "beginner",
      difficulty_tier: TIER_VALUES[this.data.tierIndex] || 1,
      max_daily_minutes: this.data.dailyInput ? Number(this.data.dailyInput) || null : null,
      max_weekly_minutes: this.data.weeklyInput ? Number(this.data.weeklyInput) || null : null,
    };
    try {
      await api.updateChild(this.data.childId, payload);
      toast("已保存", "success");
      this.loadAll();
    } catch (e) {
      toast(e.message || "保存失败");
    }
  },
});
