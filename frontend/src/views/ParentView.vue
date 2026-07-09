<template>
  <section class="panel">
    <h2>儿童管理</h2>
    <div class="row"><label>儿童用户名</label><input v-model="childForm.username" /></div>
    <div class="row"><label>儿童姓名</label><input v-model="childForm.full_name" /></div>
    <div class="controls"><button type="button" @click="createChild">添加儿童账号</button></div>
    <button type="button" @click="loadChildren">刷新儿童列表</button>
    <div class="user-list">
      <div class="user-item" v-for="(child, idx) in children" :key="child.id">
        <div class="user-item-row">
          <div>
            <strong>{{ idx + 1 }} {{ child.username }}</strong>
            <p>
              {{ child.full_name || "-" }} / 儿童 /
              <span :class="child.is_active ? 'badge-active' : 'badge-disabled'">{{ child.is_active ? "启用" : "禁用" }}</span>
            </p>
          </div>
          <div class="controls user-item-actions">
            <button type="button" @click="openEdit(child)">编辑</button>
            <button type="button" @click="loadLearningSummary(child)">学习数据</button>
            <button type="button" @click="openTrend(child)">趋势图表</button>
            <button type="button" @click="openReport(child)">学习报告</button>
            <button type="button" @click="toggleChild(child)">{{ child.is_active ? "禁用" : "启用" }}</button>
            <button type="button" @click="removeChild(child.id)">删除</button>
          </div>
        </div>

        <!-- 学习数据面板 -->
        <div v-if="summaryChildId === child.id && learningSummary" class="child-edit-panel learning-data-panel">
          <h4 style="margin:0 0 10px">{{ child.full_name || child.username }} — 近 {{ summaryDays }} 天学习数据</h4>
          <div class="learning-summary-grid">
            <div class="summary-card"><span class="summary-value">{{ learningSummary.total_duration_display }}</span><span class="summary-label">学习时长</span></div>
            <div class="summary-card"><span class="summary-value">{{ learningSummary.total_sessions }}</span><span class="summary-label">对话次数</span></div>
            <div class="summary-card"><span class="summary-value">{{ learningSummary.completed_sessions }}</span><span class="summary-label">完成会话</span></div>
            <div class="summary-card"><span class="summary-value">{{ learningSummary.total_dialogue_turns }}</span><span class="summary-label">总对话轮次</span></div>
            <div class="summary-card"><span class="summary-value">{{ learningSummary.avg_pronunciation_score ?? '-' }}</span><span class="summary-label">平均发音分</span></div>
            <div class="summary-card"><span class="summary-value">{{ learningSummary.total_pronunciation_attempts }}</span><span class="summary-label">纠音次数</span></div>
          </div>
          <div v-if="learningSummary.top_error_words?.length" style="margin-top:12px">
            <strong>高频错误词：</strong>
            <span v-for="(item, i) in learningSummary.top_error_words" :key="i" class="pron-error-tag">{{ item[0] }} ({{ item[1] }}次)</span>
          </div>
          <div v-if="Object.keys(learningSummary.emotion_distribution || {}).length" style="margin-top:8px">
            <strong>情绪分布：</strong>
            <span v-for="(cnt, emo) in learningSummary.emotion_distribution" :key="emo" class="pron-error-tag">{{ emotionLabel(emo) }} ({{ cnt }}次)</span>
          </div>
          <div v-if="child.learning?.max_daily_minutes || child.learning?.max_weekly_minutes" style="margin-top:10px;font-size:0.9rem;color:#57534E">
            <strong>学习时长上限：</strong>
            <span v-if="child.learning.max_daily_minutes">每日 {{ child.learning.max_daily_minutes }} 分钟</span>
            <span v-if="child.learning.max_daily_minutes && child.learning.max_weekly_minutes">；</span>
            <span v-if="child.learning.max_weekly_minutes">每周 {{ child.learning.max_weekly_minutes }} 分钟</span>
          </div>
          <div class="controls" style="margin-top:10px">
            <select v-model.number="summaryDays" @change="loadLearningSummary(child)">
              <option :value="7">近7天</option><option :value="30">近30天</option><option :value="90">近90天</option><option :value="365">近1年</option>
            </select>
            <button type="button" class="btn-export" @click="doExport(child)">导出Excel</button>
            <button type="button" class="btn-muted" @click="summaryChildId = null">关闭</button>
          </div>
        </div>

        <!-- 趋势图表面板 -->
        <div v-if="trendChildId === child.id && trendData" class="child-edit-panel learning-data-panel">
          <h4 style="margin:0 0 10px">{{ child.full_name || child.username }} — 近 {{ trendDays }} 天趋势</h4>
          <div class="controls" style="margin-bottom:10px">
            <select v-model.number="trendDays" @change="openTrend(child)">
              <option :value="7">近7天</option><option :value="30">近30天</option><option :value="90">近90天</option><option :value="365">近1年</option>
            </select>
          </div>
          <h5>学习时长（分钟）</h5>
          <div class="chart-wrap"><Line :data="trendDurationChart" :options="chartOpts" /></div>
          <h5>对话轮次</h5>
          <div class="chart-wrap"><Bar :data="trendTurnsChart" :options="chartOpts" /></div>
          <h5>发音得分</h5>
          <div class="chart-wrap"><Line :data="trendScoreChart" :options="chartOpts" /></div>
          <div class="controls" style="margin-top:10px">
            <button type="button" class="btn-muted" @click="trendChildId = null">关闭</button>
          </div>
        </div>

        <!-- 学习报告面板 -->
        <div v-if="reportChildId === child.id && reportData" class="child-edit-panel learning-data-panel">
          <h4 style="margin:0 0 10px">
            {{ child.full_name || child.username }} — 学习报告
            <select v-model="reportPeriod" @change="openReport(child)" class="report-period-select">
              <option value="day">日报</option><option value="week">周报</option><option value="month">月报</option>
            </select>
          </h4>
          <p class="report-label">{{ reportData.label }}</p>
          <div class="learning-summary-grid">
            <div class="summary-card"><span class="summary-value">{{ reportData.summary.total_duration_display }}</span><span class="summary-label">学习时长</span></div>
            <div class="summary-card"><span class="summary-value">{{ reportData.summary.total_sessions }}</span><span class="summary-label">对话次数</span></div>
            <div class="summary-card"><span class="summary-value">{{ reportData.summary.avg_pronunciation_score ?? '-' }}</span><span class="summary-label">发音分</span></div>
          </div>
          <div v-if="reportData.progress" class="report-progress">
            <h5>进步情况</h5>
            <p>发音趋势：<span :class="trendClass(reportData.progress.score_trend)">{{ trendText(reportData.progress.score_trend) }}</span>
              <span v-if="reportData.progress.score_change">({{ reportData.progress.score_change > 0 ? '+' : '' }}{{ reportData.progress.score_change }}分)</span>
            </p>
            <p>时长变化：{{ reportData.progress.duration_change_pct > 0 ? '+' : '' }}{{ reportData.progress.duration_change_pct }}%</p>
          </div>
          <div v-if="reportData.weaknesses?.length" class="report-weak">
            <h5>薄弱点</h5>
            <span v-for="w in reportData.weaknesses" :key="w" class="pron-error-tag">{{ w }}</span>
          </div>
          <div v-if="reportData.suggestions?.length" class="report-suggestions">
            <h5>改进建议</h5>
            <ul><li v-for="(s, i) in reportData.suggestions" :key="i">{{ s }}</li></ul>
          </div>
          <div class="controls" style="margin-top:10px">
            <button type="button" class="btn-muted" @click="reportChildId = null">关闭</button>
          </div>
        </div>

        <!-- 编辑面板 -->
        <div v-if="editingChildId === child.id" class="child-edit-panel">
          <div class="row tight"><label>英语水平</label>
            <select v-model="editForm.english_level">
              <option value="beginner">初级</option><option value="intermediate">中级</option><option value="advanced">高级</option>
            </select>
          </div>
          <div class="row tight"><label>难度档位</label>
            <select v-model.number="editForm.difficulty_tier">
              <option :value="1">初（简单）</option><option :value="2">中</option><option :value="3">高（挑战）</option>
            </select>
          </div>
          <div class="row tight"><label>每日最大学习（分钟）</label>
            <input type="number" v-model.number="editForm.max_daily_minutes" min="0" placeholder="不限制留空" />
          </div>
          <div class="row tight"><label>每周最大学习（分钟）</label>
            <input type="number" v-model.number="editForm.max_weekly_minutes" min="0" placeholder="不限制留空" />
          </div>
          <p class="tip" style="margin:4px 0 8px;font-size:0.82rem">填 0 或留空表示不限制</p>
          <div class="controls">
            <button type="button" @click="confirmEdit(child)">保存</button>
            <button type="button" class="btn-muted" @click="cancelEdit">取消</button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { Line, Bar } from "vue-chartjs";
