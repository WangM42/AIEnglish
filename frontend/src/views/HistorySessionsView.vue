<template>
  <section class="panel">
    <h2>📚 探险成绩单（历史会话）</h2>
    <p v-if="message" class="msg">{{ message }}</p>

    <div class="controls">
      <button type="button" @click="refresh">🔄 刷新历史记录</button>
    </div>

    <ul v-if="dialogueSessions.length" class="session-list">
      <li v-for="s in dialogueSessions" :key="s.id" class="session-li">
        <button type="button" class="session-row" @click="selectSession(s.id)">
          📖 第 {{ s.session_no || s.id }} 次探险 · {{ sceneLabel(s.scene) }} · 🗣️ {{ dialogueRoundCount(s.turn_count) }} 轮对话 · ⏰ {{
            formatSessionTime(s.started_at)
          }}
        </button>

        <div
          v-if="selectedSessionId === s.id && sessionDetail?.turns?.length"
          class="turns-block"
        >
          <p
            v-for="t in sessionDetail.turns"
            :key="t.id"
            :class="['turn-line', t.role === 'user' ? 'turn-user' : 'turn-ai', 'turn-clickable']"
            @click.stop="speak(t.content)"
          >
            <strong>{{ t.role === 'user' ? "🙋 我" : "🤖 AI老师" }}：</strong>{{ t.content }}
          </p>
        </div>
      </li>
    </ul>

    <p v-else class="tip muted">🎒 还没有探险记录哦，快去开启第一次探险吧！</p>
  </section>
</template>

<script setup>
import { onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { listDialogueSessions, getDialogueSession } from "../api";
import { sceneLabel } from "../utils/labels";
import { useAppState } from "../composables/useAppState";

const route = useRoute();
const { message } = useAppState();

const dialogueSessions = ref([]);
const selectedSessionId = ref(null);
const sessionDetail = ref(null);
let voices = [];
let voicesReady = false;

function formatSessionTime(iso) {
  if (!iso) return "-";
  try {
    return new Date(iso).toLocaleString("zh-CN", { hour12: false });
  } catch {
    return iso;
  }
}

function dialogueRoundCount(turnCount) {
  return Math.floor((turnCount || 0) / 2);
}

function speak(text) {
  try {
    if (!text) return;
    if (!window.speechSynthesis) {
      message.value = "当前浏览器不支持语音播报（speechSynthesis）。";
      return;
    }

    // 如果之前被暂停/锁住，先尝试恢复
    window.speechSynthesis.resume?.();
    window.speechSynthesis.cancel();

    // 有些浏览器首次调用时 voices 为空，需要等待 voiceschanged 或重新拉取
    if (!voicesReady) {
      voices = window.speechSynthesis.getVoices?.() || [];
      voicesReady = voices.length > 0;
    }

    const utterance = new SpeechSynthesisUtterance(String(text));
    const enVoice = voices.find((v) => v.lang && /^en/i.test(v.lang));
    utterance.voice = enVoice || voices[0] || null;
    utterance.lang = enVoice?.lang || "en-US";
    utterance.rate = 1;

    utterance.onerror = () => {
      message.value = "朗读失败：speechSynthesis error";
    };
    window.speechSynthesis.speak(utterance);
  } catch (e) {
    console.error("speak failed:", e);
    message.value = `朗读失败：${e?.message || "UnknownError"}`;
  }
}

async function refresh() {
  const data = await listDialogueSessions();
  dialogueSessions.value = (data.sessions || []).slice(0, 60);

  // 兜底：老 -> 新
  dialogueSessions.value.sort((a, b) => {
    const ta = a.started_at ? new Date(a.started_at).getTime() : 0;
    const tb = b.started_at ? new Date(b.started_at).getTime() : 0;
    return ta - tb;
  });

  const querySid = Number(route.query.sessionId || 0);
  if (querySid) {
    await selectSession(querySid);
  }
}

async function loadCurrentSessionById(sessionId) {
  const sid = Number(sessionId);
  if (!sid) return;
  const detail = await getDialogueSession(sid);
  sessionDetail.value = detail;
}

async function selectSession(id) {
  selectedSessionId.value = id;
  try {
    await loadCurrentSessionById(id);
  } catch {
    sessionDetail.value = null;
  }
}

onMounted(async () => {
  await refresh();
  if (window.speechSynthesis) {
    voices = window.speechSynthesis.getVoices?.() || [];
    voicesReady = voices.length > 0;
    // voices 可能是异步加载的
    window.speechSynthesis.onvoiceschanged = () => {
      voices = window.speechSynthesis.getVoices?.() || [];
      voicesReady = voices.length > 0;
    };
  }
});

watch(
  () => route.query.sessionId,
  async (val) => {
    const sid = Number(val || 0);
    if (!sid) return;
    await selectSession(sid);
  }
);
</script>

