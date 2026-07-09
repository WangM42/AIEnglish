<template>
  <section class="panel pronunciation-page">
    <h2>🎤 魔法发音练习</h2>

    <div class="learning-strip" v-if="learningProfile">
      <span>🌟 英语等级：{{ levelLabel(learningProfile.english_level) }}</span>
      <span>🔥 难度等级：{{ tierLabel(learningProfile.difficulty_tier) }}</span>
      <span>💬 探险次数：{{ learningProfile.total_dialogue_tasks }}</span>
      <span v-if="learningProfile.avg_pronunciation_score != null">🏆 平均分数：{{ learningProfile.avg_pronunciation_score }}</span>
    </div>

    <!-- 对照句子输入 -->
    <div class="pronunciation-panel">
      <div class="pron-expected">
        <label><strong>🎯 今天我们练这句：</strong>（输入或粘贴一句英语，大声读出来，AI老师会给你打分哦！）</label>
        <div class="pron-expected-row">
          <input v-model="expectedPhrase" placeholder="例如：I can see a big elephant at the zoo. 🐘" />
        </div>
      </div>

      <div class="controls" style="margin-top:12px">
        <button type="button" @click="startPronRecord" :disabled="pronRecording || !expectedPhrase.trim()">
          {{ pronResult.score != null ? '🔄 再读一次' : '🎤 开始录音' }}
        </button>
        <button type="button" class="btn-muted" @click="stopPronRecord" :disabled="!pronRecording">🛑 读完了，请打分</button>
        <button type="button" class="btn-muted" @click="speakExpected" :disabled="!expectedPhrase.trim()">🔊 老师先读一遍</button>
      </div>
      <p v-if="pronRecording" class="tip small recording-tip">🎙️ 正在录音 {{ pronSeconds }}s，请大声跟读上方的英语句子吧！...</p>
      <p v-if="evaluating" class="tip small recording-tip">⏳ AI老师正在认真听你的发音，马上就好...</p>

      <!-- 评分结果 -->
      <div v-if="pronResult.score != null" class="pron-result">
        <div class="pron-score" :class="pronScoreClass">
          <span class="pron-score-number">{{ pronResult.score }}</span>
          <span class="pron-score-label">/ 100 分</span>
        </div>

        <div class="pron-detail">
          <p class="pron-playable" @click="playRecording" title="点击播放你的录音原声">
            <strong>🙋 你读的是：</strong>{{ pronResult.transcript || "（AI没听清哦）" }}
            <span class="pron-play-hint">▶ 听听我自己的声音</span>
          </p>
          <p class="pron-playable" @click="speakDemo" title="点击朗读示范句">
            <strong>🗣️ 老师读的是：</strong>{{ pronResult.demo_reading }}
            <span class="pron-play-hint">▶ 听听老师的声音</span>
          </p>
          <p><strong>💡 老师的悄悄话：</strong>{{ pronResult.explanation }}</p>
          <div v-if="pronResult.word_details?.length" class="pron-playable" @click="speakWordByWord" title="点击逐词慢速朗读">
            <p style="margin:0">
              <strong>🔍 放大镜（逐词对比）：</strong>
              <span
                v-for="(wd, i) in pronResult.word_details"
                :key="i"
                :class="['pron-word', wd.match ? 'pron-word-ok' : 'pron-word-miss']"
              >
                {{ wd.word }}
              </span>
              <span class="pron-play-hint">▶ 老师慢动作读一遍</span>
            </p>
          </div>
          <p v-if="pronResult.weak_words?.length">
            <strong>🏋️‍♀️ 加油站（多练练这几个）：</strong>{{ pronResult.weak_words.join("，") }}
          </p>
        </div>

        <div class="controls" style="margin-top:10px">
          <button type="button" @click="startPronRecord" :disabled="pronRecording || !expectedPhrase.trim()">🔄 我还要再读一次</button>
          <button type="button" class="btn-muted" @click="speakDemo">🔊 再听一次老师读</button>
        </div>
      </div>
    </div>

    <!-- 累计统计 -->
    <div v-if="learningProfile" class="pronunciation-panel" style="margin-top:20px">
      <h3>📈 我的练习成绩单</h3>
      <div class="pron-history">
        <p v-if="learningProfile.avg_pronunciation_score != null">
          <strong>🌟 累计平均发音分：</strong>{{ learningProfile.avg_pronunciation_score }}
        </p>
        <p v-if="learningProfile.recent_scores?.length">
          <strong>🎯 最近几次得分：</strong>{{ learningProfile.recent_scores.slice(-5).join("，") }}
        </p>
        <p v-if="learningProfile.pronunciation_error_top?.length">
          <strong>👻 调皮的生词（遇到次数）：</strong>
          <span
            v-for="(item, i) in learningProfile.pronunciation_error_top.slice(0, 10)"
            :key="i"
            class="pron-error-tag"
          >
            {{ item[0] }} ({{ item[1] }}次)
          </span>
        </p>
        <p v-if="!learningProfile.pronunciation_error_top?.length && learningProfile.avg_pronunciation_score == null" class="tip muted">
          🚀 还没有练习记录哦，赶紧试着读一句吧！
        </p>
      </div>
    </div>

    <p class="tip muted" v-if="msg">{{ msg }}</p>

    <EncouragePopup />
  </section>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";