import {
  Chart as ChartJS,
  CategoryScale, LinearScale, PointElement, LineElement,
  BarElement, Title, Tooltip, Legend, Filler,
} from "chart.js";
import {
  formatApiError, getParentChildLearningSummary, getParentChildLearningTrend,
  getParentChildLearningReport, downloadParentChildExport, setToken, updateChild,
} from "../api";
import { useAppState } from "../composables/useAppState";
import { emotionLabel } from "../utils/labels";

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, Title, Tooltip, Legend, Filler);

const { children, childForm, createChild, loadChildren, message, token, toggleChild, removeChild } = useAppState();

const editingChildId = ref(null);
const editForm = reactive({ english_level: "beginner", difficulty_tier: 1, max_daily_minutes: null, max_weekly_minutes: null });

const summaryChildId = ref(null);
const summaryDays = ref(30);
const learningSummary = ref(null);

const trendChildId = ref(null);
const trendDays = ref(30);
const trendData = ref(null);

const reportChildId = ref(null);
const reportPeriod = ref("week");
const reportData = ref(null);

const chartOpts = { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } };

const trendDurationChart = computed(() => ({
  labels: trendData.value?.dates || [],
  datasets: [{ label: "时长(分钟)", data: trendData.value?.duration_minutes || [], borderColor: "#FFC107", backgroundColor: "rgba(255,193,7,0.15)", fill: true, tension: 0.3 }],
}));
const trendTurnsChart = computed(() => ({
  labels: trendData.value?.dates || [],
  datasets: [{ label: "轮次", data: trendData.value?.dialogue_turns || [], backgroundColor: "#42A5F5" }],
}));
const trendScoreChart = computed(() => ({
  labels: trendData.value?.dates || [],
  datasets: [{ label: "发音分", data: trendData.value?.pronunciation_scores || [], borderColor: "#66BB6A", backgroundColor: "rgba(102,187,106,0.15)", fill: true, tension: 0.3 }],
}));

