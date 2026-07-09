import { ref } from "vue";

const visible = ref(false);
const emoji = ref("");
const title = ref("");
const detail = ref("");
let hideTimer = null;

const ENCOURAGE_MAP = {
  dialogue_complete: {
    emoji: "🎉",
    title: "太棒啦！",
    detail: "你完成了一次完整的英语探险，真的超级厉害！",
  },
  dialogue_sent: {
    emoji: "👏",
    title: "真勇敢！",
    detail: "敢于开口说英语，AI老师为你竖起大拇指！👍",
  },
  pron_excellent: {
    emoji: "🌟",
    title: "哇！发音超赞！",
    detail: "简直和外国小朋友说得一样好！",
  },
  pron_good: {
    emoji: "💪",
    title: "很不错哦！",
    detail: "继续练习，你马上就能拿到满分啦！",
  },
  pron_fair: {
    emoji: "🌱",
    title: "加油加油！",
    detail: "每天练一练，小树苗很快就能长大！",
  },
  pron_poor: {
    emoji: "🤗",
    title: "没关系呀！",
    detail: "大声多读几遍，AI老师会一直陪着你的！",
  },
};

function showEncourage(type, customDetail) {
  const cfg = ENCOURAGE_MAP[type];
  if (!cfg) return;
  if (hideTimer) clearTimeout(hideTimer);
  emoji.value = cfg.emoji;
  title.value = cfg.title;
  detail.value = customDetail || cfg.detail;
  visible.value = true;
  hideTimer = setTimeout(() => {
    visible.value = false;
  }, 4000);
}

function encourageForScore(score) {
  if (score >= 90) showEncourage("pron_excellent", `你拿到了 ${score} 分，超级完美！🥇`);
  else if (score >= 70) showEncourage("pron_good", `你拿到了 ${score} 分，真棒，继续冲！🚀`);
  else if (score >= 50) showEncourage("pron_fair", `你拿到了 ${score} 分，多练习几次一定会更好！📈`);
  else showEncourage("pron_poor", `你拿到了 ${score} 分，别着急，跟着老师慢慢读！🐢`);
}

function dismissEncourage() {
  visible.value = false;
  if (hideTimer) clearTimeout(hideTimer);
}

export function useEncourage() {
  return {
    encourageVisible: visible,
    encourageEmoji: emoji,
    encourageTitle: title,
    encourageDetail: detail,
    showEncourage,
    encourageForScore,
    dismissEncourage,
  };
}
