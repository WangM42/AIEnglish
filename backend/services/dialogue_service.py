"""情景化对话调用 DeepSeek（OpenAI 兼容）。"""
import json
import random
import re

import requests
from flask import current_app

DEEPSEEK_UNAVAILABLE_TEXT = "未连接deepseek，请检查deepseek连接"

_PUNCT_RE = re.compile(r"[\s\.\!\?\,\;\:\"'`~\-\—\(\)\[\]]+")


def _normalize_for_match(text: str) -> str:
    """去标点/空格并转小写，便于判断两句 AI 回复是否实质相同。"""
    return _PUNCT_RE.sub("", (text or "").lower())

# 等级指令
LEVEL_INSTRUCTIONS = {
    # 初级：需要中文辅助，严格限制6个词以内
    "beginner": (
        "The child's English level is 初级 (beginner). STRICT output rules you MUST follow:\n"
        "1) The English part of your reply MUST be AT MOST 6 English words in TOTAL "
        "(count every English word, including short ones like 'a' / 'is' / 'it'). "
        "Use CEFR A1, the most common kid words (cat, dog, red, big, yummy, look, "
        "this, that, it is ...). Keep it 1 short sentence or 1 sentence + 1 tiny question.\n"
        "2) Write ALL the English first. Then, at the VERY END of the whole reply, "
        "append exactly ONE Chinese translation block in the exact format ` (中文：...)`. "
        "The Chinese is a simple, natural translation of the WHOLE English part.\n"
        "3) HARD FORMAT: `<English ≤6 words> (中文：<中文翻译>)` — the `(中文：...)` block "
        "MUST appear ONLY ONCE and ONLY at the very end. Do NOT put any English, punctuation, "
        "emoji, or other content after the `(中文：...)` block. Do NOT split the reply into "
        "multiple English sentences each followed by their own `(中文：...)` block.\n"
        "4) No extra lines, no bullets, no romanization, no emojis.\n"
        "Good example:  `Look! A cat. Is it soft? (中文：看！一只猫。它软吗？)`\n"
        "Bad example (forbidden, Chinese in the middle): "
        "`Look! A cat. (中文：看！一只猫。) Is it soft?`"
    ),
    # 中级：纯英文，限制12个词以内
    "intermediate": (
        "The child's English level is 中级 (intermediate). STRICT output rules you MUST follow:\n"
        "1) The reply MUST be AT MOST 12 English words in TOTAL. Use CEFR A2-B1, "
        "short natural sentences with one simple follow-up question.\n"
        "2) DO NOT include any Chinese characters, pinyin, or translation. Output English only.\n"
        "Example: `That's a cute dog. What color is it?`"
    ),
    # 高级：纯英文，无词数限制
    "advanced": (
        "The child's English level is 高级 (advanced). Use CEFR B1, 3-5 richer but still "
        "child-friendly sentences; encourage slightly longer answers with a thoughtful question. "
        "DO NOT include any Chinese characters or pinyin. Output English only."
    ),
}

# 难度等级指令
TIER_INSTRUCTIONS = {
    # 初：保持任务非常简单，大量重复和表扬
    1: "Difficulty tier 初: keep tasks very easy, lots of repetition and praise.",
    # 中：适度挑战，混合已知和新短语
    2: "Difficulty tier 中: moderate challenge, mix known and new phrases.",
    # 高：轻轻拉伸，混合新短语和短角色扮演扭曲
    3: "Difficulty tier 高: stretch gently with new phrases and short role-play twists.",
}

# 限制AI生成回复的最大Token数量
LEVEL_MAX_TOKENS = {"beginner": 80, "intermediate": 80, "advanced": 200}
# 中文正则表达式
_CHINESE_RE = re.compile(r"[\u4e00-\u9fff]")
# 英文单词正则表达式
_ENGLISH_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\-]*")

# 统计英文单词数量
def _count_english_words(text: str) -> int:
    return len(_ENGLISH_WORD_RE.findall(text or ""))

