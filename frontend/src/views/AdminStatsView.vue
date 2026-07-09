<template>
  <section class="panel stats-page">
    <h2>系统学习统计</h2>

    <div class="stats-toolbar">
      <select v-model.number="statsDays" @change="loadStats">
        <option :value="7">近7天</option>
        <option :value="30">近30天</option>
        <option :value="90">近90天</option>
        <option :value="365">近1年</option>
      </select>
      <button type="button" class="btn-export" @click="doExport">导出Excel</button>
    </div>

    <!-- 摘要卡片 -->
    <div v-if="stats" class="learning-summary-grid">
      <div class="summary-card"><span class="summary-value">{{ stats.total_children }}</span><span class="summary-label">注册儿童</span></div>
      <div class="summary-card"><span class="summary-value">{{ stats.active_today }}</span><span class="summary-label">今日活跃</span></div>
      <div class="summary-card"><span class="summary-value">{{ stats.total_sessions }}</span><span class="summary-label">总会话数</span></div>
      <div class="summary-card"><span class="summary-value">{{ stats.completed_sessions }}</span><span class="summary-label">完成会话</span></div>
      <div class="summary-card"><span class="summary-value">{{ stats.total_duration_display }}</span><span class="summary-label">总学习时长</span></div>
      <div class="summary-card"><span class="summary-value">{{ stats.total_dialogue_turns }}</span><span class="summary-label">总对话轮次</span></div>
      <div class="summary-card"><span class="summary-value">{{ stats.avg_pronunciation_score ?? '-' }}</span><span class="summary-label">平均发音分</span></div>
      <div class="summary-card"><span class="summary-value">{{ stats.total_pronunciation_attempts }}</span><span class="summary-label">总纠音次数</span></div>
    </div>

    <!-- 趋势图表 -->
    <div v-if="stats && stats.trend_dates?.length" class="chart-section">
      <h3>每日活跃用户</h3>
      <div class="chart-wrap"><Bar :data="activeChart" :options="chartOpts" /></div>
      <h3>每日会话数</h3>
      <div class="chart-wrap"><Line :data="sessionChart" :options="chartOpts" /></div>
    </div>

    <!-- 场景分布 -->
    <div v-if="stats && Object.keys(stats.scene_distribution || {}).length" class="chart-section">
      <h3>场景分布</h3>
      <div class="chart-wrap chart-wrap-pie"><Pie :data="sceneChart" :options="pieOpts" /></div>
    </div>

    <!-- 情绪分布 -->
    <div v-if="stats && Object.keys(stats.emotion_distribution || {}).length" class="chart-section">
      <h3>情绪分布</h3>
      <div class="chart-wrap chart-wrap-pie"><Pie :data="emotionChart" :options="pieOpts" /></div>
    </div>

    <!-- 高频错误词 -->
    <div v-if="stats?.top_error_words?.length" class="stats-extra">
      <strong>高频错误词：</strong>
      <span v-for="(item, i) in stats.top_error_words" :key="i" class="pron-error-tag">{{ item[0] }} ({{ item[1] }}次)</span>
    </div>

    <p v-if="msg" class="form-msg">{{ msg }}</p>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import { Line, Bar, Pie } from "vue-chartjs";
import {
  Chart as ChartJS,
  CategoryScale, LinearScale, PointElement, LineElement,
  BarElement, ArcElement, Title, Tooltip, Legend, Filler,
} from "chart.js";
import { getAdminSystemStats, downloadAdminExport, formatApiError } from "../api";
import { sceneLabel, emotionLabel } from "../utils/labels";

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, ArcElement, Title, Tooltip, Legend, Filler);

const statsDays = ref(30);
const stats = ref(null);
const msg = ref("");

const PIE_COLORS = ["#FFC107", "#42A5F5", "#66BB6A", "#EF5350", "#AB47BC", "#26A69A", "#FF7043", "#78909C"];

const chartOpts = { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } };
const pieOpts = { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "right" } } };

const activeChart = computed(() => ({
  labels: stats.value?.trend_dates || [],
  datasets: [{ label: "活跃用户", data: stats.value?.trend_daily_active || [], backgroundColor: "#FFC107" }],
}));
const sessionChart = computed(() => ({
  labels: stats.value?.trend_dates || [],
  datasets: [{ label: "会话数", data: stats.value?.trend_daily_sessions || [], borderColor: "#42A5F5", backgroundColor: "rgba(66,165,245,0.15)", fill: true, tension: 0.3 }],
}));
const sceneChart = computed(() => {
  const d = stats.value?.scene_distribution || {};
  const keys = Object.keys(d);
  return { labels: keys.map(k => sceneLabel(k)), datasets: [{ data: keys.map(k => d[k]), backgroundColor: PIE_COLORS.slice(0, keys.length) }] };
});
const emotionChart = computed(() => {
  const d = stats.value?.emotion_distribution || {};
  const keys = Object.keys(d);
  return { labels: keys.map(k => emotionLabel(k)), datasets: [{ data: keys.map(k => d[k]), backgroundColor: PIE_COLORS.slice(0, keys.length) }] };
});

async function doExport() {
  try { await downloadAdminExport(statsDays.value); } catch (e) { msg.value = formatApiError(e); }
}

async function loadStats() {
  msg.value = "";
  try {
    stats.value = await getAdminSystemStats(statsDays.value);
  } catch (e) { msg.value = formatApiError(e); }
}

onMounted(() => { loadStats(); });
</script>
