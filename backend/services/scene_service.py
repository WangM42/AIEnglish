"""MVP 情景识别：把前端传入的关键词归一到受支持场景，真实项目可替换为 YOLO/CLIP 等分类器。"""
from typing import Dict

# 场景服务类
class SceneService:
    
    # 支持的场景集合
    SUPPORTED_SCENES = {
        "kitchen",      # 厨房
        "supermarket",  # 超市
        "zoo",          # 动物园
        "bathroom",     # 浴室
        "bedroom",      # 卧室
        "classroom",    # 教室
    }

    # 类方法（不需要实例化对象就可以调用）
    @classmethod
    def detect_scene(cls, hint: str | None) -> Dict[str, str]:
        
        # ---------------- 情况1：没有输入 ----------------
        if not hint:
            # 默认返回 zoo，置信度较低
            return {
                "scene": "zoo",
                "confidence": "0.55"
            }

        # ---------------- 情况2：有输入 ----------------
        # 去除前后空格 + 转小写（统一格式，方便匹配）
        normalized = hint.strip().lower()

        # ---------------- 精确匹配 ----------------
        if normalized in cls.SUPPORTED_SCENES:
            # 如果输入刚好是支持的场景之一
            return {
                "scene": normalized,
                "confidence": "0.90"   # 置信度高
            }

        # ---------------- 匹配失败 ----------------
        # 返回默认场景 zoo，但置信度稍高于空输入
        return {
            "scene": "zoo",
            "confidence": "0.60"
        }