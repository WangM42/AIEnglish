<template>
  <section class="panel panel-training-full">
    <h2>💬 英语口语大冒险！</h2>
    <div class="learning-strip" v-if="learningProfile">
      <span>🌟 英语等级：{{ levelLabel(learningProfile.english_level) }}</span>
      <span>🔥 难度等级：{{ tierLabel(learningProfile.difficulty_tier) }}</span>
      <span v-if="learningProfile.manual_difficulty_lock">🔒 已锁定难度</span>
      <span>💬 探险次数：{{ learningProfile.total_dialogue_tasks }}</span>
      <span v-if="learningProfile.recent_scores?.length">🎯 最近得分：{{ learningProfile.recent_scores.slice(-5).join("，") }}</span>
      <span v-if="learningProfile.avg_pronunciation_score != null">🏆 平均分数：{{ learningProfile.avg_pronunciation_score }}</span>
    </div>
    <!-- 学习时长状态 -->
    <div class="time-limit-strip" v-if="timeLimits && (timeLimits.max_daily_minutes || timeLimits.max_weekly_minutes)">
      <span v-if="timeLimits.max_daily_minutes">⏰ 今天练习：{{ timeLimits.today_minutes }} / {{ timeLimits.max_daily_minutes }} 分钟</span>
      <span v-if="timeLimits.max_weekly_minutes">📅 本周练习：{{ timeLimits.week_minutes }} / {{ timeLimits.max_weekly_minutes }} 分钟</span>
    </div>
    <div class="time-limit-banner" v-if="timeLimitExceeded">
      <strong>⚠️ 哎呀，你已经达到练习时间上限啦！</strong> 休息一下眼睛，喝口水吧！
    </div>
    <div class="controls dialogue-controls">
      <button type="button" @click="startNewDialogue" :disabled="timeLimitExceeded">✨ 开始新探险</button>
      <button type="button" class="btn-muted" @click="endCurrentDialogue" :disabled="!dialogueSessionId">🛑 结束当前探险</button>
    </div>

    <div class="training-layout">
      <div class="training-left">
        <div class="vision-stage">
          <video
            ref="videoRef"
            v-show="!visionPreviewUrl"
            class="vision-stage-media"
            autoplay
            playsinline
            muted
          />
          <img
            v-show="visionPreviewUrl"
            :src="visionPreviewUrl || undefined"
            class="vision-stage-media vision-upload-preview"
            alt="用作对话背景的图片"
          />
        </div>
        <canvas ref="frameCanvasRef" style="display: none" />
        <div class="controls camera-controls">
          <button type="button" @click="ensureCamera" :disabled="cameraOn">📸 开启魔法相机</button>
          <button type="button" class="btn-muted" @click="stopCamera" :disabled="!cameraOn">✖️ 关闭相机</button>
          <input
            ref="visionImageInputRef"
            type="file"
            accept="image/jpeg,image/png,image/webp,image/gif"
            class="vision-file-input"
            tabindex="-1"
            @change="onVisionImageFileChange"
          />
          <button
            type="button"
            class="btn-vision-upload"
            :disabled="analyzing || me?.role !== 'child'"
            @click="openVisionImagePicker"
          >
            🖼️ 设置背景
          </button>
        </div>

        <div class="scene-status">
          <div class="scene-switch">
            <label><strong>🌍 我们去哪里？</strong></label>
            <label class="scene-mode-label"><input v-model="sceneMode" type="radio" value="auto" /> 🪄 自动发现</label>
            <label class="scene-mode-label"><input v-model="sceneMode" type="radio" value="manual" /> 👆 自己选</label>
            <select v-model="sceneHint" class="scene-select" :disabled="sceneMode === 'auto'">
              <option v-for="s in sceneOptions" :key="s.value" :value="s.value">{{ s.label }}</option>
            </select>
          </div>
          <div class="result">
            <p><strong>📍 当前地点：</strong>{{ sceneLabel(sceneHint) }}</p>
            <p><strong>😊 你的心情：</strong>{{ emotionLabel(detected.emotion || emotionHint) }}</p>
            <p><strong>👋 你的手势：</strong>{{ gestureLabel(detected.gesture || gestureHint) }}</p>
          </div>
          <div class="controls">
            <button
              type="button"
              @click="recognizeNow"
              :disabled="analyzing || (!cameraOn && !visionPreviewUrl)"
            >
              🔍 {{ visionPreviewUrl ? "再认一次这张图" : "重新看看我" }}
            </button>
          </div>
        </div>
      </div>

      <div :class="['training-right', bgImageUrl ? 'training-right--bg' : '']" :style="bgImageUrl ? { backgroundImage: `url(${bgImageUrl})`, backgroundSize: 'cover', backgroundPosition: 'center', backgroundRepeat: 'no-repeat' } : {}">
        <!-- TTS 控制面板 -->
        <div class="tts-controls">
          <div class="tts-sliders">
            <label class="tts-slider-label">
              🐰 语速 <span>{{ ttsRate.toFixed(1) }}x</span>
              <input type="range" min="0.5" max="2" step="0.1" :value="ttsRate" @input="onRateChange" />
            </label>
            <label class="tts-slider-label">
              🔊 声音 <span>{{ Math.round(ttsVolume * 100) }}%</span>
              <input type="range" min="0" max="1" step="0.05" :value="ttsVolume" @input="onVolumeChange" />
            </label>
          </div>
          <div class="tts-buttons">
            <button type="button" @click="ttsPause" :disabled="!ttsSpeaking || ttsPaused" class="btn-tts btn-tts-pause">⏸️ 暂停</button>
            <button type="button" @click="ttsResume" :disabled="!ttsPaused" class="btn-tts btn-tts-resume">▶️ 继续</button>
            <button type="button" @click="ttsStop" :disabled="!ttsSpeaking" class="btn-tts btn-tts-stop">⏹️ 停止</button>
          </div>
          <p v-if="ttsSpeaking" class="tts-status">
            {{ ttsPaused ? '⏸️ 老师喝口水' : '🗣️ 老师正在说话' }}<span v-if="ttsCurrentText">：{{ ttsCurrentText.slice(0, 40) }}{{ ttsCurrentText.length > 40 ? '...' : '' }}</span>
          </p>
        </div>

        <div class="dialogue-history-panel">
          <h3>📖 探险日记</h3>
          <div v-if="visionItems.length" class="vision-items-strip">
            <div class="vision-items-title">当前背景中的物品：</div>
            <div class="vision-items-list">
              <span
                v-for="(it, idx) in visionItems"
                :key="idx"
                class="vision-item-chip"
                :title="it.score != null ? `置信度 ${(it.score * 100).toFixed(0)}%` : ''"
              >
                {{ it.keyword }}
              </span>
            </div>
            <p class="vision-items-tip">
              ✨ AI老师会围绕这些物品和你聊天<span v-if="learningProfile">（当前难度：{{ levelLabel(learningProfile.english_level) }}）</span>。
            </p>
          </div>
          <div v-if="sessionDetail?.turns?.length" class="turns-scroll turns-scroll--two-visible">
            <p
              v-for="t in sessionDetail.turns"
              :key="t.id"
              :class="['turn-line', t.role === 'user' ? 'turn-user' : 'turn-ai', 'turn-clickable']"
              @click="speak(t.content)"
            >
              <strong>{{ t.role === "user" ? "🙋 我" : "🤖 AI老师" }}：</strong>{{ t.content }}
            </p>
          </div>

          <div class="dialogue-input-panel">
            <h3>💬 轮到你啦</h3>
            <p v-if="!dialogueSessionId" class="tip muted">👉 魔法提示：这是一次新的探险！设置好背景并认出物品后，老师会先跟你打招呼；你也可以再「🎤 录下我说的话」或打字，用「💌 发送文字」回复老师。</p>
            <div class="controls">
              <button type="button" @click="startRecognition" :disabled="langRecording || loading || transcribing">🎤 录下我说的话</button>
              <button type="button" @click="stopRecognition(false)" :disabled="!langRecording">🛑 录音完成啦</button>
              <button type="button" class="btn-muted" @click="deleteRecordedAudio" :disabled="langRecording || transcribing || !langRecordedBlob">
                🗑️ 重新录一次
              </button>
              <button
                type="button"
                @click="submitText"
                :disabled="loading || transcribing || langRecording || !userText.trim()"
              >
                💌 发送文字
              </button>
            </div>
            <p v-if="langRecording" class="tip small recording-tip">🎙️ 正在倾听你的声音... {{ langRecordSeconds }} 秒 / 30 秒</p>
            <div v-if="langRecordedUrl" class="recorded-audio">
              <audio :src="langRecordedUrl" controls preload="metadata" />
            </div>
            <p v-if="langRecordedBlob && !loading" class="tip small">✅ 录音已发送给老师啦~</p>
            <textarea v-model="userText" rows="3" placeholder="也可以在这里打字..." />
            <p v-if="loading" class="muted">⏳ AI老师正在思考...</p>
          </div>
        </div>
      </div>
    </div>

    <p class="tip" v-if="cameraDenied">
      😭 哎呀！没法打开相机啦（{{ cameraErrorText || "PermissionDeniedError" }}）。请告诉爸爸妈妈，帮忙在浏览器里开启摄像头权限哦！
    </p>
    <div class="controls" v-if="cameraDenied"><button type="button" @click="ensureCamera">📸 重新试试打开相机</button></div>

    <div class="tip" v-if="showGestureGuide">
      👋 魔法手势小指南：支持 点赞(thumbs_up)、挥手(wave)、张开手掌(open_palm)、握拳(fist)、比耶(peace)。
      小贴士：正对着相机，在光线亮亮的地方做手势，AI老师看得更清楚哦！✨
      <div class="controls"><button type="button" @click="closeGestureGuide">✅ 我知道啦！</button></div>
    </div>

    <EncouragePopup />
  </section>
