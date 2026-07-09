"""百度云通用物体识别 advanced_general，将识别结果映射为口语训练场景 slug。"""
from __future__ import annotations

import base64
import logging
import threading
import time
from typing import Any
import requests

logger = logging.getLogger(__name__)

_token_lock = threading.Lock()
_cached_token: str | None = None
_cached_expires_at: float = 0.0

TOKEN_URL = "https://aip.baidubce.com/oauth/2.0/token"
ADVANCED_GENERAL_URL = "https://aip.baidubce.com/rest/2.0/image-classify/v2/advanced_general"

# keyword / root / 百科描述 中命中则视为属于对应场景。
# 这些 hints 同时被用于：① 将 advanced_general 结果打分到场景桶；② 过滤"不属于当前场景的物品"。
_ZOO_HINTS = (
    "动物", "兽", "鸟", "鱼", "虫",
    "狗", "犬", "猫", "狮", "虎", "熊", "猴", "鹿", "象", "马", "牛", "羊", "猪", "鸡", "鸭", "鹅",
    "熊猫", "长颈鹿", "斑马", "爬行", "两栖", "水族", "动物园", "宠物",
    "兔", "蛇", "海龟", "乌龟", "企鹅", "袋鼠", "狐狸", "狼", "松鼠",
    "鲸", "豚", "鲨", "蝴蝶", "蜻蜓", "蜜蜂", "蚂蚁",
    "animal", "zoo", "bird", "fish", "cat", "dog", "lion", "tiger", "monkey", "panda",
    "horse", "cow", "sheep", "pig", "rabbit",
)
_KITCHEN_HINTS = (
    "厨房", "灶", "锅", "碗", "盘", "杯", "勺", "筷", "叉", "刀叉",
    "冰箱", "微波炉", "烤箱", "抽油烟机", "水槽", "菜刀", "砧板", "餐具", "炊具", "料理",
    "食材", "食物", "食品", "调料",
    # 常见食物/果蔬，帮助把「苹果/面包/蛋糕」这类物品归到 kitchen
    "菜", "肉", "蛋", "面", "饭", "汤", "粥", "粉", "饺子", "包子", "馒头", "面包", "蛋糕", "披萨", "三明治", "汉堡",
    "水果", "蔬菜", "苹果", "香蕉", "橙子", "橘子", "葡萄", "西瓜", "草莓", "梨", "桃", "菠萝", "柠檬",
    "西红柿", "番茄", "黄瓜", "土豆", "胡萝卜", "玉米", "茄子", "豆", "米",
    "牛奶", "奶", "果汁",
    "kitchen", "food", "fruit", "vegetable", "bread", "cake", "pizza", "sandwich", "burger",
    "apple", "banana", "orange", "grape", "milk", "egg", "rice", "noodle", "soup",
    "refrigerator", "stove",
)
_SUPER_HINTS = (
    "超市", "商场", "便利", "货架", "购物车", "收银", "商品",
    "零食", "饮料", "包装", "日用品", "购物袋", "购物篮",
    "纸巾", "洗发水", "牙膏", "牙刷", "洗衣", "清洁", "卫生纸",
    "饼干", "薯片", "巧克力", "糖果", "糖", "口香糖",
    "可乐", "汽水", "矿泉水", "酸奶",
    "supermarket", "grocery", "shelf", "snack", "drink", "bottle", "can",
    "chips", "chocolate", "candy", "cola", "yogurt",
)
_BATHROOM_HINTS = (
    "卫生间", "厕所", "洗手间", "浴室", "盥洗", "马桶", "坐便", "蹲便", "小便池",
    "浴缸", "浴盆", "淋浴", "花洒", "喷头", "浴帘", "地漏",
    "洗手池", "洗脸盆", "洗漱台", "浴室柜", "镜柜", "浴巾", "毛巾架", "皂液", "漱口杯",
    "浴霸", "排气扇", "防滑垫", "马桶刷",
    "bathroom", "restroom", "toilet", "wc", "bathtub", "shower", "sink", "faucet", "towel rack",
    "soap", "shampoo", "toothbrush holder",
)
_BEDROOM_HINTS = (
    "卧室", "主卧", "次卧", "睡房", "床", "床垫", "枕头", "枕芯", "被子", "被褥",
    "床单", "被套", "毯子", "凉席", "蚊帐", "床头柜", "床头灯", "衣柜", "衣帽间",
    "梳妆台", "穿衣镜", "落地灯", "窗帘", "飘窗", "睡衣", "拖鞋",
    "bedroom", "bed", "pillow", "quilt", "duvet", "blanket", "mattress", "wardrobe", "closet",
    "nightstand", "dresser", "bedside",
)
_CLASSROOM_HINTS = (
    "教室", "课堂", "上课", "学校", "黑板", "白板", "绿板", "讲台", "讲桌",
    "课桌", "书桌", "课椅", "椅子", "粉笔", "板擦", "教鞭", "投影仪", "投影幕",
    "课表", "国旗", "校训", "图书角", "作业本", "课本", "文具", "书包",
    "classroom", "blackboard", "chalkboard", "chalk", "eraser", "desk", "student", "teacher",
    "lesson", "textbook", "homework", "school",
)


