export function roleLabel(role) {
  if (role === "admin") return "管理员";
  if (role === "parent") return "家长";
  if (role === "child") return "儿童";
  return role;
}

export function sceneLabel(scene) {
  const map = {
    kitchen: "厨房",
    supermarket: "超市",
    zoo: "动物园",
    bathroom: "卫生间",
    bedroom: "卧室",
    classroom: "教室",
  };
  return map[scene] || scene || "-";
}

export function emotionLabel(emotion) {
  const map = {
    happy: "开心",
    confused: "困惑",
    surprised: "惊讶",
    sad: "难过",
    neutral: "平静",
  };
  return map[emotion] || emotion || "-";
}

export function gestureLabel(gesture) {
  const map = {
    thumbs_up: "点赞",
    wave: "挥手",
    open_palm: "张开手掌",
    fist: "握拳",
    peace: "比耶",
    none: "无",
  };
  return map[gesture] || gesture || "-";
}

export function levelLabel(level) {
  const map = { beginner: "初级", intermediate: "中级", advanced: "高级" };
  return map[level] || level;
}

export function tierLabel(tier) {
  const map = { 1: "初", 2: "中", 3: "高" };
  return map[tier] || String(tier);
}