</template>

<style scoped>
.vision-file-input {
  position: absolute;
  width: 0;
  height: 0;
  opacity: 0;
  pointer-events: none;
}
.camera-controls {
  position: relative;
  flex-wrap: wrap;
  gap: 0.35rem;
}
.btn-vision-upload {
  margin-left: 0.15rem;
}

.vision-stage {
  position: relative;
  width: 100%;
  aspect-ratio: 4 / 3;
  max-height: min(52vh, 420px);
  border-radius: 16px;
  overflow: hidden;
  background: #1e293b;
  margin-bottom: 12px;
}

.vision-stage-media {
  display: block;
  width: 100%;
  height: 100%;
  margin: 0;
  object-fit: contain;
  vertical-align: middle;
}

.vision-upload-preview {
  object-fit: contain;
  background: #0f172a;
}

.vision-items-strip {
  margin: 0 0 12px;
  padding: 12px 14px;
  border-radius: 18px;
  border: 3px dashed #fbbf24;
  background: linear-gradient(135deg, #fffbeb 0%, #fef3c7 100%);
  box-shadow: 0 4px 0 rgba(251, 191, 36, 0.25);
}

.vision-items-title {
  font-weight: 700;
  color: #b45309;
  margin-bottom: 6px;
  font-size: 0.95rem;
}

.vision-items-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 8px;
}

.vision-item-chip {
  display: inline-block;
  padding: 4px 12px;
  border-radius: 999px;
  background: #fff;
  border: 2px solid #f59e0b;
  color: #92400e;
  font-weight: 700;
  font-size: 0.9rem;
  box-shadow: 0 2px 0 rgba(245, 158, 11, 0.35);
}