def get_baidu_access_token(api_key: str, secret_key: str) -> str:
    """供场景识别接口复用 access_token 缓存。"""
    return _get_access_token(api_key, secret_key)

def _get_access_token(api_key: str, secret_key: str) -> str:
    """获取 access_token（带 120s 提前过期的线程安全缓存）。"""
    global _cached_token, _cached_expires_at
    with _token_lock:
        now = time.time()
        if _cached_token and now < _cached_expires_at - 120:
            return _cached_token
        r = requests.post(
            TOKEN_URL,
            params={
                "grant_type": "client_credentials",
                "client_id": api_key.strip(),
                "client_secret": secret_key.strip(),
            },
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        if "access_token" not in data:
            raise RuntimeError(data.get("error_description") or str(data))
        _cached_token = data["access_token"]
        _cached_expires_at = now + float(data.get("expires_in", 2592000))
        return _cached_token

def _item_text(item: dict[str, Any]) -> str:
    """keyword + root + 百科描述 拼为小写字串，便于关键词命中判断。"""
    parts = [str(item.get("keyword") or ""), str(item.get("root") or "")]
    bi = item.get("baike_info")
    if isinstance(bi, dict):
        parts.append(str(bi.get("description") or ""))
    return " ".join(parts).lower()


_SCENE_HINTS: dict[str, tuple[str, ...]] = {
    "zoo": _ZOO_HINTS,
    "kitchen": _KITCHEN_HINTS,
    "supermarket": _SUPER_HINTS,
    "bathroom": _BATHROOM_HINTS,
    "bedroom": _BEDROOM_HINTS,
    "classroom": _CLASSROOM_HINTS,
}

# 判断文本是否属于某个场景
def _matches_scene(text: str, scene: str) -> bool:
    hints = _SCENE_HINTS.get(scene)
    if not hints or not text:
        return False
    return any(h.lower() in text for h in hints)

# 过滤物品，只保留属于当前场景的物品
def filter_items_for_scene(
    items: list[dict[str, Any]], scene: str
) -> list[dict[str, Any]]:
    """只保留 keyword / root 中命中当前场景 hints 的物品；场景未知则原样返回。"""
    if scene not in _SCENE_HINTS or not items:
        return items
    filtered: list[dict[str, Any]] = []
    for it in items:
        text = (
            f"{str(it.get('keyword') or '').lower()} "
            f"{str(it.get('root') or '').lower()}"
        ).strip()
        if _matches_scene(text, scene):
            filtered.append(it)
    return filtered

# 将百度云 advanced_general 的结果映射到受支持场景 slug 及置信度
def map_baidu_results_to_scene(results: list[dict[str, Any]]) -> tuple[str, float]:
    # 初始化得分
    scores: dict[str, float] = {
        "bathroom": 0.0,
        "classroom": 0.0,
        "bedroom": 0.0,
        "kitchen": 0.0,
        "supermarket": 0.0,
        "zoo": 0.0,
    }
    # 遍历百度云 advanced_general 的结果
    for item in results:
        # 获取物品的得分
        try:
            w = float(item.get("score") or 0.0)
        except (TypeError, ValueError):
            w = 0.0
        text = _item_text(item)
        if not text.strip():
            continue
        # 更具体/易混淆的室内场景优先，再厨房、超市，最后动物园
        if _matches_scene(text, "bathroom"):
            scores["bathroom"] += w
            continue
        if _matches_scene(text, "classroom"):
            scores["classroom"] += w
            continue
        if _matches_scene(text, "bedroom"):
            scores["bedroom"] += w
            continue
        if _matches_scene(text, "kitchen"):
            scores["kitchen"] += w
            continue
        if _matches_scene(text, "supermarket"):
            scores["supermarket"] += w
            continue
        if _matches_scene(text, "zoo"):
            scores["zoo"] += w
            continue
    # 获取得分最高的场景
    best = max(scores, key=lambda k: scores[k])
    # 获取得分最高的场景的得分
    best_score = scores[best]
    # 如果得分最高的场景的得分小于等于0，则返回动物园场景
    if best_score <= 0:
        return "zoo", 0.55
    total = sum(scores.values())
    # 将百度 top 结果置信度转为 0.55~0.95 区间
    conf = 0.55 + min(0.4, 0.25 * best_score + 0.15 * (best_score / (total + 0.01)))
    return best, min(0.95, conf)

# 调用百度云 advanced_general，返回 (scene, confidence) 或失败时 None。
def recognize_scene_from_image_jpeg_bytes(
    api_key: str,
    secret_key: str,
    jpeg_bytes: bytes,
) -> tuple[str, float] | None:
    # 调用 recognize_scene_detail_from_image_jpeg_bytes，返回场景和置信度
    detail = recognize_scene_detail_from_image_jpeg_bytes(api_key, secret_key, jpeg_bytes)
    # 如果场景为空，则返回动物园场景
    if detail is None:
        return None
    return detail["scene"], detail["confidence"]

# 调用百度云 advanced_general，返回场景和置信度
def recognize_scene_detail_from_image_jpeg_bytes(
    api_key: str,
    secret_key: str,
    jpeg_bytes: bytes,
) -> dict[str, Any] | None:
    """与 recognize_scene_from_image_jpeg_bytes 等价，但额外返回 top 物品列表（供对话生成使用）。

    返回结构::

        {
            "scene": str,  # SceneService.SUPPORTED_SCENES 之一
            "confidence": float,
            "items": [{"keyword": str, "root": str, "score": float}, ...],
        }
    """
    if not api_key or not secret_key:
        return None
    try:
        # 获取百度云 access_token
        token = get_baidu_access_token(api_key, secret_key)
        # 将图片转换为 base64
        b64 = base64.b64encode(jpeg_bytes).decode("ascii")
        # 构建百度云 advanced_general 的 URL
        url = f"{ADVANCED_GENERAL_URL}?access_token={token}"
        # 调用百度云 advanced_general
        r = requests.post(
            url,
            data={"image": b64, "baike_num": 0},
            timeout=20,
        )
        # 如果请求失败，则返回 None
        r.raise_for_status()
        # 将请求结果转换为 JSON
        data = r.json()
    except Exception as exc:
        # 如果请求失败，则返回 None
        logger.warning("baidu advanced_general request failed: %s", exc)
        return None

    # 如果请求失败，则返回 None
    if data.get("error_code"):
        # 记录错误日志
        logger.warning(
            "baidu advanced_general error: %s %s",
            data.get("error_code"),
            data.get("error_msg"),
        )
        return None
    # 获取百度云 advanced_general 的结果
    results = data.get("result")
    # 如果结果为空，则返回 None
    if not isinstance(results, list) or not results:
        return None
    # 将百度云 advanced_general 的结果映射到受支持场景 slug 及置信度
    scene, conf = map_baidu_results_to_scene(results)
    # 初始化物品列表
    raw_items: list[dict[str, Any]] = []
    # 遍历百度云 advanced_general 的结果
    for item in results:
        # 获取物品的 keyword
        kw = str(item.get("keyword") or "").strip()
        if not kw:
            continue
        try:
            score = float(item.get("score") or 0.0)
        except (TypeError, ValueError):
            score = 0.0
        # 添加物品到物品列表
        raw_items.append({
            "keyword": kw,
            "root": str(item.get("root") or "").strip(),
            "score": round(score, 4),
        })

    # 只保留属于当前场景的物品，避免 AI 聊到不相干的东西
    items = filter_items_for_scene(raw_items, scene)[:8]
    return {"scene": scene, "confidence": float(conf), "items": items}
