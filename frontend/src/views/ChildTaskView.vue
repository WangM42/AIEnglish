<template>
  <section class="panel">
    <h2>🏆 我的探险任务</h2>

    <div class="task-toolbar">
      <select v-model="filterStatus" class="scene-select">
        <option value="all">🌟 所有任务</option>
        <option value="pending">⏳ 等我开始</option>
        <option value="in_progress">🏃‍♂️ 正在挑战</option>
        <option value="completed">✅ 挑战成功</option>
      </select>
      <button type="button" @click="loadTasks">🔄 刷新任务墙</button>
    </div>

    <p v-if="msg" class="form-msg task-msg">{{ msg }}</p>

    <!-- 到期提醒横幅 -->
    <div v-if="remindTasks.length" class="task-remind-banner">
      <strong>⏰ 哎呀，快没时间啦：</strong>
      <span v-for="t in remindTasks" :key="t.id" class="task-remind-item">
        「{{ t.title }}」要在 {{ fmtDate(t.deadline) }} 前完成哦！
      </span>
    </div>

    <div class="task-list">
      <div v-if="!filteredTasks.length" class="task-empty">🎉 太棒了，目前没有新任务哦！去口语探险玩吧~</div>
      <div v-for="t in filteredTasks" :key="t.id" class="task-card" :class="['task-' + t.status, t.is_overdue && 'task-overdue']">
        <div class="task-card-header">
          <span class="task-title">📜 {{ t.title }}</span>
          <span class="task-badge" :class="'badge-' + t.status">{{ statusLabel(t.status) }}</span>
          <span v-if="t.is_overdue" class="task-badge badge-overdue">💥 已经超时啦</span>
          <span v-else-if="t.remind_now" class="task-badge badge-remind">⏳ 马上到期</span>
        </div>
        <div class="task-card-body">
          <p v-if="t.requirements" class="task-req">📝 任务说明：{{ t.requirements }}</p>
          <div class="task-meta">
            <span>🔥 难度：{{ diffLabel(t.difficulty) }}</span>
            <span v-if="t.deadline">📅 截止时间：{{ fmtDate(t.deadline) }}</span>
          </div>
        </div>
        <div class="task-card-actions" v-if="t.status !== 'completed'">
          <button v-if="t.status === 'pending'" type="button" @click="changeStatus(t.id, 'in_progress')">🚀 开始挑战</button>
          <button v-if="t.status === 'in_progress'" type="button" @click="changeStatus(t.id, 'completed')">🎉 完成啦！</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
/** 儿童端：查看家长布置的任务；列表中带即将到期/逾期标记，可更新进行中/已完成状态。 */
import { computed, onMounted, ref } from "vue";
import { listChildTasks, updateChildTaskStatus, formatApiError } from "../api";

const tasks = ref([]);
const filterStatus = ref("all");
const msg = ref("");

const filteredTasks = computed(() => {
  if (filterStatus.value === "all") return tasks.value;
  return tasks.value.filter((t) => t.status === filterStatus.value);
});

const remindTasks = computed(() => tasks.value.filter((t) => t.remind_now));

function statusLabel(s) {
  return { pending: "待开始", in_progress: "进行中", completed: "已完成" }[s] || s;
}
function diffLabel(d) {
  return { 1: "简单", 2: "中等", 3: "困难" }[d] || d;
}
function fmtDate(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

async function loadTasks() {
  try {
    const res = await listChildTasks();
    tasks.value = res.tasks || [];
  } catch (e) { msg.value = formatApiError(e); }
}

async function changeStatus(taskId, status) {
  try {
    const res = await updateChildTaskStatus(taskId, status);
    if (res?.points_awarded) {
      msg.value = `🎉 挑战成功！获得 ${res.points_awarded} 积分（当前 ${res.points_balance ?? "?"}）`;
    }
    await loadTasks();
  } catch (e) { msg.value = formatApiError(e); }
}

onMounted(() => { loadTasks(); });
</script>