#从文本中移除所有中文字符及相关内容，保留纯英文部分
def _strip_chinese(text: str) -> str:
    # 如果文本为空，则返回空字符串
    if not text:
        return text
    # 移除所有中文字符及相关内容
    cleaned = re.sub(r"[\(（][^)）]*[\u4e00-\u9fff][^)）]*[\)）]", "", text)
    # 移除所有中文字符
    cleaned = _CHINESE_RE.sub("", cleaned)
    # 移除所有多余空白
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" \t\n\r,.;:，。；：")
    # 返回清理后的文本
    return cleaned


# 初级：需要中文辅助，严格限制6个词以内
_BEGINNER_ZH_BLOCK_RE = re.compile(r"[\(（]\s*中文\s*[:：]\s*([^)）]*)[\)）]")


def _has_beginner_chinese_hint(text: str) -> bool:
    """beginner 要求末尾带 `(中文：...)` 辅助。"""
    return bool(_BEGINNER_ZH_BLOCK_RE.search(text or ""))

# 规整 beginner 输出：抽出所有 `(中文：...)` 块、清掉散落的中文，统一拼回到末尾。
def _normalize_beginner_chinese(text: str) -> str:
    if not text:
        return text
    chinese_parts: list[str] = []

    def _grab(m: re.Match) -> str:
        zh = (m.group(1) or "").strip()
        if zh:
            chinese_parts.append(zh)
        return ""

    english_only = _BEGINNER_ZH_BLOCK_RE.sub(_grab, text)
    # 去掉散落的中文字符，避免 AI 把中文混在英文句子里
    english_only = _CHINESE_RE.sub("", english_only)
    # 清理多余空白与悬空标点（不动结尾的 . ? !）
    english_only = re.sub(r"\s{2,}", " ", english_only).strip(" \t\n\r,;:，。；：、")
    # 如果中文部分列表为空，则返回英文部分
    if not chinese_parts:
        return english_only
    # 合并中文部分
    merged = "".join(chinese_parts).strip(" 　,;:，。；：、")
    # 如果合并后的中文部分为空，则返回英文部分
    if not merged:
        return english_only
    # 如果英文部分为空，则返回中文部分
    if not english_only:
        return f"(中文：{merged})"
    # 返回合并后的文本
    return f"{english_only} (中文：{merged})"

# 按 . / ! / ? 切分英文句子，保留末尾标点。
_ENGLISH_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
# 按 。/ ！/ ？ 切分中文句子（保留末尾标点）。
_CHINESE_SENTENCE_RE = re.compile(r"[^。！？\n]+[。！？]?")


def _split_english_sentences(text: str) -> list[str]:
    raw = (text or "").strip()
    if not raw:
        return []
    return [p.strip() for p in _ENGLISH_SENTENCE_SPLIT_RE.split(raw) if p.strip()]


def _split_chinese_sentences(text: str) -> list[str]:
    raw = (text or "").strip()
    if not raw:
        return []
    return [s.strip() for s in _CHINESE_SENTENCE_RE.findall(raw) if s.strip()]


def _truncate_to_english_words(text: str, limit: int) -> tuple[str, int]:
    """按句号/问号/感叹号边界把英文截断到 ≤ limit 个词。

    返回 ``(truncated_text, kept_sentence_count)``。优先保留尽可能多的完整句子；
    如果第一句话本身就超过 limit，则在该单句内按词截断并补一个合适的句末标点，
    避免出现「The bed is big Can you?」这种把两句话强行拼在一起的破碎输出。
    """
    if limit <= 0 or not (text or "").strip():
        return "", 0

    sentences = _split_english_sentences(text)
    if not sentences:
        return text.strip(), 0

    kept: list[str] = []
    used = 0
    for sent in sentences:
        n = _count_english_words(sent)
        if n == 0:
            continue
        if used + n > limit:
            break
        kept.append(sent)
        used += n
        if used >= limit:
            break

    if kept:
        return " ".join(kept), len(kept)

    # 第一句本身就超长 → 在该单句内按词截断，并补一个合理的句末标点
    first = sentences[0]
    words = _ENGLISH_WORD_RE.findall(first)[:limit]
    if not words:
        return first, 1
    tail = "?" if first.rstrip().endswith("?") else "."
    return " ".join(words) + tail, 1


