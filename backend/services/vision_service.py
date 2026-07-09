"""摄像头帧 base64 → 场景（百度云或启发式）+ 情绪 / 手势（MediaPipe 优先，OpenCV 兜底）。"""
import base64
import time
from typing import Any

import cv2
import numpy as np

try:
    import mediapipe as mp
except Exception:
    mp = None

#默认视觉响应
_DEFAULT_VISION_RESPONSE = {
    "scene": "zoo",
    "emotion": "neutral",
    "gesture": "none",
    "scene_confidence": 0.0,
    "emotion_confidence": 0.0,
    "gesture_confidence": 0.0,
}

#视觉服务类
class VisionService:
    #是否有MediaPipe解决方案
    _has_mp_solutions = bool(mp is not None and hasattr(mp, "solutions"))
    #MediaPipe人脸Mesh
    _mp_face_mesh = (
        mp.solutions.face_mesh.FaceMesh(static_image_mode=True, max_num_faces=1, refine_landmarks=True)
        if _has_mp_solutions
        else None
    )
    #手部检测
    _mp_hands = (
        mp.solutions.hands.Hands(static_image_mode=True, max_num_hands=1, min_detection_confidence=0.5)
        if _has_mp_solutions
        else None
    )
    #手指中心x坐标
    _last_center_x: dict[str, tuple[float, float]] = {}
    #人脸级联分类器
    _face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    #眼睛级联分类器
    _eye_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")
    #微笑级联分类器
    _smile_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_smile.xml")

    #清理固定物品
    @staticmethod
    def _sanitize_fixed_items(items: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        #如果物品列表为空，则返回空列表
        if not items:
            return []
        #清理后的物品列表
        out: list[dict[str, Any]] = []
        #遍历前5个物品
        for it in items[:5]:
            #如果物品不是字典，则跳过
            if not isinstance(it, dict):
                continue
            #获取物品关键词
            kw = str(it.get("keyword", "")).strip()
            #如果关键词为空，则跳过
            if not kw:
                continue
            #添加物品到清理后的物品列表
            out.append({"keyword": kw, "score": float(it.get("score", 0)) or 0.0})
        #返回清理后的物品列表
        return out

    #分析图像
    @classmethod
    def analyze(
        cls,
        image_base64: str,
        user_key: str,
        manual_scene: str | None = None,
        *,
        affect_only: bool = False,
        fixed_scene: str | None = None,
        fixed_items: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        #解码图像
        frame = cls._decode_frame(image_base64)
        #如果图像为空，则返回默认视觉响应
        if frame is None:
            return dict(_DEFAULT_VISION_RESPONSE) | {"items": []}
        #如果只影响场景，则检测场景
        if affect_only:
            from services.scene_service import SceneService
            #获取固定场景
            scene = (fixed_scene or "").strip().lower()
            #如果固定场景不在支持的场景中，则设置为默认场景
            if scene not in SceneService.SUPPORTED_SCENES:
                scene = "zoo"
            #清理固定物品
            items = cls._sanitize_fixed_items(fixed_items)
            #设置场景数据
            scene_data = {"scene": scene, "confidence": 1.0, "items": items}
        else:
            scene_data = cls._detect_scene(frame, manual_scene)
        #检测情绪
        emotion_data = cls._detect_emotion(frame)   
        #检测手势
        gesture_data = cls._detect_gesture(frame, user_key)
        #返回视觉响应
        return {
            "scene": scene_data["scene"],
            "emotion": emotion_data["emotion"],
            "gesture": gesture_data["gesture"],
            "scene_confidence": scene_data["confidence"],
            "emotion_confidence": emotion_data["confidence"],
            "gesture_confidence": gesture_data["confidence"],
            "items": scene_data.get("items", []),
        }

    #解码图像
    @classmethod
    def _decode_frame(cls, image_base64: str) -> np.ndarray | None:
        #如果图像为空，则返回None
        if not image_base64:
            return None
        #如果图像base64包含逗号，则分割
        if "," in image_base64:
            image_base64 = image_base64.split(",", 1)[1]
        try:
            #解码图像
            binary = base64.b64decode(image_base64)
            #转换为numpy数组
            image = np.frombuffer(binary, np.uint8)
            #解码为BGR矩阵
            return cv2.imdecode(image, cv2.IMREAD_COLOR)
        except Exception:
            return None

    #检测场景
    @classmethod
    def _detect_scene(cls, frame: np.ndarray, manual_scene: str | None) -> dict[str, Any]:
        # 动态导入 SceneService
        from services.scene_service import SceneService
        # ==================== 情况1：用户手动指定了场景 ====================
        #如果手动场景在支持的场景中，则检测场景
        if manual_scene in SceneService.SUPPORTED_SCENES:
            # 调用百度云接口进行图像识别
            baidu_out = cls._detect_scene_baidu(frame)
            # 初始化物体列表
            items: list[dict[str, Any]] = []
            # 如果百度返回结果不为空
            if baidu_out is not None:
                try:
                    # 导入过滤函数（根据场景筛选物体）
                    from services.baidu_scene_client import filter_items_for_scene
                    # 从百度识别结果中取出 items，并根据场景过滤
                    items = filter_items_for_scene(
                        baidu_out.get("items", []) or [], manual_scene
                    )
                except Exception:
                    # 如果过滤出错，返回空列表
                    items = []
            return {"scene": manual_scene, "confidence": 1.0, "items": items}
        # ==================== 情况2：没有手动场景 or 不合法 ====================
         # 调用百度云识别
        baidu_out = cls._detect_scene_baidu(frame)
        # 如果百度返回结果不为空，则返回结果
        if baidu_out is not None:
            return baidu_out
    # ==================== 情况3：百度识别失败 ====================
    # 如果百度识别失败，则使用本地启发式算法（兜底方案）
        return cls._detect_scene_heuristic(frame)
    #本地启发式算法
    @staticmethod
    def _detect_scene_heuristic(frame: np.ndarray) -> dict[str, Any]:
        #将图像转换为HSV颜色空间
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        #分离HSV通道
        h, s, v = cv2.split(hsv)
        #计算绿色比例
        green_ratio = float(np.mean((h > 35) & (h < 85) & (s > 40)))
        #计算亮度比例
        bright_ratio = float(np.mean(v > 180))
        #计算暖色调比例
        warm_ratio = float(np.mean(((h < 25) | (h > 160)) & (s > 40)))
        #如果绿色比例大于0.23，则返回动物园
        if green_ratio > 0.23:
            return {"scene": "zoo", "confidence": min(0.99, 0.65 + green_ratio)}
        #如果亮度比例大于0.45，则返回超市
        if bright_ratio > 0.45:
            return {"scene": "supermarket", "confidence": min(0.99, 0.6 + bright_ratio / 2)}
        #如果暖色调比例大于0.22，则返回厨房
        if warm_ratio > 0.22:
            return {"scene": "kitchen", "confidence": min(0.99, 0.62 + warm_ratio)}
        #如果以上条件都不满足，则返回动物园
        return {"scene": "zoo", "confidence": 0.55}

    #检测百度云场景
    @classmethod
    def _detect_scene_baidu(cls, frame: np.ndarray) -> dict[str, Any] | None:
        # 导入 Flask 相关对象
        from flask import current_app, has_request_context

        try:
            # ==================== 1. 检查是否在 Flask 请求上下文中 ====================
            if not has_request_context():
                return None
            # 获取 Flask 配置
            cfg = current_app.config
            # ==================== 2. 是否启用百度识别 ====================
            if not cfg.get("BAIDU_SCENE_ENABLED"):
                return None
            # ==================== 3. 获取 API Key ====================
            ak = cfg.get("BAIDU_API_KEY") or ""
            sk = cfg.get("BAIDU_SECRET_KEY") or ""
            # 如果密钥不存在，直接返回
            if not ak or not sk:
                return None
            # ==================== 4. 图像编码（OpenCV → JPEG） ====================
            ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
            # 如果图像编码失败，直接返回
            if not ok:
                return None
            # ==================== 5. 调用百度接口 ====================
            from services.baidu_scene_client import recognize_scene_detail_from_image_jpeg_bytes
            # 发送图片（字节流）到百度
            detail = recognize_scene_detail_from_image_jpeg_bytes(ak, sk, bytes(buf))
            # 如果百度返回结果为空，则返回None
            if detail is None:
                return None
            # ==================== 6. 解析返回结果 ====================
            items = detail.get("items", []) or []
            return {
                "scene": detail["scene"],
                "confidence": float(detail["confidence"]),
                "items": items,
            }
        # ==================== 7. 异常处理 ====================
        except Exception as exc:
            if has_request_context():
                try:
                    current_app.logger.warning("baidu scene detection skipped: %s", exc)
                except Exception:
                    pass
            return None

    #检测情绪
    @classmethod
    def _detect_emotion(cls, frame: np.ndarray) -> dict[str, Any]:
        #如果MediaPipe不可用，则使用OpenCV兜底
        if cls._mp_face_mesh is None:
            return cls._detect_emotion_opencv(frame)
        #将图像转换为RGB颜色空间    
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        #处理人脸
        result = cls._mp_face_mesh.process(rgb)
        #如果没有人脸，则返回中性情绪
        if not result.multi_face_landmarks:
            return {"emotion": "neutral", "confidence": 0.5}
        #获取人脸关键点
        lm = result.multi_face_landmarks[0].landmark
        mouth_width = abs(lm[291].x - lm[61].x)
        mouth_open = abs(lm[13].y - lm[14].y)
        brow_raise = ((lm[70].y + lm[300].y) / 2) - ((lm[159].y + lm[386].y) / 2)
        eye_open = (abs(lm[145].y - lm[159].y) + abs(lm[374].y - lm[386].y)) / 2
        #如果嘴巴宽度大于0.16，嘴巴张开大于0.02，则返回高兴情绪
        if mouth_width > 0.16 and mouth_open > 0.02:
            return {"emotion": "happy", "confidence": 0.86}
        #如果嘴巴张开大于0.045，眼睛睁开大于0.022，则返回惊讶情绪
        if mouth_open > 0.045 and eye_open > 0.022:
            return {"emotion": "surprised", "confidence": 0.83}
        #如果眉毛抬起大于0.02，嘴巴张开小于0.03，则返回困惑情绪
        if brow_raise > 0.02 and mouth_open < 0.03:
            return {"emotion": "confused", "confidence": 0.8}
        #如果嘴巴宽度小于0.11，嘴巴张开小于0.016，则返回悲伤情绪
        if mouth_width < 0.11 and mouth_open < 0.016:
            return {"emotion": "sad", "confidence": 0.78}
        #如果以上条件都不满足，则返回中性情绪
        return {"emotion": "neutral", "confidence": 0.75}

    #使用OpenCV检测情绪 （MediaPipe不可用时的兜底方案）
    @classmethod
    def _detect_emotion_opencv(cls, frame: np.ndarray) -> dict[str, Any]:
        #将图像转换为灰度图像
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        #检测人脸
        faces = cls._face_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5)
        #如果有人脸，则检测眼睛和微笑
        if len(faces) > 0:
            #获取人脸坐标
            x, y, w, h = faces[0]
            #获取人脸区域
            roi = gray[y : y + h, x : x + w]
            #检测眼睛
            eyes = cls._eye_cascade.detectMultiScale(roi, scaleFactor=1.1, minNeighbors=6)
            #检测微笑
            smiles = cls._smile_cascade.detectMultiScale(roi, scaleFactor=1.7, minNeighbors=20)
            # 有笑容 → 开心
            if len(smiles) > 0:
                return {"emotion": "happy", "confidence": 0.76}
            # 两只眼睛 → 正常
            if len(eyes) >= 2:
                return {"emotion": "neutral", "confidence": 0.68}
            # 一只眼睛 → 困惑
            if len(eyes) == 1:
                return {"emotion": "confused", "confidence": 0.66}
            # 没检测到眼睛 → 可能低头或表情低落
            return {"emotion": "sad", "confidence": 0.64}
        # ==================== 没检测到人脸（兜底） ====================
        # 计算整张图亮度（平均像素值）
        bright = float(np.mean(gray))
        # 亮 → 惊讶
        if bright > 145:
            return {"emotion": "surprised", "confidence": 0.64}
        # 暗 → 悲伤
        if bright < 85:
            return {"emotion": "sad", "confidence": 0.62}
        # 中性
        return {"emotion": "neutral", "confidence": 0.6}

    #检测手势
    @staticmethod
    def _finger_open(lm, tip: int, pip: int) -> bool:
        #指尖低于指关节y坐标，则认为手指伸出（一根手指是不是“伸直/张开”的状态）
        return lm[tip].y < lm[pip].y

    @classmethod
    def _detect_gesture(cls, frame: np.ndarray, user_key: str) -> dict[str, Any]:
        #如果MediaPipe不可用，则使用OpenCV兜底
        if cls._mp_hands is None:
            return cls._detect_gesture_opencv(frame, user_key)
        #将图像转换为RGB颜色空间
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        # 使用 MediaPipe 处理图像，检测手
        result = cls._mp_hands.process(rgb)
        #如果没有人手，则返回空手势
        if not result.multi_hand_landmarks:
            return {"gesture": "none", "confidence": 0.5}
        #获取第一只手的关键点
        lm = result.multi_hand_landmarks[0].landmark
        #判断每个手指是否伸出
        thumb_up = lm[4].y < lm[3].y and lm[4].y < lm[2].y
        index_up = cls._finger_open(lm, 8, 6)
        middle_up = cls._finger_open(lm, 12, 10)
        ring_up = cls._finger_open(lm, 16, 14)
        pinky_up = cls._finger_open(lm, 20, 18)
        #点赞：只有拇指伸出
        if thumb_up and not index_up and not middle_up and not ring_up and not pinky_up:
            return {"gesture": "thumbs_up", "confidence": 0.86}
        #剪刀手：食指 + 中指
        if index_up and middle_up and not ring_up and not pinky_up:
            return {"gesture": "peace", "confidence": 0.83}
        #张开手：四指伸出
        if index_up and middle_up and ring_up and pinky_up:
            return {"gesture": "wave", "confidence": 0.82}
        #握拳：所有手指收起
        if not index_up and not middle_up and not ring_up and not pinky_up:
            return {"gesture": "fist", "confidence": 0.8}
        #如果以上条件都不满足，则返回空手势
        return {"gesture": "none", "confidence": 0.6}

    #使用OpenCV检测手势 （MediaPipe不可用时的兜底方案）
    @classmethod
    def _detect_gesture_opencv(cls, frame: np.ndarray, user_key: str) -> dict[str, Any]:
        #将图像转换为YCrCb颜色空间
        ycrcb = cv2.cvtColor(frame, cv2.COLOR_BGR2YCrCb)
        # 提取肤色区域（阈值范围）
        mask = cv2.inRange(ycrcb, (0, 133, 77), (255, 173, 127))
         # 去噪（高斯模糊）
        mask = cv2.GaussianBlur(mask, (7, 7), 0)
        # 形态学开运算（去小噪点）
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        # 查找轮廓
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        #如果找不到轮廓，则返回空手势
        if not contours:
            return {"gesture": "none", "confidence": 0.5}
        # 取最大轮廓（认为是手）
        contour = max(contours, key=cv2.contourArea)
        # 面积太小 → 忽略
        if cv2.contourArea(contour) < 2500:
            return {"gesture": "none", "confidence": 0.5}
        # 获取轮廓的边界矩形
        x, y, w, h = cv2.boundingRect(contour)
        # 凸包（手的外轮廓）
        hull = cv2.convexHull(contour, returnPoints=False)
        # 凸缺陷（手指之间的凹陷）
        defects = cv2.convexityDefects(contour, hull) if hull is not None and len(hull) > 3 else None
        # 计算手指间距（凹陷数量）
        finger_gaps = 0
        if defects is not None:
            for i in range(defects.shape[0]):
                s, e, f, d = defects[i, 0]
                # 三个关键点：起点、终点、凹点
                start = contour[s][0]
                end = contour[e][0]
                far = contour[f][0]
                # 三边长度（构成三角形）
                a = np.linalg.norm(end - start)
                b = np.linalg.norm(far - start)
                c = np.linalg.norm(end - far)
                if b == 0 or c == 0:
                    continue
                # 计算夹角（余弦定理）
                angle = np.degrees(np.arccos((b * b + c * c - a * a) / (2 * b * c)))
                if angle <= 85 and d > 9000:
                    finger_gaps += 1
        # 手指数量 ≈ 间隙 + 1
        finger_count = min(5, finger_gaps + 1)
        #判断是否在“挥手”（用户是否在移动手）
        center_x = x + w / 2
        now = time.time()
        last = cls._last_center_x.get(user_key)
        cls._last_center_x[user_key] = (center_x, now)
        # 如果短时间内左右移动 → 认为在挥手
        moved = bool(last and now - last[1] < 1.2 and abs(center_x - last[0]) > 35)
        # 四指伸出 → 挥手
        if finger_count >= 4:
            return {"gesture": "wave" if moved else "open_palm", "confidence": 0.74}
        # 两指伸出 → 剪刀手
        if finger_count == 2:
            return {"gesture": "peace", "confidence": 0.72}
        # 一指伸出 → 可能点赞或握拳
        if finger_count <= 1:
            # 手高/宽比 ≥ 1.25 且 在图像顶部35% → 点赞
            if h > 1.25 * w and y < frame.shape[0] * 0.35:
                return {"gesture": "thumbs_up", "confidence": 0.68}
            # 其他情况 → 握拳
            return {"gesture": "fist", "confidence": 0.7}
        # 如果以上条件都不满足，则返回空手势
        return {"gesture": "none", "confidence": 0.58}
