"""gTTS 封装：文本 → MP3 Base64；相同文本命中内存缓存避免重复请求。"""
import base64
from io import BytesIO

from gtts import gTTS


_CACHE: dict[str, str] = {}
_CACHE_MIME = "audio/mpeg"

#生成TTS Base64
def generate_tts_base64(text: str, lang: str = "en") -> dict:
    #清理文本
    cleaned = (text or "").strip()
    #如果文本为空，则返回空字典
    if not cleaned:
        return {"ai_audio_base64": "", "ai_audio_mime": _CACHE_MIME}

    #获取缓存
    cached = _CACHE.get(cleaned)
    #如果缓存不为空，则返回缓存
    if cached is not None:
        return {"ai_audio_base64": cached, "ai_audio_mime": _CACHE_MIME}
    #创建字节流 
    buf = BytesIO()
    #写入字节流
    gTTS(text=cleaned, lang=lang).write_to_fp(buf)
    #编码为Base64
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    #缓存
    _CACHE[cleaned] = b64
    #返回Base64
    return {"ai_audio_base64": b64, "ai_audio_mime": _CACHE_MIME}
