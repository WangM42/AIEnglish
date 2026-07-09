<template>
  <section class="panel">
    <h2>🎁 奖励商店（家长端）</h2>
    <p class="panel-tip">
      在这里上传物品并设置所需积分，孩子完成任务后可用积分兑换。完成任务自动获得积分：
      <strong>简单 +10</strong> · <strong>中等 +20</strong> · <strong>困难 +30</strong>。
    </p>

    <!-- 上传新奖励 -->
    <div class="reward-form">
      <h3>📦 上架新奖励</h3>
      <div class="row"><label>奖励名称</label><input v-model="form.title" placeholder="例如：小熊贴纸" /></div>
      <div class="row"><label>描述</label><textarea v-model="form.description" rows="2" placeholder="简短说明..."></textarea></div>
      <div class="row"><label>所需积分</label>
        <input type="number" v-model.number="form.cost_points" min="1" />
      </div>
      <div class="row"><label>库存（-1 表示不限）</label>
        <input type="number" v-model.number="form.stock" min="-1" />
      </div>
      <div class="row"><label>仅限哪个孩子</label>
        <select v-model.number="form.child_user_id">
          <option :value="0">全部孩子</option>
          <option v-for="c in children" :key="c.id" :value="c.id">{{ c.full_name || c.username }}</option>
        </select>
      </div>
      <div class="row"><label>物品图片</label>
        <div class="reward-image-picker">
          <img v-if="form.image_url" :src="form.image_url" class="reward-image-preview" alt="奖励图片" />
          <input type="file" accept="image/*" @change="onFile($event, form)" />
        </div>
      </div>
      <div class="row"><label></label>
        <label><input type="checkbox" v-model="form.is_active" /> 立即上架</label>
      </div>
      <div class="controls">
        <button type="button" @click="submitReward">🚀 发布奖励</button>
        <button type="button" class="btn-muted" @click="resetForm">清空</button>
      </div>
      <p v-if="msg" class="form-msg">{{ msg }}</p>
    </div>

    <!-- 奖励列表 -->
    <h3 class="section-title">🛒 已上架的奖励（{{ rewards.length }}）</h3>
    <div v-if="!rewards.length" class="empty-hint">还没有奖励，赶快发布一个吧～</div>
    <div v-for="r in rewards" :key="r.id" class="reward-card">
      <img v-if="r.image_url" :src="r.image_url" class="reward-image" alt="奖励图片" />
      <div class="reward-body">
        <div class="reward-head">
          <strong>{{ r.title }}</strong>
          <span class="badge" :class="r.is_active ? 'badge-active' : 'badge-disabled'">
            {{ r.is_active ? "已上架" : "已下架" }}
          </span>
        </div>
        <p class="reward-desc" v-if="r.description">{{ r.description }}</p>
        <div class="reward-meta">
          <span>💎 {{ r.cost_points }} 积分</span>
          <span>📦 {{ r.stock < 0 ? "不限库存" : `剩余 ${r.stock}` }}</span>
          <span>👶 {{ r.child_name || "全部孩子" }}</span>
        </div>

        <!-- 编辑区 -->
        <div v-if="editingId === r.id" class="reward-edit">
          <div class="row tight"><label>名称</label><input v-model="editForm.title" /></div>
          <div class="row tight"><label>描述</label><textarea v-model="editForm.description" rows="2"></textarea></div>
          <div class="row tight"><label>积分</label><input type="number" v-model.number="editForm.cost_points" min="1" /></div>
          <div class="row tight"><label>库存</label><input type="number" v-model.number="editForm.stock" min="-1" /></div>
          <div class="row tight"><label>孩子</label>
            <select v-model.number="editForm.child_user_id">
              <option :value="0">全部孩子</option>
              <option v-for="c in children" :key="c.id" :value="c.id">{{ c.full_name || c.username }}</option>
            </select>
          </div>
          <div class="row tight"><label>图片</label>
            <div class="reward-image-picker">
              <img v-if="editForm.image_url" :src="editForm.image_url" class="reward-image-preview" alt="奖励图片" />
              <input type="file" accept="image/*" @change="onFile($event, editForm)" />
            </div>
          </div>
          <div class="row tight"><label></label>
            <label><input type="checkbox" v-model="editForm.is_active" /> 上架</label>
          </div>
          <div class="controls">
            <button type="button" @click="saveEdit(r.id)">保存</button>
            <button type="button" class="btn-muted" @click="editingId = null">取消</button>
          </div>
        </div>

        <div class="reward-actions" v-else>
          <button type="button" @click="openEdit(r)">修改</button>
          <button type="button" @click="toggleActive(r)">{{ r.is_active ? "下架" : "上架" }}</button>
          <button type="button" class="btn-danger" @click="removeReward(r.id)">删除</button>
        </div>
      </div>
    </div>

    <!-- 兑换申请 -->
    <h3 class="section-title">📬 待处理的兑换申请（{{ pendingRedemptions.length }}）</h3>
    <div v-if="!redemptions.length" class="empty-hint">暂无兑换记录。</div>
    <div class="redemption-toolbar" v-else>
      <select v-model="redemptionFilter" @change="loadRedemptions">
        <option value="">全部状态</option>
        <option value="pending">待处理</option>
        <option value="delivered">已发放</option>
        <option value="rejected">已拒绝</option>
      </select>
      <button type="button" @click="loadRedemptions">刷新</button>
    </div>
    <div v-for="rd in redemptions" :key="rd.id" class="redemption-card">
      <div class="redemption-head">
        <strong>{{ rd.reward_title }}</strong>
        <span class="badge" :class="'badge-' + rd.status">{{ statusLabel(rd.status) }}</span>
      </div>
      <div class="redemption-meta">
        <span>孩子：{{ rd.child_name || rd.child_user_id }}</span>
        <span>消耗：{{ rd.cost_points }} 积分</span>
        <span>申请时间：{{ fmtDate(rd.created_at) }}</span>
      </div>
      <div class="controls" v-if="rd.status === 'pending'">
        <button type="button" @click="updateStatus(rd.id, 'delivered')">✅ 标记已发放</button>
        <button type="button" class="btn-danger" @click="updateStatus(rd.id, 'rejected')">拒绝并退积分</button>
      </div>
    </div>
  </section>