.vision-items-tip {
  margin: 8px 0 0;
  color: #78350f;
  font-size: 0.8rem;
}
</style>

<script setup>
/**
 * 儿童口语训练主页：摄像头帧 → 视觉分析；语音录制 → Whisper 转写或文本发送 → DeepSeek 对话；
 * 定时 learning-heartbeat 累计时长并受家长设置的每日/每周上限约束。
 */
import { nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  analyzeVision,
  endDialogueSession,
  formatApiError,
  getChildLearningProfile,
  getDialogueSession,
  sendInteraction,
  sendInteractionAudio,
  getChildTimeLimits,
  sendLearningHeartbeat,
} from "../api";
import { useAppState } from "../composables/useAppState";
import EncouragePopup from "../components/EncouragePopup.vue";
import { useEncourage } from "../composables/useEncourage";
import { emotionLabel, gestureLabel, levelLabel, sceneLabel, tierLabel } from "../utils/labels";

const { showEncourage } = useEncourage();

const { message, me } = useAppState();
const route = useRoute();
const router = useRouter();

const videoRef = ref(null);
const frameCanvasRef = ref(null);
const visionImageInputRef = ref(null);
const loading = ref(false);
const analyzing = ref(false);
const userText = ref("");
const sceneHint = ref("zoo");
const emotionHint = ref("neutral");
const gestureHint = ref("none");
/** auto：由摄像头识别更新 sceneHint；manual 时锁定下拉值，后端不再覆盖场景 */
const sceneMode = ref("auto");

const sceneOptions = [
  { value: "zoo", label: "动物园 Zoo" },
  { value: "kitchen", label: "厨房 Kitchen" },
  { value: "supermarket", label: "超市 Supermarket" },
  { value: "bathroom", label: "卫生间 Bathroom" },
  { value: "bedroom", label: "卧室 Bedroom" },
  { value: "classroom", label: "教室 Classroom" },
];

const cameraDenied = ref(false);
const cameraErrorText = ref("");
const cameraOn = ref(false);
/** 上传图片识别成功后，用于在摄像头区域展示同一张图（data URL） */
const visionPreviewUrl = ref("");
/** 用户上传的背景图，开摄像头后仍保留用于聊天区背景 */
const bgImageUrl = ref("");
const detected = ref({ emotion: "neutral", gesture: "none" });
/** 百度 advanced_general 返回的 top 物品 [{keyword, score}]，供 AI 对话聚焦 */
const visionItems = ref([]);
/** 「设置背景」全量识别成功后锁定地点与物品；摄像头轮询只识别情绪/手势（见 affect_only） */
const visionPlaceLockActive = ref(false);
const lockedVisionScene = ref("zoo");
const lockedVisionItems = ref([]);

const LOCKABLE_SCENES = new Set([
  "zoo",
  "kitchen",
  "supermarket",
  "bathroom",
  "bedroom",
  "classroom",
]);

function clearVisionPlaceLock() {
  visionPlaceLockActive.value = false;
  lockedVisionScene.value = "zoo";
  lockedVisionItems.value = [];
}

function syncVisionPlaceLockFromBackground() {
  visionPlaceLockActive.value = true;
  const s = String(sceneHint.value || "zoo").trim().toLowerCase();
  lockedVisionScene.value = LOCKABLE_SCENES.has(s) ? s : "zoo";
  lockedVisionItems.value = visionItems.value
    .map((it) => ({ keyword: String(it.keyword || "").trim(), score: Number(it.score) || 0 }))
    .filter((it) => it.keyword)
    .slice(0, 5);
}
const showGestureGuide = ref(localStorage.getItem("gesture_guide_seen") !== "1");
const dialogueSessionId = ref(null);
const learningProfile = ref(null);
const sessionDetail = ref(null);
/** 当前会话中孩子是否已亲自发过第一句话（背景开场不计数）；用于只在孩子首次发言时弹鼓励。 */
const childSpokeInSession = ref(false);

/** 摄像头识别到「明确情绪 / 手势」时由 AI 主动开场，避免对中性 / 无效信号反复触发。 */
const TRIGGER_EMOTIONS = new Set(["happy", "surprised", "confused", "sad"]);
const TRIGGER_GESTURES = new Set(["wave", "thumbs_up", "peace", "fist", "open_palm"]);
const AFFECT_PROLOGUE_COOLDOWN_MS = 25000;
const lastAffectKey = ref("");
let lastAffectTriggerAt = 0;
const affectPrologueInFlight = ref(false);

// 家长设置的每日/每周学习上限及当前已用时长（来自 /child/time-limits 与心跳响应）
const timeLimits = ref(null);
const timeLimitExceeded = ref(false);

let visionTimer = null;
let langStream = null;
let langMediaRecorder = null;
const langRecording = ref(false);
const langAudioChunks = ref([]);
const langRecordSeconds = ref(0);
const langRecordedBlob = ref(null);
const langRecordedUrl = ref("");
const transcribing = ref(false);
let langRecordStartAt = 0;
let langRecordTimer = null;

let currentTtsAudio = null;

const ttsRate = ref(parseFloat(localStorage.getItem("tts_rate") || "1"));
const ttsVolume = ref(parseFloat(localStorage.getItem("tts_volume") || "1"));
const ttsSpeaking = ref(false);
const ttsPaused = ref(false);
const ttsCurrentText = ref("");

async function loadChildLearningProfile() {
  try {
    const d = await getChildLearningProfile();
    learningProfile.value = d.profile;
  } catch {
    learningProfile.value = null;
  }
}

async function checkTimeLimits() {
  try {
    const d = await getChildTimeLimits();
    timeLimits.value = d;
    timeLimitExceeded.value = d.exceeded;
  } catch {
    timeLimits.value = null;
    timeLimitExceeded.value = false;
  }
}