import { evaluatePronunciation, getChildLearningProfile } from "../api";
import EncouragePopup from "../components/EncouragePopup.vue";
import { useEncourage } from "../composables/useEncourage";
import { levelLabel, tierLabel } from "../utils/labels";

const { encourageForScore } = useEncourage();

const learningProfile = ref(null);
const expectedPhrase = ref("");
const pronResult = ref({});
const pronRecording = ref(false);
const evaluating = ref(false);
const msg = ref("");
const pronSeconds = ref(0);
const pronRecordedUrl = ref("");

let pronMediaRecorder = null;
let pronAudioChunks = [];
let pronTimer = null;
let pronAudioEl = null;

async function loadProfile() {
  try {
    const d = await getChildLearningProfile();
    learningProfile.value = d.profile;
  } catch {
    learningProfile.value = null;
  }
}

const pronScoreClass = computed(() => {
  const s = pronResult.value.score;
  if (s == null) return "";
  if (s >= 90) return "score-excellent";
  if (s >= 70) return "score-good";
  if (s >= 50) return "score-fair";
  return "score-poor";
});

function speak(text) {
  if (!text || !window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "en-US";
  window.speechSynthesis.speak(u);
}

function speakExpected() {
  speak(expectedPhrase.value);
}

function speakDemo() {
  speak(pronResult.value.demo_reading || expectedPhrase.value);
}

function playRecording() {
  if (!pronRecordedUrl.value) return;
  if (pronAudioEl) { pronAudioEl.pause(); pronAudioEl = null; }
  pronAudioEl = new Audio(pronRecordedUrl.value);
  pronAudioEl.play().catch(() => {});
}

function speakWordByWord() {
  const text = pronResult.value.demo_reading || expectedPhrase.value;
  if (!text || !window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "en-US";
  u.rate = 0.6;
  window.speechSynthesis.speak(u);
}

async function startPronRecord() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    pronAudioChunks = [];
    const mime = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "audio/mp4";
    const mr = new MediaRecorder(stream, { mimeType: mime });
    mr.ondataavailable = (e) => {
      if (e.data.size) pronAudioChunks.push(e.data);
    };
    mr.start(250);
    pronMediaRecorder = mr;
    pronRecording.value = true;
    pronSeconds.value = 0;
    msg.value = "";
    pronTimer = setInterval(() => { pronSeconds.value++; }, 1000);
  } catch (err) {
    msg.value = "无法访问麦克风：" + (err?.name || "Error") + "。请检查浏览器权限设置。";
  }
}

async function stopPronRecord() {
  if (pronTimer) { clearInterval(pronTimer); pronTimer = null; }
  const mr = pronMediaRecorder;
  if (!mr) return;

  await new Promise((resolve) => {
    mr.onstop = resolve;
    mr.stop();
  });
  mr.stream?.getTracks?.().forEach((t) => t.stop());
  pronMediaRecorder = null;
  pronRecording.value = false;

  const chunks = [...pronAudioChunks];

  if (pronSeconds.value < 1 || chunks.length === 0) {
    msg.value = "录音时间过短，请至少录制 1 秒。";
    return;
  }

  const exp = expectedPhrase.value.trim();
  if (!exp) {
    msg.value = "请先输入对照句子";
    return;
  }

  const blob = new Blob(chunks, { type: mr.mimeType || "audio/webm" });

  if (pronRecordedUrl.value) URL.revokeObjectURL(pronRecordedUrl.value);
  pronRecordedUrl.value = URL.createObjectURL(blob);

  const fd = new FormData();
  fd.append("audio", blob, "speech.webm");
  fd.append("expected_text", exp);

  evaluating.value = true;
  msg.value = "";
  try {
    const data = await evaluatePronunciation(fd);
    pronResult.value = data;
    if (data.learning_profile) learningProfile.value = data.learning_profile;
    if (data.score != null) encourageForScore(data.score);
  } catch (err) {
    msg.value = "评分失败：" + (err?.response?.data?.error || err?.message || "未知错误");
  } finally {
    evaluating.value = false;
  }
}

onMounted(loadProfile);
onUnmounted(() => {
  if (pronTimer) clearInterval(pronTimer);
  if (pronMediaRecorder) {
    pronMediaRecorder.stop();
    pronMediaRecorder.stream?.getTracks?.().forEach((t) => t.stop());
  }
});
</script>
