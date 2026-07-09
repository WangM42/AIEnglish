<template>
  <section class="panel">
    <h2>💎 我的积分商店</h2>
    <div class="points-header">
      <div class="points-balance">
        <span class="points-label">当前积分</span>
        <span class="points-value">{{ balance }}</span>
      </div>
      <div class="points-tip">
        完成任务就能得积分：<strong>简单 +10</strong> · <strong>中等 +20</strong> · <strong>困难 +30</strong>，
        攒够就能兑换奖励啦！
      </div>
    </div>

    <p v-if="msg" class="form-msg">{{ msg }}</p>

    <h3 class="section-title">🛍️ 可以兑换的奖励</h3>
    <div v-if="!rewards.length" class="empty-hint">还没有奖励，等家长上架吧～</div>
    <div class="reward-grid">
      <div
        v-for="r in rewards"
        :key="r.id"
        class="reward-card"
        :class="{ 'reward-locked': balance < r.cost_points || r.stock === 0 }"
      >
        <img v-if="r.image_url" :src="r.image_url" class="reward-image" alt="奖励图片" />
        <div v-else class="reward-image reward-image-placeholder">🎁</div>
        <div class="reward-title">{{ r.title }}</div>
        <div class="reward-desc" v-if="r.description">{{ r.description }}</div>
        <div class="reward-meta">
          <span class="price">💎 {{ r.cost_points }}</span>
          <span class="stock" v-if="r.stock >= 0">📦 剩 {{ r.stock }}</span>
        </div>
        <button
          type="button"
          :disabled="balance < r.cost_points || r.stock === 0 || redeeming === r.id"
          @click="redeem(r)"
        >
          {{
            r.stock === 0
              ? "已兑完"
              : balance < r.cost_points
              ? `还差 ${r.cost_points - balance} 积分`
              : redeeming === r.id
              ? "兑换中..."
              : "立即兑换"
          }}
        </button>
      </div>
    </div>

    <h3 class="section-title">📬 我的兑换记录</h3>
    <div v-if="!redemptions.length" class="empty-hint">还没有兑换过哦。</div>
    <div class="redemption-list">
      <div v-for="rd in redemptions" :key="rd.id" class="redemption-item">
        <div>
          <strong>{{ rd.reward_title }}</strong>
          <span class="badge" :class="'badge-' + rd.status">{{ statusLabel(rd.status) }}</span>
        </div>
        <div class="redemption-meta">
          <span>💎 {{ rd.cost_points }}</span>
          <span>{{ fmtDate(rd.created_at) }}</span>
        </div>
      </div>
    </div>

    <h3 class="section-title">📒 积分流水</h3>
    <div v-if="!transactions.length" class="empty-hint">暂时还没有积分变动。</div>
    <div class="tx-list">
      <div v-for="t in transactions" :key="t.id" class="tx-item">
        <span :class="t.delta > 0 ? 'tx-plus' : 'tx-minus'">
          {{ t.delta > 0 ? `+${t.delta}` : t.delta }}
        </span>
        <span class="tx-note">{{ t.note || reasonLabel(t.reason) }}</span>
        <span class="tx-time">{{ fmtDate(t.created_at) }}</span>
      </div>
    </div>
  </section>
</template>

<script setup>
/** 儿童端：积分商店 + 我的兑换 + 积分流水。 */
import { onMounted, ref } from "vue";
import {
  formatApiError,
  getChildPoints,
  listChildRedemptions,
  listChildRewards,
  redeemChildReward,
} from "../api";

const balance = ref(0);
const rewards = ref([]);
const redemptions = ref([]);
const transactions = ref([]);
const msg = ref("");
const redeeming = ref(null);

function statusLabel(s) {
  return { pending: "等待发放", delivered: "已到手 🎉", rejected: "被退回" }[s] || s;
}

function reasonLabel(r) {
  return {
    earn_task: "完成任务",
    redeem: "兑换奖励",
    refund: "兑换退款",
    manual: "积分调整",
  }[r] || r;
}