async function refreshDialogueSessions() {
  const querySid = Number(route.query.sessionId || 0);
  const sid = querySid || dialogueSessionId.value;
  if (!sid) {
    sessionDetail.value = null;
    return;
  }
  await loadCurrentSessionById(sid);
}

async function loadCurrentSessionById(sessionId) {
  const sid = Number(sessionId);
  if (!sid) return;
  dialogueSessionId.value = sid;
  const detail = await getDialogueSession(sid);
  sessionDetail.value = detail;
  // 进入历史会话时，根据已有 user_text 判断孩子是否已发过言：
  // 若已存在任何非空的孩子发言，则后续不再弹「首次发言」鼓励。
  const turns = Array.isArray(detail?.turns) ? detail.turns : [];
  childSpokeInSession.value = turns.some((t) => (t?.user_text || "").trim().length > 0);
  resetAffectPrologueState();
}

function startNewDialogue() {
  try {
    // 切到新会话时停掉语音，避免旧输入串到新会话
    stopRecognition(false);
  } catch {
    /* ignore */
  }
  userText.value = "";
  dialogueSessionId.value = null;
  sessionDetail.value = null;
  visionItems.value = [];
  childSpokeInSession.value = false;
  resetAffectPrologueState();
  clearVisionPlaceLock();
  router.replace({ path: "/child", query: {} });
  message.value = "已切换为新对话，下一条发送将开启新会话。";
}

function resetAffectPrologueState() {
  lastAffectKey.value = "";
  lastAffectTriggerAt = 0;
  affectPrologueInFlight.value = false;
}

async function endCurrentDialogue() {
  if (!dialogueSessionId.value) return;
  const endedId = dialogueSessionId.value;
  try {
    await endDialogueSession(endedId);
    // 结束后不要清空当前会话展示，让“完整对话记录”能立刻看到刚结束的内容
    await loadCurrentSessionById(endedId);
    // 结束提示不再展示，避免切到其它页面残留
    message.value = "";
    // 清掉 URL 上的 sessionId，避免跳转历史页面时影响当前面板
    router.replace({ path: "/child", query: {} });
    showEncourage("dialogue_complete");
  } catch (error) {
    message.value = formatApiError(error);
  }
}

function scheduleAnalyzeWhenVideoReady(video) {
  if (!video) return;
  let fired = false;
  const run = () => {
    if (fired || analyzing.value) return;
    if (!video.videoWidth || !video.videoHeight) return;
    fired = true;
    void analyzeFrame();
  };
  video.addEventListener("loadeddata", run, { once: true });
  setTimeout(run, 400);
  setTimeout(run, 2000);
}

async function ensureCamera() {
  if (!videoRef.value || !navigator.mediaDevices?.getUserMedia) return;
  try {
    visionPreviewUrl.value = "";
    stopCamera();
    const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    videoRef.value.srcObject = stream;
    cameraDenied.value = false;
    cameraErrorText.value = "";
    cameraOn.value = true;
    setupVisionLoop();
    await nextTick();
    scheduleAnalyzeWhenVideoReady(videoRef.value);
  } catch (error) {
    cameraDenied.value = true;
    const reason = error?.name || "UnknownError";
    cameraErrorText.value = reason;
    message.value = `摄像头不可用：${reason}。请检查权限或关闭占用摄像头的软件。`;
    cameraOn.value = false;
    console.error("camera error", error);
  }
}

function stopCamera() {
  clearVisionLoop();
  if (!videoRef.value?.srcObject) {
    cameraOn.value = false;
    return;
  }
  const tracks = videoRef.value.srcObject.getTracks?.() || [];
  tracks.forEach((track) => track.stop());
  videoRef.value.srcObject = null;
  cameraOn.value = false;
}

const VISION_INTERVAL_MS = 30000;

function setupVisionLoop() {
  if (visionTimer) clearInterval(visionTimer);
  if (me.value.role !== "child") return;
  visionTimer = setInterval(() => {
    analyzeFrame();
  }, VISION_INTERVAL_MS);
}

function clearVisionLoop() {
  if (visionTimer) {
    clearInterval(visionTimer);
    visionTimer = null;
  }
}

function closeGestureGuide() {
  showGestureGuide.value = false;
  localStorage.setItem("gesture_guide_seen", "1");
}

function applyVisionResponse(data) {
  detected.value = data;
  emotionHint.value = data.emotion;
  gestureHint.value = data.gesture;

  if (sceneMode.value === "auto") {
    sceneHint.value = data.scene;
  }
  if (Array.isArray(data?.items) && data.items.length) {
    visionItems.value = data.items
      .filter((it) => it && typeof it.keyword === "string" && it.keyword.trim())
      .slice(0, 5)
      .map((it) => ({ keyword: String(it.keyword).trim(), score: Number(it.score) || 0 }));
  } else {
    visionItems.value = [];
  }

}


async function runVisionAnalyze(imageBase64, { cameraFrame = false } = {}) {
  const payload = {
    image_base64: imageBase64,
    manual_scene: sceneMode.value === "manual" ? sceneHint.value : null,
  };
  if (cameraFrame && visionPlaceLockActive.value) {
    payload.affect_only = true;
    payload.fixed_scene = lockedVisionScene.value;
    payload.fixed_items = lockedVisionItems.value.map((it) => ({
      keyword: it.keyword,
      score: it.score,
    }));
  }
  const data = await analyzeVision(payload);
  applyVisionResponse(data);
}

function openVisionImagePicker() {
  const el = visionImageInputRef.value;
  if (!el) return;
  el.value = "";
  el.click();
}

function readFileAsDataURL(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result || ""));
    r.onerror = () => reject(new Error("读取文件失败"));
    r.readAsDataURL(file);
  });
}