function trendClass(t) {
  if (t === "improving") return "trend-up";
  if (t === "declining") return "trend-down";
  return "trend-stable";
}
function trendText(t) {
  if (t === "improving") return "上升";
  if (t === "declining") return "下降";
  if (t === "stable") return "稳定";
  return "暂无数据";
}

async function doExport(child) {
  try { await downloadParentChildExport(child.id, summaryDays.value); } catch (e) { message.value = formatApiError(e); }
}

async function loadLearningSummary(child) {
  if (summaryChildId.value === child.id) { summaryChildId.value = null; return; }
  try {
    learningSummary.value = await getParentChildLearningSummary(child.id, summaryDays.value);
    summaryChildId.value = child.id;
  } catch (e) { message.value = formatApiError(e); }
}

async function openTrend(child) {
  if (trendChildId.value === child.id) { trendChildId.value = null; trendData.value = null; return; }
  try {
    trendData.value = await getParentChildLearningTrend(child.id, trendDays.value);
    trendChildId.value = child.id;
  } catch (e) { message.value = formatApiError(e); }
}

async function openReport(child) {
  if (reportChildId.value === child.id) { reportChildId.value = null; reportData.value = null; return; }
  try {
    reportData.value = await getParentChildLearningReport(child.id, reportPeriod.value);
    reportChildId.value = child.id;
  } catch (e) { message.value = formatApiError(e); }
}

function openEdit(child) {
  editingChildId.value = child.id;
  const L = child.learning || {};
  editForm.english_level = L.english_level || "beginner";
  editForm.difficulty_tier = Number(L.difficulty_tier) || 1;
  editForm.max_daily_minutes = L.max_daily_minutes || null;
  editForm.max_weekly_minutes = L.max_weekly_minutes || null;
}
function cancelEdit() { editingChildId.value = null; }

async function confirmEdit(child) {
  try {
    if (token.value) setToken(token.value);
    const tier = parseInt(String(editForm.difficulty_tier), 10);
    await updateChild(child.id, {
      english_level: String(editForm.english_level || "beginner"),
      difficulty_tier: tier >= 1 && tier <= 3 ? tier : 1,
      max_daily_minutes: editForm.max_daily_minutes || null,
      max_weekly_minutes: editForm.max_weekly_minutes || null,
    });
    message.value = "英语水平、难度与学习时长上限已保存";
    await loadChildren();
    editingChildId.value = null;
  } catch (e) { message.value = formatApiError(e); }
}

onMounted(() => { loadChildren(); });
</script>
