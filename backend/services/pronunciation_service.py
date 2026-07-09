"""发音评测：Whisper 转写（云端优先，本地兜底）+ 与期望句比对打分 / 弱词。"""
import io
import os
import re
import tempfile
from difflib import SequenceMatcher
from typing import Any

import requests
from flask import current_app



#规范化文本
def _normalize_text(s: str) -> str:
    #转换为小写并去除空白字符
    s = s.lower().strip()
    #移除非字母数字和单引号以外的字符
    s = re.sub(r"[^a-z0-9\s']", "", s)
    return re.sub(r"\s+", " ", s)

#单词级别比较
def _word_level_compare(expected: str, spoken: str) -> list[dict]:
    #规范化文本
    exp_words = _normalize_text(expected).split()
    spk_words = _normalize_text(spoken).split()
    #创建序列匹配器
    sm = SequenceMatcher(None, exp_words, spk_words)
    #初始化匹配索引集合
    matched_indices: set[int] = set()
    #遍历序列匹配器
    for tag, i1, i2, _, _ in sm.get_opcodes():
        #如果标签为相等，则更新匹配索引集合
        if tag == "equal":
            matched_indices.update(range(i1, i2))
    #返回单词级别比较结果
    return [{"word": w, "match": (i in matched_indices)} for i, w in enumerate(exp_words)]


#基于整句相似度打分
def _score_from_text(expected: str, spoken: str) -> tuple[int, list[str], list[dict]]:
    #规范化文本
    exp = _normalize_text(expected)
    spk = _normalize_text(spoken)
    if not exp:
        return 50, [], []
    #计算相似度
    ratio = SequenceMatcher(None, exp, spk).ratio()
    score = int(round(ratio * 100))
    #单词级别比较
    word_details = _word_level_compare(expected, spoken)
    #获取弱词列表
    weak = [wd["word"] for wd in word_details if not wd["match"] and len(wd["word"]) > 1]
    #返回分数、弱词列表和逐词命中详情
    return score, weak[:8], word_details


#拼装给孩子的鼓励式反馈
def _build_explanation(score: int, expected: str, transcript: str, weak: list[str]) -> str:
    #初始化提示列表
    parts: list[str] = []
    #根据分数添加提示
    if score >= 90:
        parts.append("非常棒！你的发音几乎完美。")
    elif score >= 70:
        parts.append("不错！大部分单词读得很准确，还有一些小地方可以再改进。")
    elif score >= 50:
        parts.append("继续加油！部分单词需要重点练习。")
    else:
        parts.append("别灰心，多听几遍示范再跟读，你一定可以的！")
    #如果期望文本不为空，则添加示范朗读
    if expected:
        parts.append(f"示范朗读：「{expected}」")
    #如果弱词列表不为空，则添加需重点练习的单词
    if weak:
        tips = "、".join(weak[:5])
        parts.append(f"需重点练习的单词：{tips}。请放慢速度，注意每个音节的发音。")
    #如果未能识别到有效语音，则添加提示
    if not transcript:
        parts.append("提示：未能识别到有效语音，请靠近麦克风清晰朗读。")
    #返回拼装后的提示
    return " ".join(parts)


#基础 Whisper 参数
_BASE_WHISPER_KWARGS: dict[str, Any] = {
    "fp16": False,
    "temperature": 0,
    "task": "transcribe",
    "condition_on_previous_text": False,
    "no_speech_threshold": 1.0,
}

#通过 OpenAI Whisper API 转写
def _transcribe_via_openai(audio_bytes: bytes, filename: str, is_en_primary: bool, prompt: str) -> str:
    #获取 OpenAI API 密钥
    api_key = current_app.config.get("OPENAI_API_KEY", "")
    if not api_key:
        return ""
    #获取 OpenAI API 基础 URL
    api_base = current_app.config.get("OPENAI_API_BASE", "https://api.openai.com/v1").rstrip("/")
    #尝试转写
    try:
        #创建文件对象
        files = {"file": (filename or "audio.webm", io.BytesIO(audio_bytes), "application/octet-stream")}
        #创建数据对象
        data = {"model": "whisper-1", "temperature": "0"}
        #如果提示不为空，则添加提示
        if prompt:
            data["prompt"] = prompt
        #如果英语为主，则添加语言
        if is_en_primary:
            data["language"] = "en"
        #发送请求
        r = requests.post(
            f"{api_base}/audio/transcriptions",
            headers={"Authorization": f"Bearer {api_key}"},
            files=files,
            data=data,
            timeout=20,
        )
        #如果请求失败，则抛出异常
        r.raise_for_status()
        #返回转写结果
        return (r.json().get("text") or "").strip()
    except Exception as exc:
        #记录错误日志
        current_app.logger.warning("whisper api transcription failed: %s", exc)
        return ""