def _truncate_chinese_to_sentences(text: str, n: int) -> str:
    """按 。/ ！/ ？ 切句，保留前 n 个中文句子，使中文与已截断的英文对齐。"""
    if n <= 0:
        return ""
    parts = _split_chinese_sentences(text)
    if not parts:
        return (text or "").strip()
    return "".join(parts[:n])

# 强制执行不同难度级别的格式和内容规则，确保AI输出符合预期标准
def _enforce_level_rules(content: str, level_key: str) -> tuple[str, bool]:
    text = (content or "").strip()
    if not text:
        return text, True

    if level_key == "beginner":
        text = _normalize_beginner_chinese(text)
        violated = not _has_beginner_chinese_hint(text)
        english_part = re.sub(r"[\(（][^)）]*[\)）]", "", text)
        if _count_english_words(english_part) > 6:
            violated = True
        return text, violated

    # 中/高级：剔除潜在中文
    cleaned = _strip_chinese(text)
    if level_key == "intermediate":
        if _count_english_words(cleaned) > 12:
            return cleaned, True
    return cleaned, False

#将识别出的物品列表格式化为易读的字符串，提取关键词、去重、限制数量
def _format_recognized_items(items: list[dict] | None) -> str:
    # 如果物品列表为空，则返回空字符串
    if not items:
        # 返回空字符串
        return ""
    # 初始化已处理关键词集合
    seen: set[str] = set()
    # 初始化关键词列表
    names: list[str] = []
    # 遍历物品列表
    for it in items:
        # 获取物品的关键词
        kw = (it.get("keyword") or "").strip() if isinstance(it, dict) else str(it).strip()
        # 如果关键词为空或已处理，则跳过
        if not kw or kw in seen:
            continue
        # 添加关键词到已处理集合
        seen.add(kw)
        # 添加关键词到关键词列表
        names.append(kw)
        # 如果关键词列表长度大于等于5，则跳出循环
        if len(names) >= 5:
            break
    # 返回关键词列表，用逗号分隔
    return ", ".join(names)