/** 压缩为 JPEG data URL，避免过大超出接口限制 */
function dataUrlToResizedJpegDataUrl(dataUrl, maxSide, quality) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      let w = img.naturalWidth;
      let h = img.naturalHeight;
      if (!w || !h) {
        reject(new Error("无效图片"));
        return;
      }
      const scale = Math.min(1, maxSide / Math.max(w, h));
      w = Math.max(1, Math.round(w * scale));
      h = Math.max(1, Math.round(h * scale));
      const c = document.createElement("canvas");
      c.width = w;
      c.height = h;
      const ctx = c.getContext("2d");
      if (!ctx) {
        reject(new Error("无法处理图片"));
        return;
      }
      ctx.drawImage(img, 0, 0, w, h);
      resolve(c.toDataURL("image/jpeg", quality));
    };
    img.onerror = () => reject(new Error("图片加载失败"));
    img.src = dataUrl;
  });
}

async function onVisionImageFileChange(ev) {
  const input = ev.target;
  const file = input.files?.[0];
  input.value = "";
  if (!file) return;
  if (me.value.role !== "child") return;
  if (!file.type.startsWith("image/")) {
    message.value = "请选择图片文件";
    return;
  }
  const maxBytes = 12 * 1024 * 1024;
  if (file.size > maxBytes) {
    message.value = "图片过大，请选择 12MB 以内的图片";
    return;
  }
  if (analyzing.value) return;
  analyzing.value = true;
  message.value = "";
  visionItems.value = [];
  clearVisionPlaceLock();
  try {
    const raw = await readFileAsDataURL(file);
    const jpegDataUrl = await dataUrlToResizedJpegDataUrl(raw, 960, 0.72);
    await runVisionAnalyze(jpegDataUrl);
    syncVisionPlaceLockFromBackground();
    visionPreviewUrl.value = jpegDataUrl;
    bgImageUrl.value = jpegDataUrl;
    stopCamera();
    if (visionItems.value.length) {
      await triggerBackgroundOpeningDialogue();
    }
  } catch (error) {
    console.error("vision upload error", error);
    message.value = formatApiError(error);
  } finally {
    analyzing.value = false;
  }
}

/** 「设置背景」识别出物品后：开启新会话并由 AI 主动说第一句（走后端 background_prologue）。 */
async function triggerBackgroundOpeningDialogue() {
  if (me.value?.role !== "child") return;
  if (!visionItems.value.length) return;
  if (timeLimitExceeded.value) {
    message.value = "已达到学习时长上限，老师暂时不能自动开口哦，休息一下再来吧！";
    return;
  }
  loading.value = true;
  try {
    await stopRecognition(false);
    const payload = {
      user_text: "",
      scene_hint: sceneHint.value,
      emotion_hint: emotionHint.value,
      gesture_hint: gestureHint.value,
      recognized_items: visionItems.value,
      new_session: true,
      background_prologue: true,
      variety_seed: Math.floor(Math.random() * 1_000_000),
    };
    const data = await sendInteraction(payload);
    const newSid = data.session_id;
    if (newSid != null) dialogueSessionId.value = newSid;
    // 背景开场创建的新会话：孩子尚未亲自发言
    childSpokeInSession.value = false;
    resetAffectPrologueState();
    if (data.learning_profile) learningProfile.value = data.learning_profile;
    if (data.ai_audio_base64) playBase64Audio(data.ai_audio_base64, data.ai_audio_mime);
    else speak(data.ai_text);
    if (newSid != null) {
      appendLocalTurn(newSid, data.scene, "", data.ai_text);
    }
    router.replace({ path: "/child", query: {} });
    message.value = "";
  } catch (error) {
    message.value = formatApiError(error);
  } finally {
    loading.value = false;
  }
}

async function analyzeFrame() {
  if (cameraDenied.value || !cameraOn.value || !videoRef.value || !frameCanvasRef.value || me.value.role !== "child") return;
  if (analyzing.value) return;
  const video = videoRef.value;
  if (!video.videoWidth || !video.videoHeight) return;

  const canvas = frameCanvasRef.value;
  canvas.width = 320;
  canvas.height = 240;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
  const imageBase64 = canvas.toDataURL("image/jpeg", 0.6);

  analyzing.value = true;
  try {
    await runVisionAnalyze(imageBase64, { cameraFrame: true });
    maybeTriggerAffectPrologue();
  } catch (error) {
    console.error("vision analyze error", error);
  } finally {
    analyzing.value = false;
  }
}

/** 摄像头识别到「明确情绪 / 手势」且距上次自动开场 ≥25 秒、key 有变化时，由 AI 主动开口一次。 */
function maybeTriggerAffectPrologue() {
  if (me.value?.role !== "child") return;
  if (!dialogueSessionId.value) return;
  if (loading.value || langRecording.value || transcribing.value) return;
  if (affectPrologueInFlight.value) return;
  if (timeLimitExceeded.value) return;

  const emo = String(emotionHint.value || "").toLowerCase();
  const ges = String(gestureHint.value || "").toLowerCase();
  const emoMeaningful = TRIGGER_EMOTIONS.has(emo);
  const gesMeaningful = TRIGGER_GESTURES.has(ges);
  if (!emoMeaningful && !gesMeaningful) return;

  const key = `${emoMeaningful ? emo : ""}|${gesMeaningful ? ges : ""}`;
  if (key === lastAffectKey.value) return;
  if (Date.now() - lastAffectTriggerAt < AFFECT_PROLOGUE_COOLDOWN_MS) return;

  lastAffectKey.value = key;
  lastAffectTriggerAt = Date.now();
  void triggerAffectOpeningDialogue();
}