</template>

<script setup>
/** 家长端：奖励商店管理 + 兑换审核。 */
import { computed, onMounted, reactive, ref } from "vue";
import {
  createParentReward,
  deleteParentReward,
  formatApiError,
  listParentRedemptions,
  listParentRewards,
  updateParentRedemption,
  updateParentReward,
} from "../api";
import { useAppState } from "../composables/useAppState";

const { children, loadChildren } = useAppState();

const rewards = ref([]);
const redemptions = ref([]);
const redemptionFilter = ref("");
const msg = ref("");
const editingId = ref(null);

const form = reactive({
  title: "",
  description: "",
  cost_points: 10,
  stock: -1,
  child_user_id: 0,
  image_url: "",
  is_active: true,
});

const editForm = reactive({
  title: "",
  description: "",
  cost_points: 10,
  stock: -1,
  child_user_id: 0,
  image_url: "",
  is_active: true,
});

const pendingRedemptions = computed(() => redemptions.value.filter((r) => r.status === "pending"));

function statusLabel(s) {
  return { pending: "待处理", delivered: "已发放", rejected: "已拒绝" }[s] || s;
}

function fmtDate(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function resetForm() {
  form.title = "";
  form.description = "";
  form.cost_points = 10;
  form.stock = -1;
  form.child_user_id = 0;
  form.image_url = "";
  form.is_active = true;
}

/** 把选择的本地图片转成 base64 data URL，直接塞进字段里；图片过大时会给出提示。 */
async function onFile(event, target) {
  const file = event.target.files?.[0];
  if (!file) return;
  if (file.size > 1.5 * 1024 * 1024) {
    msg.value = "图片较大，建议压缩到 1.5MB 以内再上传";
  }
  const dataUrl = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
  target.image_url = String(dataUrl);
}

async function submitReward() {
  msg.value = "";
  if (!form.title.trim()) { msg.value = "请填写奖励名称"; return; }
  try {
    await createParentReward({
      title: form.title.trim(),
      description: form.description.trim(),
      cost_points: form.cost_points || 1,
      stock: Number.isFinite(form.stock) ? form.stock : -1,
      child_user_id: form.child_user_id || null,
      image_url: form.image_url || "",
      is_active: !!form.is_active,
    });
    msg.value = "奖励已发布";
    resetForm();
    await loadRewards();
  } catch (e) { msg.value = formatApiError(e); }
}

function openEdit(r) {
  editingId.value = r.id;
  editForm.title = r.title;
  editForm.description = r.description || "";
  editForm.cost_points = r.cost_points;
  editForm.stock = r.stock;
  editForm.child_user_id = r.child_user_id || 0;
  editForm.image_url = r.image_url || "";
  editForm.is_active = !!r.is_active;
}

async function saveEdit(id) {
  try {
    await updateParentReward(id, {
      title: editForm.title,
      description: editForm.description,
      cost_points: editForm.cost_points || 1,
      stock: editForm.stock,
      child_user_id: editForm.child_user_id || null,
      image_url: editForm.image_url,
      is_active: !!editForm.is_active,
    });
    editingId.value = null;
    msg.value = "已保存";
    await loadRewards();
  } catch (e) { msg.value = formatApiError(e); }
}

async function toggleActive(r) {
  try {
    await updateParentReward(r.id, { is_active: !r.is_active });
    await loadRewards();
  } catch (e) { msg.value = formatApiError(e); }
}

async function removeReward(id) {
  if (!confirm("确认删除该奖励？")) return;
  try {
    await deleteParentReward(id);
    await loadRewards();
  } catch (e) { msg.value = formatApiError(e); }
}

async function loadRewards() {
  try {
    const r = await listParentRewards();
    rewards.value = r.rewards || [];
  } catch (e) { msg.value = formatApiError(e); }
}

async function loadRedemptions() {
  try {
    const r = await listParentRedemptions(redemptionFilter.value || undefined);
    redemptions.value = r.redemptions || [];
  } catch (e) { msg.value = formatApiError(e); }
}

async function updateStatus(id, status) {
  try {
    await updateParentRedemption(id, { status });
    await loadRedemptions();
  } catch (e) { msg.value = formatApiError(e); }
}

onMounted(async () => {
  await loadChildren();
  await Promise.all([loadRewards(), loadRedemptions()]);
});
</script>

<style scoped>
.panel-tip {
  background: #FFF3DC;
  border-radius: 14px;
  padding: 10px 14px;
  color: #6D4C41;
  font-size: 0.9rem;
  margin-bottom: 16px;
}
.reward-form {
  border: 2px dashed #FFD29A;
  border-radius: 18px;
  padding: 16px;
  margin-bottom: 18px;
  background: #FFFBF2;
}
.section-title {
  margin: 20px 0 10px;
  color: #BF360C;
}
.reward-card {
  display: flex;
  gap: 14px;
  padding: 14px;
  border: 2px solid #FFE0B2;
  border-radius: 18px;
  background: #fff;
  margin-bottom: 14px;
}
.reward-image {
  width: 120px;
  height: 120px;
  object-fit: cover;
  border-radius: 14px;
  background: #FFF3DC;
}
.reward-image-preview {
  width: 120px;
  height: 120px;
  object-fit: cover;
  border-radius: 10px;
  margin-right: 10px;
  background: #FFF3DC;
}
.reward-image-picker {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.reward-body { flex: 1; }
.reward-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.reward-desc {
  margin: 6px 0;
  color: #5D4037;
}
.reward-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  color: #8D6E63;
  font-size: 0.9rem;
}
.reward-actions {
  display: flex;
  gap: 10px;
  margin-top: 10px;
}
.reward-edit {
  border-top: 2px dashed #FFE0B2;
  margin-top: 12px;
  padding-top: 10px;
}
.redemption-card {
  border: 2px solid #FFE0B2;
  border-radius: 14px;
  padding: 12px 14px;
  margin-bottom: 10px;
  background: #FFFBF2;
}
.redemption-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.redemption-meta {
  color: #8D6E63;
  font-size: 0.9rem;
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
  margin-top: 4px;
}
.redemption-toolbar {
  display: flex;
  gap: 8px;
  margin-bottom: 10px;
}
.badge-delivered { background: #C8E6C9; color: #2E7D32; }
.badge-rejected { background: #FFCDD2; color: #B71C1C; }
</style>
