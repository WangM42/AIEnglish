<template>
  <section class="panel">
    <h2>任务管理</h2>

    <!-- 创建任务 -->
    <div class="task-form">
      <h3>发布新任务</h3>
      <div class="row"><label>选择儿童</label>
        <select v-model.number="form.child_id">
          <option :value="0" disabled>请选择</option>
          <option v-for="c in children" :key="c.id" :value="c.id">{{ c.full_name || c.username }}</option>
        </select>
      </div>
      <div class="row"><label>任务名称</label><input v-model="form.title" placeholder="例如：练习厨房场景对话" /></div>
      <div class="row"><label>任务要求</label><textarea v-model="form.requirements" rows="3" placeholder="详细描述任务要求…"></textarea></div>
      <div class="row"><label>难度</label>
        <select v-model.number="form.difficulty">
          <option :value="1">简单</option>
          <option :value="2">中等</option>
          <option :value="3">困难</option>
        </select>
      </div>
      <div class="row"><label>截止日期</label><input type="datetime-local" v-model="form.deadline" /></div>
      <div class="row"><label>提前提醒</label>
        <select v-model.number="form.remind_before_hours">
          <option :value="1">1小时前</option>
          <option :value="6">6小时前</option>
          <option :value="12">12小时前</option>
          <option :value="24">1天前</option>
          <option :value="48">2天前</option>
        </select>
      </div>
      <div class="controls">
        <button type="button" @click="submitTask">发布任务</button>
        <button type="button" class="btn-muted" @click="resetForm">清空</button>
      </div>
    </div>

    <!-- 筛选 -->
    <div class="task-toolbar">
      <select v-model.number="filterChildId" @change="loadTasks">
        <option :value="0">全部儿童</option>
        <option v-for="c in children" :key="c.id" :value="c.id">{{ c.full_name || c.username }}</option>
      </select>
      <select v-model="filterStatus" @change="applyFilter">
        <option value="all">全部状态</option>
        <option value="pending">待开始</option>
        <option value="in_progress">进行中</option>
        <option value="completed">已完成</option>
      </select>
      <button type="button" @click="loadTasks">刷新</button>
    </div>

    <p v-if="msg" class="form-msg">{{ msg }}</p>

    <!-- 任务列表 -->
    <div class="task-list">
      <div v-if="!filteredTasks.length" class="task-empty">暂无任务</div>
      <div v-for="t in filteredTasks" :key="t.id" class="task-card" :class="['task-' + t.status, t.is_overdue && 'task-overdue']">
        <div class="task-card-header">
          <span class="task-title">{{ t.title }}</span>
          <span class="task-badge" :class="'badge-' + t.status">{{ statusLabel(t.status) }}</span>
          <span v-if="t.is_overdue" class="task-badge badge-overdue">已逾期</span>
        </div>
        <div class="task-card-body">
          <p v-if="t.requirements" class="task-req">{{ t.requirements }}</p>
          <div class="task-meta">
            <span>儿童：{{ t.child_name }}</span>
            <span>难度：{{ diffLabel(t.difficulty) }}</span>
            <span v-if="t.deadline">截止：{{ fmtDate(t.deadline) }}</span>
            <span>创建：{{ fmtDate(t.created_at) }}</span>
          </div>
        </div>

        <!-- 编辑面板 -->
        <div v-if="editingId === t.id" class="task-edit-panel">
          <div class="row tight"><label>名称</label><input v-model="editForm.title" /></div>
          <div class="row tight"><label>要求</label><textarea v-model="editForm.requirements" rows="2"></textarea></div>
          <div class="row tight"><label>难度</label>
            <select v-model.number="editForm.difficulty">
              <option :value="1">简单</option><option :value="2">中等</option><option :value="3">困难</option>
            </select>
          </div>
          <div class="row tight"><label>截止</label><input type="datetime-local" v-model="editForm.deadline" /></div>
          <div class="row tight"><label>状态</label>
            <select v-model="editForm.status">
              <option value="pending">待开始</option><option value="in_progress">进行中</option><option value="completed">已完成</option>
            </select>
          </div>
          <div class="controls">
            <button type="button" @click="saveEdit(t.id)">保存</button>
            <button type="button" class="btn-muted" @click="editingId = null">取消</button>
          </div>
        </div>

        <div class="task-card-actions" v-if="editingId !== t.id">
          <button type="button" @click="openEdit(t)">修改</button>
          <button type="button" class="btn-danger" @click="removeTask(t.id)">删除</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
/** 家长端：为名下儿童创建/筛选/编辑/删除学习任务（截止、难度、提前提醒由后端返回给儿童端展示）。 */
import { computed, onMounted, reactive, ref } from "vue";
import { createTask, listParentTasks, updateTask, deleteTask, formatApiError } from "../api";
import { useAppState } from "../composables/useAppState";

const { children, loadChildren } = useAppState();

const msg = ref("");
const tasks = ref([]);
const filterChildId = ref(0);
const filterStatus = ref("all");
const editingId = ref(null);

const form = reactive({
  child_id: 0,
  title: "",
  requirements: "",
  difficulty: 1,
  deadline: "",
  remind_before_hours: 24,
});

const editForm = reactive({
  title: "",
  requirements: "",
  difficulty: 1,
  deadline: "",
  status: "pending",
});

const filteredTasks = computed(() => {
  if (filterStatus.value === "all") return tasks.value;
  return tasks.value.filter((t) => t.status === filterStatus.value);
});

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

function resetForm() {
  form.child_id = 0;
  form.title = "";
  form.requirements = "";
  form.difficulty = 1;
  form.deadline = "";
  form.remind_before_hours = 24;
}

async function submitTask() {
  msg.value = "";
  if (!form.child_id) { msg.value = "请选择儿童"; return; }
  if (!form.title.trim()) { msg.value = "请输入任务名称"; return; }
  try {
    await createTask({
      child_id: form.child_id,
      title: form.title.trim(),
      requirements: form.requirements.trim(),
      difficulty: form.difficulty,
      deadline: form.deadline || null,
      remind_before_hours: form.remind_before_hours,
    });
    msg.value = "任务发布成功";
    resetForm();
    await loadTasks();
  } catch (e) { msg.value = formatApiError(e); }
}

async function loadTasks() {
  try {
    const res = await listParentTasks(filterChildId.value || undefined);
    tasks.value = res.tasks || [];
  } catch (e) { msg.value = formatApiError(e); }
}

function applyFilter() { /* filteredTasks is computed */ }

function openEdit(t) {
  editingId.value = t.id;
  editForm.title = t.title;
  editForm.requirements = t.requirements || "";
  editForm.difficulty = t.difficulty;
  editForm.deadline = t.deadline ? t.deadline.slice(0, 16) : "";
  editForm.status = t.status;
}

async function saveEdit(taskId) {
  try {
    await updateTask(taskId, {
      title: editForm.title,
      requirements: editForm.requirements,
      difficulty: editForm.difficulty,
      deadline: editForm.deadline || null,
      status: editForm.status,
    });
    editingId.value = null;
    msg.value = "任务已更新";
    await loadTasks();
  } catch (e) { msg.value = formatApiError(e); }
}

async function removeTask(taskId) {
  if (!confirm("确认删除该任务？")) return;
  try {
    await deleteTask(taskId);
    msg.value = "任务已删除";
    await loadTasks();
  } catch (e) { msg.value = formatApiError(e); }
}

onMounted(async () => {
  await loadChildren();
  await loadTasks();
});
</script>
