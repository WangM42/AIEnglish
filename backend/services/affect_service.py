"""MVP 表情与手势规整：仅把前端/SDK 传入的 hint 校验到白名单，后续可接入真实模型。"""
from typing import Dict


class AffectService:
    ALLOWED_EMOTIONS = {"happy", "neutral", "sad", "surprised", "confused"}
    ALLOWED_GESTURES = {"wave", "thumbs_up", "point", "none"}

    @classmethod
    def analyze(cls, emotion_hint: str | None, gesture_hint: str | None) -> Dict[str, str]:
        emotion = (emotion_hint or "neutral").strip().lower()
        gesture = (gesture_hint or "none").strip().lower()
        if emotion not in cls.ALLOWED_EMOTIONS:
            emotion = "neutral"
        if gesture not in cls.ALLOWED_GESTURES:
            gesture = "none"
        return {"emotion": emotion, "gesture": gesture}