async function triggerAffectOpeningDialogue() {
  if (me.value?.role !== "child") return;
  if (!dialogueSessionId.value) return;
  if (timeLimitExceeded.value) return;
  affectPrologueInFlight.value = true;
  loading.value = true;
  try {
    const payload = {
      user_text: "",
      session_id: dialogueSessionId.value,
      scene_hint: sceneHint.value,
      emotion_hint: emotionHint.value,
      gesture_hint: gestureHint.value,
      recognized_items: visionItems.value,
      affect_prologue: true,
      variety_seed: Math.floor(Math.random() * 1_000_000),
    };
    const data = await sendInteraction(payload);
    if (data.learning_profile) learningProfile.value = data.learning_profile;
    if (data.ai_audio_base64) playBase64Audio(data.ai_audio_base64, data.ai_audio_mime);
    else speak(data.ai_text);
    if (data.session_id != null) {
      appendLocalTurn(data.session_id, data.scene, "", data.ai_text);
    }
  } catch (error) {
    // 自动开场失败不打扰用户；放开冷却以便下一次明显变化时再尝试。
    console.warn("affect prologue failed", error);
    lastAffectTriggerAt = 0;
  } finally {
    loading.value = false;
    affectPrologueInFlight.value = false;
  }
}

let langMimeType = "audio/webm";
const MAX_RECORD_SECONDS = 30;
const MIN_RECORD_SECONDS = 1;

function clearRecordTimer() {
  if (langRecordTimer) {
    window.clearInterval(langRecordTimer);
    langRecordTimer = null;
  }
}

function setRecordedBlob(blob) {
  if (langRecordedUrl.value) URL.revokeObjectURL(langRecordedUrl.value);
  langRecordedBlob.value = blob || null;
  langRecordedUrl.value = blob ? URL.createObjectURL(blob) : "";
}

function deleteRecordedAudio() {
  setRecordedBlob(null);
  langAudioChunks.value = [];
  langRecordSeconds.value = 0;
  transcribing.value = false;
  message.value = "已删除录音，请重新录制。";
}

async function startRecognition() {
  if (langRecording.value) return;
  if (!navigator.mediaDevices?.getUserMedia) {
    message.value = "当前浏览器不支持录音能力，请使用 Chrome/Edge。";
    return;
  }

  // 防止上一轮 recorder 未释放导致异常
  try {
    await stopRecognition(false);
  } catch {
    /* ignore */
  }

  setRecordedBlob(null);
  langAudioChunks.value = [];
  langRecordSeconds.value = 0;
  try {
    langStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    // 尽量选择 whisper 兼容的格式
    langMimeType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
    langMediaRecorder = langMimeType
      ? new MediaRecorder(langStream, { mimeType: langMimeType })
      : new MediaRecorder(langStream);

    langMediaRecorder.ondataavailable = (e) => {
      if (e.data && e.data.size) langAudioChunks.value.push(e.data);
    };

    langMediaRecorder.onerror = (e) => {
      console.error("media recorder error", e);
      const secure = typeof window !== "undefined" ? !!window.isSecureContext : null;
      const loc = typeof window !== "undefined" ? window.location?.href : "";
      message.value = `录音失败：${e?.error || e?.name || "UnknownError"}。请检查麦克风权限/设备/网络，并尽量使用 HTTPS 或本地地址。secureContext=${secure}，URL=${loc}`;
      langRecording.value = false;
    };

    langMediaRecorder.start(250);
    langRecordStartAt = Date.now();
    clearRecordTimer();
    langRecordTimer = window.setInterval(() => {
      const sec = Math.max(0, Math.ceil((Date.now() - langRecordStartAt) / 1000));
      langRecordSeconds.value = sec;
      if (sec >= MAX_RECORD_SECONDS && langRecording.value) {
        void stopRecognition(false, true);
      }
    }, 250);
    langRecording.value = true;
    message.value = "已开始语音录制，请在 1-30 秒内说话。";
  } catch (error) {
    langRecording.value = false;
    clearRecordTimer();
    const secure = typeof window !== "undefined" ? !!window.isSecureContext : null;
    const loc = typeof window !== "undefined" ? window.location?.href : "";
    message.value = `无法开始录音：${error?.name || ""} ${error?.message || error}。secureContext=${secure}，URL=${loc}`;
    console.error("startRecognition error:", error);
  }
}

async function stopRecognition(submit = false, isTimeout = false) {
  if (!langMediaRecorder) return;

  const mr = langMediaRecorder;
  const stream = langStream;
  langMediaRecorder = null;
  langStream = null;
  langRecording.value = false;
  clearRecordTimer();
  langRecordSeconds.value = Math.max(0, Math.ceil((Date.now() - langRecordStartAt) / 1000));

  // 注意：不要在 onstop 前就替换 langAudioChunks.value 数组引用，
  // 否则某些浏览器的 dataavailable 可能晚于 onstop 回调，push 到新数组会丢失。
  const chunksRef = langAudioChunks.value;

  message.value = "停止录音中...";

  let blob = null;
  try {
    blob = await new Promise((resolve) => {
      let done = false;
      const finalize = () => {
        if (done) return;
        done = true;
        const type = langMimeType || (mr.mimeType || "audio/webm");
        resolve(new Blob(chunksRef || [], { type }));
      };

      const timer = window.setTimeout(() => {
        console.warn("MediaRecorder onstop timeout; finalizing from collected chunks");
        finalize();
      }, 5000);

      mr.onstop = () => {
        window.clearTimeout(timer);
        // 部分浏览器在 onstop 触发时末段 dataavailable 尚未入队，延后一帧再组装 Blob
        setTimeout(finalize, 50);
      };

      try {
        if (mr.state === "recording" && typeof mr.requestData === "function") {
          mr.requestData();
        }
      } catch (e) {
        console.warn("MediaRecorder.requestData before stop:", e);
      }
      try {
        mr.stop();
      } catch {
        window.clearTimeout(timer);
        finalize();
      }
    });
  } catch (error) {
    console.error("stopRecognition finalize error:", error);
    message.value = `停止录音失败：${error?.message || error}`;
    langAudioChunks.value = [];
    return;
  }

  // 释放麦克风
  stream?.getTracks?.().forEach((t) => t.stop());

  if (submit) {
    message.value = "录音已结束，正在上传并识别...";
    await submitAudio(blob);
    return;
  }

  const durationSeconds = Math.max(0, Math.ceil((Date.now() - langRecordStartAt) / 1000));
  langRecordSeconds.value = durationSeconds;
  langAudioChunks.value = [];

  if (!blob.size) {
    setRecordedBlob(null);
    message.value = "未录到有效音频，请重录。";
    return;
  }

  if (durationSeconds < MIN_RECORD_SECONDS) {
    setRecordedBlob(null);
    message.value = "录音过短（少于 1 秒），请重录。";
    return;
  }

  if (durationSeconds > MAX_RECORD_SECONDS + 1) {
    setRecordedBlob(null);
    message.value = "录音超时（超过 30 秒），请重录。";
    return;
  }

  setRecordedBlob(blob);
  message.value = isTimeout
    ? "已到 30 秒上限，录音已自动停止，正在发送给 AI 老师..."
    : "录音完成，正在发送给 AI 老师...";
  await submitAudio(blob);
}