function fmtDate(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  return `${d.getMonth() + 1}-${d.getDate()} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

async function loadAll() {
  try {
    const [rwd, pts, red] = await Promise.all([
      listChildRewards(),
      getChildPoints(),
      listChildRedemptions(),
    ]);
    rewards.value = rwd.rewards || [];
    balance.value = pts.balance ?? rwd.balance ?? 0;
    transactions.value = pts.transactions || [];
    redemptions.value = red.redemptions || [];
  } catch (e) { msg.value = formatApiError(e); }
}

async function redeem(r) {
  if (balance.value < r.cost_points) return;
  redeeming.value = r.id;
  msg.value = "";
  try {
    const res = await redeemChildReward(r.id);
    balance.value = res.balance ?? balance.value;
    msg.value = `兑换成功！等家长给你发放「${r.title}」～`;
    await loadAll();
  } catch (e) {
    msg.value = formatApiError(e);
  } finally {
    redeeming.value = null;
  }
}

onMounted(loadAll);
</script>

<style scoped>
.points-header {
  display: flex;
  gap: 16px;
  align-items: stretch;
  margin-bottom: 10px;
  flex-wrap: wrap;
}
.points-balance {
  background: linear-gradient(135deg, #FFB26B, #FF6F3C);
  color: #fff;
  border-radius: 20px;
  padding: 14px 22px;
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 160px;
}
.points-label { font-size: 0.85rem; opacity: 0.9; }
.points-value { font-size: 2rem; font-weight: 800; }
.points-tip {
  flex: 1;
  background: #FFF3DC;
  border-radius: 16px;
  padding: 10px 14px;
  color: #6D4C41;
  align-self: center;
}

.section-title {
  margin: 24px 0 10px;
  color: #BF360C;
}

.reward-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 14px;
}
.reward-card {
  background: #fff;
  border: 2px solid #FFE0B2;
  border-radius: 18px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  box-shadow: 0 4px 12px rgba(255, 138, 101, 0.12);
  transition: transform 0.2s;
}
.reward-card:hover { transform: translateY(-2px); }
.reward-locked { opacity: 0.75; }

.reward-image {
  width: 100%;
  aspect-ratio: 1 / 1;
  object-fit: cover;
  border-radius: 14px;
  background: #FFF3DC;
}
.reward-image-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 3rem;
  color: #FF8A65;
}
.reward-title {
  font-weight: 700;
  margin-top: 8px;
  color: #BF360C;
}
.reward-desc {
  color: #5D4037;
  font-size: 0.85rem;
  margin: 4px 0;
  min-height: 2.2em;
}
.reward-meta {
  display: flex;
  justify-content: space-between;
  color: #8D6E63;
  font-size: 0.9rem;
  margin-bottom: 8px;
}
.reward-meta .price {
  font-weight: 700;
  color: #E65100;
}

button:disabled {
  background: #ECE1D1 !important;
  color: #A8917A !important;
  cursor: not-allowed;
}

.redemption-list, .tx-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.redemption-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 14px;
  background: #FFFBF2;
  border-radius: 12px;
  border: 2px solid #FFE0B2;
  flex-wrap: wrap;
  gap: 8px;
}
.redemption-meta {
  color: #8D6E63;
  font-size: 0.85rem;
  display: flex;
  gap: 14px;
}

.badge-pending { background: #FFE0B2; color: #BF360C; }
.badge-delivered { background: #C8E6C9; color: #2E7D32; }
.badge-rejected { background: #FFCDD2; color: #B71C1C; }

.tx-item {
  display: grid;
  grid-template-columns: 80px 1fr auto;
  gap: 12px;
  padding: 8px 12px;
  border-bottom: 1px dashed #FFE0B2;
  font-size: 0.9rem;
}
.tx-plus { color: #2E7D32; font-weight: 700; }
.tx-minus { color: #C62828; font-weight: 700; }
.tx-note { color: #5D4037; }
.tx-time { color: #8D6E63; font-size: 0.8rem; }
</style>