#获取本地 Whisper 模型
def _get_local_whisper_model():
    #获取缓存模型
    cached = getattr(_get_local_whisper_model, "_model", None)
    #如果缓存模型不为空，则返回缓存模型
    if cached is not None:
        return cached
    #尝试加载本地 Whisper 模型
    try:
        import whisper  # type: ignore
        #获取模型名称
        model_name = current_app.config.get("WHISPER_MODEL", "base")
        #加载模型
        cached = whisper.load_model(model_name)
        #缓存模型
        _get_local_whisper_model._model = cached  # type: ignore[attr-defined]
        #返回缓存模型
        return cached
    except Exception as exc:
        #记录错误日志
        current_app.logger.warning("local whisper unavailable: %s", exc)
        return None

#通过本地 Whisper 模型转写
def _transcribe_via_local(audio_bytes: bytes, filename: str, is_en_primary: bool, prompt: str) -> str:
    #获取本地 Whisper 模型
    model = _get_local_whisper_model()
    #如果模型为空，则返回空字符串
    if model is None:
        return ""
    #获取文件后缀
    suffix = ".webm" if "webm" in (filename or "") else ".wav"
    #创建临时文件
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as f:
        #写入音频数据
        f.write(audio_bytes)
        #获取临时文件路径
        path = f.name
    #尝试转写
    try:
        #创建基础 Whisper 参数
        first_kwargs = dict(_BASE_WHISPER_KWARGS)
        #如果英语为主，则添加语言
        if is_en_primary:
            first_kwargs["language"] = "en"
        #如果提示不为空，则添加提示
        if prompt:
            first_kwargs["initial_prompt"] = prompt
        #转写
        first_txt = (model.transcribe(path, **first_kwargs).get("text") or "").strip()
        #如果转写结果不为空，则返回转写结果
        if first_txt:
            return first_txt
        # 英语为主的首次转写为空时，放宽语言约束再试一次
        return (model.transcribe(path, **_BASE_WHISPER_KWARGS).get("text") or "").strip()
    except Exception as exc:
        #记录错误日志
        current_app.logger.warning("local whisper transcription failed: %s", exc)
        return ""
    finally:
        #删除临时文件
        try:
            os.unlink(path)
        except OSError:
            #记录错误日志
            pass

#语音转写入口
def transcribe_audio(audio_bytes: bytes, filename: str, mode: str = "default") -> str:
    #获取是否英语为主
    is_en_primary = mode == "en_primary"
    #获取提示
    prompt = (
        "Transcribe primarily in English. If a few Chinese words are spoken, keep them."
        if is_en_primary
        else ""
    )
    #通过 OpenAI Whisper API 转写
    api_txt = _transcribe_via_openai(audio_bytes, filename, is_en_primary, prompt)
    #如果转写结果不为空，则返回转写结果
    if api_txt:
        return api_txt
    #通过本地 Whisper 模型转写
    return _transcribe_via_local(audio_bytes, filename, is_en_primary, prompt)


#解析转写引擎
def _resolve_engine(transcript: str) -> str:
    #如果 OpenAI API 密钥不为空，则返回 OpenAI Whisper API
    if current_app.config.get("OPENAI_API_KEY"):
        return "whisper_api"
    #如果转写结果为空，则尝试使用本地 Whisper 模型
    if not transcript:
        try:
            import whisper  # noqa: F401
            #返回本地 Whisper 模型
            return "local_whisper"
        except Exception:
            #返回相似度只计算
            return "similarity_only"
    #返回本地或回退
    return "local_or_fallback"


#发音评测主入口
def evaluate_pronunciation(audio_bytes: bytes, filename: str, expected_text: str) -> dict[str, Any]:
    #获取期望文本
    expected_text = (expected_text or "").strip()
    #通过语音转写入口转写
    transcript = transcribe_audio(audio_bytes, filename)
    #如果转写结果为空，且期望文本为空，则返回空字典
    if not transcript and not expected_text:
        return {
            "transcript": "",
            "score": 0,
            "demo_reading": "",
            "explanation": "未识别到语音，请靠近麦克风再试。",
            "weak_words": [],
            "word_details": [],
            "engine": "none",
        }
    #通过整句相似度打分
    score, weak, word_details = _score_from_text(expected_text, transcript or "")
    #如果转写结果为空，则扣分
    if not transcript:
        # 没识别到语音时，哪怕期望句很短也应明显扣分
        score = max(0, score - 30)
    #返回发音评测结果
    return {
        "transcript": transcript,
        "score": score,
        "demo_reading": expected_text or transcript,
        "explanation": _build_explanation(score, expected_text, transcript, weak),
        "weak_words": weak,
        "word_details": word_details,
        "engine": _resolve_engine(transcript),
    }