# 儿童英语口语陪练：generate_reply 为对外主入口。
class DialogueService:
    # 返回未连接deepseek的回复
    @staticmethod
    def _unavailable_reply() -> dict[str, str]:
        return {
            "ai_text": DEEPSEEK_UNAVAILABLE_TEXT,
            "pronunciation_feedback": "",
        }

    # 构建系统提示词
    @staticmethod
    def build_system_prompt(
        scene: str,
        emotion: str,
        gesture: str,
        english_level: str,
        difficulty_tier: int,
        variety_seed: int,
        history_summary: str,
        recognized_items: str = "",
        forbidden_lines: list[str] | None = None,
        extra_jitter: str = "",
    ) -> str:
        level_key = english_level if english_level in LEVEL_INSTRUCTIONS else "beginner"
        tier = difficulty_tier if difficulty_tier in TIER_INSTRUCTIONS else 1
        # 初始化物品行
        items_line = ""
        if recognized_items:
            if level_key == "beginner":
                # 初级：只关注一个物品
                items_line = (
                    f"Objects the child just showed the camera: {recognized_items}. "
                    "Talk ONLY about one of these objects. Name it in English with a very simple sentence "
                    "(e.g. 'Look! A cat.' / 'It is red.'), then ask one tiny question about it. "
                )
            else:
                # 中/高级：关注多个物品
                items_line = (
                    f"Objects the child just showed the camera: {recognized_items}. "
                    "Build your reply around one or two of these objects, using them naturally in the "
                    "current scene role-play. "
                )

        forbidden_block = ""
        if forbidden_lines:
            bullets = "\n".join(f"- {s}" for s in forbidden_lines)
            forbidden_block = (
                "\nSTRICT ANTI-REPETITION: You MUST NOT repeat, paraphrase, or re-use any of "
                "the following sentences you already said. Write something clearly different "
                "(new words, new sentence pattern, and a DIFFERENT question):\n"
                f"{bullets}\n"
            )

        jitter_line = f" Creativity hint: {extra_jitter}." if extra_jitter else ""
        # 返回系统提示词
        return (
            "You are an AI English speaking coach for children aged 6-10. "
            f"Current scene: {scene}. User emotion: {emotion}. User gesture: {gesture}. "
            f"{items_line}"
            f"{LEVEL_INSTRUCTIONS[level_key]} {TIER_INSTRUCTIONS[tier]} "
            f"Variety seed {variety_seed}: vary your lines, questions, and examples so every reply "
            "feels fresh. Never copy a sentence or question you used before in this session. "
            "Each new reply MUST use at least one different verb, adjective or question pattern "
            "compared with your previous reply."
            f"{jitter_line} "
            "Use warm tone and gentle encouragement. If the user makes mistakes, correct briefly in simple English. "
            "Always stay in the current scene role-play."
            f"{forbidden_block}\n"
            f"Recent conversation (for context, may be empty):\n{history_summary}"
        )
    # 随机提示词
    _JITTER_HINTS = (
        "start with an exclamation",
        "open with a friendly greeting",
        "describe a color or size",
        "describe a sound or feeling",
        "pretend you are excited",
        "ask about number or count",
        "ask what the child likes",
        "use a different verb than last time",
        "compare two things",
        "start with 'Look!' or 'Wow!'",
    )
    # 生成回复
    @classmethod
    def generate_reply(
        cls,
        scene: str,
        emotion: str,
        gesture: str,
        user_text: str,
        english_level: str = "beginner",
        difficulty_tier: int = 1,
        variety_seed: int | None = None,
        prior_turns: list[dict[str, str]] | None = None,
        recognized_items: list[dict] | list[str] | None = None,
    ) -> dict[str, str]:
        # 初始化随机种子
        seed = variety_seed if variety_seed is not None else random.randint(1, 10_000)
        # 初始化历史对话列表
        prior_turns = prior_turns or []
        # 获取最近8条对话
        recent = prior_turns[-8:]
        # 初始化历史对话摘要
        lines = [
            f"{t.get('role', '')}: {(t.get('content') or '').strip()}"
            for t in recent
            if (t.get("content") or "").strip()
        ]
        history_summary = "\n".join(lines) if lines else "(none)"
        # 格式化识别出的物品
        items_str = _format_recognized_items(recognized_items)
        # 初始化先前AI回复列表
        prior_ai_lines: list[str] = []
        prior_ai_norm: set[str] = set()
        # 遍历先前对话
        for t in prior_turns:
            if t.get("role") == "assistant":
                c = (t.get("content") or "").strip()
                if c:
                    prior_ai_lines.append(c)
                    prior_ai_norm.add(_normalize_for_match(c))
        # 获取DeepSeek API密钥
        api_key = current_app.config.get("DEEPSEEK_API_KEY", "")
        # 获取DeepSeek API基址
        api_base = current_app.config.get("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1").rstrip("/")
        # 获取DeepSeek模型
        model = current_app.config.get("DEEPSEEK_MODEL", "deepseek-chat")

        if not api_key:
            return DialogueService._unavailable_reply()
        # 获取等级
        level_key = english_level if english_level in LEVEL_INSTRUCTIONS else "beginner"
        # 定义内部调用函数
        def _call(temperature: float, jitter: str, extra_forbidden: list[str] | None = None) -> str | None:
            # 获取先前6条对话
            forbidden = prior_ai_lines[-6:]
            # 如果额外禁止列表不为空，则添加到禁止列表
            if extra_forbidden:
                forbidden = forbidden + [s for s in extra_forbidden if s and s not in forbidden]
            system = cls.build_system_prompt(
                scene,
                emotion,
                gesture,
                english_level,
                difficulty_tier,
                seed,
                history_summary,
                recognized_items=items_str,
                forbidden_lines=forbidden,
                extra_jitter=jitter,
            )
            # 初始化消息列表
            messages = [{"role": "system", "content": system}]
            # 遍历最近对话
            for t in recent:
                # 获取角色
                r = t.get("role")
                # 获取内容
                c = (t.get("content") or "").strip()
                # 如果角色为user或assistant且内容不为空，则添加到消息列表
                if r in ("user", "assistant") and c:
                    messages.append({"role": r, "content": c})
            # 添加用户文本到消息列表
            messages.append({"role": "user", "content": user_text})
            # 初始化payload
            payload = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": LEVEL_MAX_TOKENS.get(level_key, 90),
                "frequency_penalty": 0.8,
                "presence_penalty": 0.6,
            }
            # 尝试发送请求
            try:
                response = requests.post(
                    f"{api_base}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    data=json.dumps(payload),
                    timeout=25,
                )   
                # 如果请求失败，则抛出异常
                response.raise_for_status()
                # 获取响应数据
                data = response.json()
                # 获取choices
                choices = data.get("choices") or []
                # 如果choices为空，则记录日志并返回None
                if not choices:
                    current_app.logger.warning("DeepSeek chat: empty choices in response")
                    return None
                # 获取消息
                msg = choices[0].get("message") if isinstance(choices[0], dict) else None
                # 获取原始内容
                raw = (msg.get("content") if isinstance(msg, dict) else None) or ""
                # 返回原始内容
                return raw.strip() or None
            except Exception as exc:
                current_app.logger.exception("DeepSeek chat failed: %s", exc)
                return None

        # 初始化基础温度
        base_temp = 0.85 if level_key == "beginner" else 0.95
        # 生成回复
        content = _call(base_temp, random.choice(cls._JITTER_HINTS))
        # 如果内容不为空且与先前AI回复匹配，则记录日志并重试
        if content and _normalize_for_match(content) in prior_ai_norm:
            current_app.logger.info("DeepSeek chat: duplicate reply detected, retrying with higher temperature")
            # 重试
            content = _call(
                min(1.3, base_temp + 0.3),
                random.choice(cls._JITTER_HINTS),
                extra_forbidden=[content],
            ) or content
        # 如果内容为空，则返回未连接deepseek的回复
        if not content:
            return DialogueService._unavailable_reply()

        # 按等级强制后处理；若违规，给 DeepSeek 一次重试机会
        processed, violated = _enforce_level_rules(content, level_key)
        if violated:
            current_app.logger.info(
                "DeepSeek chat: level constraint violated (level=%s), retrying",
                level_key,
            )
            retry = _call(
                min(1.1, base_temp + 0.1),
                random.choice(cls._JITTER_HINTS),
                extra_forbidden=[content],
            )   
            if retry:
                processed2, violated2 = _enforce_level_rules(retry, level_key)
                # 只要重试后没比原来更差就采用；否则保留处理过的原回复
                if not violated2 or (
                    level_key == "intermediate"
                    and _count_english_words(processed2) <= _count_english_words(processed)
                ):
                    processed = processed2

        # 硬截断兜底：beginner ≤ 6 词 + 末尾中文块；intermediate ≤ 12 词
        if level_key == "beginner":
            processed = _normalize_beginner_chinese(processed)
            english_part = re.sub(r"[\(（][^)）]*[\)）]", "", processed)
            if _count_english_words(english_part) > 6:
                truncated_en, kept_n = _truncate_to_english_words(english_part, 6)
                m = _BEGINNER_ZH_BLOCK_RE.search(processed)
                zh_full = (m.group(1).strip() if m else "").strip(" 　,;:，。；：、")
                # 让中文也对齐到保留下来的英文句子数，避免「英文 1 句 / 中文 2 句」的错位
                zh_aligned = _truncate_chinese_to_sentences(zh_full, kept_n) if zh_full else ""
                processed = f"{truncated_en} (中文：{zh_aligned})" if zh_aligned else truncated_en
        elif level_key == "intermediate" and _count_english_words(processed) > 12:
            processed, _ = _truncate_to_english_words(processed, 12)
        # 返回回复
        return {
            "ai_text": processed,
            "pronunciation_feedback": "Keep your voice clear and stress the important words.",
        }