function playBase64Audio(base64, mime = "audio/mpeg") {
  try {
    if (!base64) return;
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    const blob = new Blob([bytes], { type: mime });
    if (currentTtsAudio) {
      currentTtsAudio.pause();
      currentTtsAudio = null;
    }
    const url = URL.createObjectURL(blob);
    currentTtsAudio = new Audio(url);
    currentTtsAudio.volume = ttsVolume.value;
    currentTtsAudio.playbackRate = ttsRate.value;
    currentTtsAudio.onended = () => { URL.revokeObjectURL(url); ttsSpeaking.value = false; ttsCurrentText.value = ""; };
    ttsSpeaking.value = true;
    currentTtsAudio.play().catch(() => { ttsSpeaking.value = false; });
  } catch (e) {
    console.error("playBase64Audio failed", e);
    ttsSpeaking.value = false;
  }
}

async function submitAudio(blob) {
  if (timeLimitExceeded.value) {
    message.value = "已达到学习时长上限，请休息一下！";
    return;
  }
  loading.value = true;
  try {
    message.value = "识别语音中，请稍候...";
    const fd = new FormData();
    fd.append("audio", blob, "speech.webm");
    fd.append("scene_hint", sceneHint.value);
    fd.append("emotion_hint", emotionHint.value);
    fd.append("gesture_hint", gestureHint.value);
    if (visionItems.value.length) {
      fd.append("recognized_items", JSON.stringify(visionItems.value));
    }

    const isChildFirstSpeech = !childSpokeInSession.value;
    if (dialogueSessionId.value) fd.append("session_id", dialogueSessionId.value);
    else fd.append("new_session", "true");

    fd.append("variety_seed", String(Math.floor(Math.random() * 1_000_000)));

    const data = await sendInteractionAudio(fd);
    if (data.transcription_failed) {
      message.value = "本次未识别到语音文字，将继续生成对话；请下次尽量靠近麦克风并稍微停顿后再说。";
    }
    const newSid = data.session_id;
    const spokenText = (data.transcript || userText.value || "").trim();
    if (newSid != null) dialogueSessionId.value = newSid;

    if (data.learning_profile) learningProfile.value = data.learning_profile;

    // 录音直接发送给 AI：不把后端转写写回输入框（输入框只用于纯打字场景）
    if (data.ai_audio_base64) playBase64Audio(data.ai_audio_base64, data.ai_audio_mime);
    else speak(data.ai_text);
    if (isChildFirstSpeech && spokenText) {
      childSpokeInSession.value = true;
      showEncourage("dialogue_sent");
    }

    // 乐观更新历史记录：避免等待 refreshDialogueSessions() 拉取整段详情
    if (newSid != null) {
      appendLocalTurn(newSid, data.scene, spokenText, data.ai_text);
    }

    // 清空 URL 上的 sessionId，避免跳转历史页面时影响当前面板
    router.replace({ path: "/child", query: {} });
  } catch (error) {
    message.value = formatApiError(error);
  } finally {
    loading.value = false;
  }
}

function appendLocalTurn(sessionId, scene, userTurnText, aiText) {
  const sid = Number(sessionId);
  if (!sid) return;

  dialogueSessionId.value = sid;

  // 确保 sessionDetail 结构存在
  if (!sessionDetail.value || sessionDetail.value?.session?.id !== sid) {
    sessionDetail.value = {
      session: { id: sid, scene: scene || "unknown" },
      turns: [],
    };
  }
  if (!Array.isArray(sessionDetail.value.turns)) sessionDetail.value.turns = [];

  // 追加新轮对话（空字符串不追加 user 行，用于「设置背景」后仅 AI 开场）
  if (userTurnText && String(userTurnText).trim()) {
    sessionDetail.value.turns.push({
      id: Date.now() + Math.floor(Math.random() * 1000),
      role: "user",
      content: userTurnText,
      created_at: new Date().toISOString(),
    });
  }
  if (aiText) {
    sessionDetail.value.turns.push({
      id: Date.now() + Math.floor(Math.random() * 1000),
      role: "assistant",
      content: aiText,
      created_at: new Date().toISOString(),
    });
  }
}

async function recognizeNow() {
  if (visionPreviewUrl.value) {
    if (analyzing.value) return;
    analyzing.value = true;
    try {
      await runVisionAnalyze(visionPreviewUrl.value);
      syncVisionPlaceLockFromBackground();
    } catch (error) {
      console.error("vision re-analyze error", error);
      message.value = formatApiError(error);
    } finally {
      analyzing.value = false;
    }
    return;
  }
  await analyzeFrame();
}

async function submitText() {
  if (timeLimitExceeded.value) {
    message.value = "已达到学习时长上限，请休息一下！";
    return;
  }
  loading.value = true;
  try {
    await stopRecognition(false);
    const payload = {
      user_text: userText.value,
      scene_hint: sceneHint.value,
      emotion_hint: emotionHint.value,
      gesture_hint: gestureHint.value,
    };
    if (visionItems.value.length) {
      payload.recognized_items = visionItems.value;
    }
    const isChildFirstSpeech = !childSpokeInSession.value;
    if (dialogueSessionId.value) payload.session_id = dialogueSessionId.value;
    else payload.new_session = true;
    payload.variety_seed = Math.floor(Math.random() * 1_000_000);

    const data = await sendInteraction(payload);
    const newSid = data.session_id;
    if (newSid != null) dialogueSessionId.value = newSid;
    if (data.learning_profile) learningProfile.value = data.learning_profile;
    if (data.ai_audio_base64) playBase64Audio(data.ai_audio_base64, data.ai_audio_mime);
    else speak(data.ai_text);
    if (isChildFirstSpeech && payload.user_text && payload.user_text.trim()) {
      childSpokeInSession.value = true;
      showEncourage("dialogue_sent");
    }

    // 乐观更新历史记录：避免等待 refreshDialogueSessions() 拉取整段详情
    if (newSid != null) {
      appendLocalTurn(newSid, data.scene, payload.user_text, data.ai_text);
    }

    // 清空历史 sessionId 参数，避免跳转历史页面时影响当前面板
    router.replace({ path: "/child", query: {} });
  } catch (error) {
    message.value = formatApiError(error);
  } finally {
    loading.value = false;
  }
}

/** 去掉 `(中文：...)` / 中文字符，避免英文 TTS 读出奇怪的中文音 */
function stripChineseForTts(text) {
  if (!text) return "";
  let t = String(text);
  t = t.replace(/[(（][^)）]*中文[^)）]*[)）]/g, "");
  t = t.replace(/[\u4e00-\u9fff]+/g, "");
  t = t.replace(/\s{2,}/g, " ").trim();
  return t;
}

function speak(text) {
  const spoken = stripChineseForTts(text);
  if (!spoken || !window.speechSynthesis) return;
  ttsStop();
  const utterance = new SpeechSynthesisUtterance(spoken);
  utterance.lang = "en-US";
  utterance.rate = ttsRate.value;
  utterance.volume = ttsVolume.value;
  utterance.onstart = () => { ttsSpeaking.value = true; ttsPaused.value = false; ttsCurrentText.value = spoken; };
  utterance.onend = () => { ttsSpeaking.value = false; ttsPaused.value = false; ttsCurrentText.value = ""; };
  utterance.onerror = () => { ttsSpeaking.value = false; ttsPaused.value = false; ttsCurrentText.value = ""; };
  window.speechSynthesis.speak(utterance);
}

function ttsPause() {
  if (window.speechSynthesis?.speaking && !window.speechSynthesis.paused) {
    window.speechSynthesis.pause();
    ttsPaused.value = true;
  }
  if (currentTtsAudio && !currentTtsAudio.paused) {
    currentTtsAudio.pause();
    ttsPaused.value = true;
  }
}

function ttsResume() {
  if (window.speechSynthesis?.paused) {
    window.speechSynthesis.resume();
    ttsPaused.value = false;
  }
  if (currentTtsAudio?.paused) {
    currentTtsAudio.play().catch(() => {});
    ttsPaused.value = false;
  }
}

function ttsStop() {
  window.speechSynthesis?.cancel();
  if (currentTtsAudio) {
    currentTtsAudio.pause();
    currentTtsAudio = null;
  }
  ttsSpeaking.value = false;
  ttsPaused.value = false;
  ttsCurrentText.value = "";
}

function onRateChange(e) {
  ttsRate.value = parseFloat(e.target.value);
  localStorage.setItem("tts_rate", String(ttsRate.value));
}

function onVolumeChange(e) {
  ttsVolume.value = parseFloat(e.target.value);
  localStorage.setItem("tts_volume", String(ttsVolume.value));
  if (currentTtsAudio) currentTtsAudio.volume = ttsVolume.value;
}

// 与后端约定：30s 一次心跳，同一 log_id 续写当日 LearningLog.duration_seconds
let heartbeatLogId = null;
let heartbeatTimer = null;

async function sendHeartbeat() {
  try {
    const res = await sendLearningHeartbeat(heartbeatLogId, 30);
    if (res.log_id) heartbeatLogId = res.log_id;
    if (res.limits) {
      timeLimits.value = res.limits;
      timeLimitExceeded.value = !!res.limits.exceeded;
    }
    if (res.limit_reached) {
      timeLimitExceeded.value = true;
      if (res.limits) timeLimits.value = res.limits;
      if (heartbeatTimer) {
        clearInterval(heartbeatTimer);
        heartbeatTimer = null;
      }
    }
  } catch { /* ignore */ }
}

onMounted(async () => {
  await loadChildLearningProfile();
  await checkTimeLimits();
  await refreshDialogueSessions();
  await nextTick();
  setupVisionLoop();
  sendHeartbeat();
  heartbeatTimer = setInterval(async () => {
    await sendHeartbeat();
    await checkTimeLimits();
  }, 30000);
});

watch(
  () => route.query.sessionId,
  async () => {
    await refreshDialogueSessions();
  }
);

onUnmounted(() => {
  clearVisionLoop();
  stopCamera();
  stopRecognition(false);
  clearRecordTimer();
  if (heartbeatTimer) clearInterval(heartbeatTimer);
  if (langRecordedUrl.value) URL.revokeObjectURL(langRecordedUrl.value);
});
</script>
