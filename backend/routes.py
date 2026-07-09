"""
REST API 蓝图：认证、家长/儿童/管理员业务、对话与语音、视觉分析、学习日志与统计、任务等。
鉴权：Bearer Token（LoginSession），装饰器 require_auth 校验角色。
"""
import json
import os
import random
import string
import subprocess
import tempfile
import time
from datetime import datetime, timedelta

from flask import Blueprint, Response, current_app, jsonify, request
from itsdangerous import URLSafeTimedSerializer

from auth import create_session, hash_password, require_auth, verify_password
from extensions import db
from models import (
    ChildLearningProfile,
    ConversationRecord,
    DialogueSession,
    DialogueTurn,
    LearningLog,
    LoginSession,
    Redemption,
    RegisterVerification,
    RewardItem,
    Task,
    User,
    VisionRecord,
)
from services.affect_service import AffectService
from services.dialogue_service import DialogueService
from services.export_service import export_child_logs, export_system_logs
from services.learning_service import (
    _parse_errors,
    check_time_limits,
    create_learning_log,
    get_or_create_profile,
    increment_dialogue_task,
    profile_to_dict,
    query_learning_logs,
    query_learning_summary,
    query_learning_trend,
    query_system_stats,
    record_pronunciation_result,
    resolve_learning_heartbeat_seconds,
    update_learning_log_duration,
)
from services.points_service import (
    award_task_points,
    deduct_for_redemption,
    get_balance,
    list_transactions,
    refund_for_redemption,
    transaction_to_dict,
)
from services.pronunciation_service import evaluate_pronunciation, transcribe_audio
from services.report_service import generate_report
from services.scene_service import SceneService
from services.tts_service import generate_tts_base64
from services.vision_service import VisionService

api_bp = Blueprint("api", __name__, url_prefix="/api")

VALID_ROLES = {"admin", "parent", "child"}
VALID_LEVELS = {"beginner", "intermediate", "advanced"}
VALID_TIERS = (1, 2, 3)
VALID_TASK_STATUSES = {"pending", "in_progress", "completed"}
EXCEL_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_QUERY_DAYS = 365

# 儿童「设置背景」后自动生成首轮：不向日记写入孩子占位句，仅用英文开启语让模型先开口
BACKGROUND_PROLOGUE_LLM = (
    "(PROLOGUE) The child has just set their background image successfully. "
    "Visible objects are listed in your system instructions. "
    "Speak first: give a brief friendly greeting in English at the child's level, "
    "naturally mention one visible object, and ask one simple follow-up question. "
    "Do NOT ask them to upload a picture or set a background—they already did."
)

# 儿童摄像头识别到「明确情绪 / 手势」时：AI 主动开口（同样不写入孩子占位句）
AFFECT_PROLOGUE_LLM = (
    "(AFFECT PROLOGUE) The webcam just detected a meaningful emotion / gesture from the child "
    "(see system instructions for the exact values). Speak first to react warmly in English "
    "at the child's level: briefly acknowledge that emotion or gesture, then ask ONE simple "
    "follow-up question to keep the conversation going. Stay on the current scene if any. "
    "Do NOT ask them to set a background or upload a picture."
)

# affect_prologue 触发判定：默认不会触发的中性 / 未知情绪与手势
TRIVIAL_AFFECT_EMOTIONS = {"", "neutral", "unknown", "none"}
TRIVIAL_AFFECT_GESTURES = {"", "none", "unknown"}


# ── 通用小助手 ────────────────────────────────────────────────────────────

def _public_user(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "is_active": user.is_active,
        "parent_id": user.parent_id,
    }

# 校验用户名、邮箱、手机是否唯一
def _is_unique(username: str, email: str | None, phone: str | None) -> tuple[bool, str]:
    if User.query.filter_by(username=username).first():
        return False, "username already exists"
    if email and User.query.filter_by(email=email).first():
        return False, "email already exists"
    if phone and User.query.filter_by(phone=phone).first():
        return False, "phone already exists"
    return True, ""

# 校验 child_id 归属当前家长，未命中返回 None。
def _get_owned_child(parent_user: User, child_id: int) -> User | None:
    """校验 child_id 归属当前家长，未命中返回 None。"""
    return User.query.filter_by(id=child_id, parent_id=parent_user.id, role="child").first()

# 解析 days 参数，默认 30 天，最大不超过 MAX_QUERY_DAYS。
def _days_arg(default: int = 30, cap: int = MAX_QUERY_DAYS) -> int:
    days = request.args.get("days", default, type=int)
    return min(days, cap)

# 解析布尔值，空值或非布尔值返回 False。
def _to_bool(v) -> bool:
    if v is None:
        return False
    return str(v).strip().lower() in {"1", "true", "yes", "on"}


# 解析整数，空值或非整数返回 fallback。
def _parse_int_or(value, fallback: int | None = None) -> int | None:
    if value is None or value == "" or value == "null":
        return fallback
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback

# 解析 ISO8601 字符串；失败返回 None。tzinfo 会被抹掉以与库内 naive datetime 对齐。
def _parse_iso_datetime(raw: str) -> datetime | None:
    """解析 ISO8601 字符串；失败返回 None。tzinfo 会被抹掉以与库内 naive datetime 对齐。"""
    s = (raw or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError:
        return None
    return dt.replace(tzinfo=None) if dt.tzinfo else dt

# 将浏览器录制的 webm/opus/mp4 → 16kHz 单声道 WAV，失败则返回原始数据。
def _convert_audio_to_wav(raw: bytes, filename: str) -> tuple[bytes, str]:
    """浏览器录制的 webm/opus/mp4 → 16kHz 单声道 WAV，失败则返回原始数据。"""
    if not raw:
        return raw, filename or "audio.webm"

    fname = filename or "audio.webm"
    lower = fname.lower()
    if "webm" in lower:
        suffix = ".webm"
    elif "mp4" in lower:
        suffix = ".mp4"
    else:
        suffix = ".ogg"

    tmp_in = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp_in.write(raw)
    tmp_in.close()
    wav_path = tmp_in.name + ".wav"
    try:
        conv = subprocess.run(
            ["ffmpeg", "-y", "-i", tmp_in.name, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav_path],
            capture_output=True,
            timeout=10,
        )
        if conv.returncode == 0 and os.path.exists(wav_path) and os.path.getsize(wav_path) > 100:
            with open(wav_path, "rb") as wf:
                return wf.read(), "audio.wav"
    except Exception as exc:
        current_app.logger.warning("ffmpeg conversion failed (%s); using original bytes", exc)
    finally:
        for p in (tmp_in.name, wav_path):
            try:
                os.unlink(p)
            except OSError:
                pass
    return raw, fname

# 开启 TTS 时将 base64 音频填入 resp；异常静默以不影响对话主流程。
def _apply_tts(resp: dict, enable_tts: bool, ai_text: str) -> None:
    """开启 TTS 时将 base64 音频填入 resp；异常静默以不影响对话主流程。"""
    if not enable_tts:
        return
    try:
        resp.update(generate_tts_base64(ai_text or "", lang="en"))
    except Exception:
        current_app.logger.exception("tts generation failed")


# ── 健康检查 / 调试 ───────────────────────────────────────────────────────

@api_bp.get("/health")
def health():
    """监控服务状态和配置（DeepSeek / OpenAI 密钥是否就位）。"""
    deepseek_key = current_app.config.get("DEEPSEEK_API_KEY") or ""
    openai_key = current_app.config.get("OPENAI_API_KEY") or ""
    return jsonify(
        {
            "ok": True,
            "deepseek_key_set": bool(deepseek_key),
            "deepseek_key_len": len(deepseek_key),
            "deepseek_base": current_app.config.get("DEEPSEEK_API_BASE"),
            "openai_key_set": bool(openai_key),
            "openai_key_len": len(openai_key),
        }
    )


@api_bp.get("/debug/chat-test")
def debug_chat_test():
    """调试接口：测试对话生成是否可用。"""
    out = DialogueService.generate_reply(
        scene="zoo",
        emotion="neutral",
        gesture="none",
        user_text="Hello",
        english_level="beginner",
        difficulty_tier=1,
        variety_seed=951848,
        prior_turns=[],
    )
    ai_text = (out.get("ai_text") or "").strip()
    return jsonify(
        {
            "ai_text_prefix": ai_text[:120],
            "contains_unavailable_hint": "未连接deepseek" in ai_text,
        }
    )


@api_bp.get("/debug/deepseek")
def debug_deepseek():
    """调试接口：DeepSeek API 配置摘要。"""
    deepseek_key = current_app.config.get("DEEPSEEK_API_KEY") or ""
    openai_key = current_app.config.get("OPENAI_API_KEY") or ""
    return jsonify(
        {
            "deepseek_key_set": bool(deepseek_key),
            "deepseek_key_len": len(deepseek_key),
            "deepseek_base": current_app.config.get("DEEPSEEK_API_BASE"),
            "deepseek_model": current_app.config.get("DEEPSEEK_MODEL"),
            "openai_key_set": bool(openai_key),
            "openai_key_len": len(openai_key),
        }
    )


# ── 认证相关 ──────────────────────────────────────────────────────────────

@api_bp.post("/auth/request-register-code")
def request_register_code():
    """请求注册验证码：演示模式下直接把验证码返回给前端。"""
    payload = request.get_json(silent=True) or {}
    target = (payload.get("target") or "").strip().lower()
    if not target:
        return jsonify({"error": "target is required"}), 400

    code = "".join(random.choice(string.digits) for _ in range(6))
    row = RegisterVerification.query.filter_by(target=target).first()
    if not row:
        row = RegisterVerification(target=target, code=code, expires_at=datetime.utcnow() + timedelta(minutes=10))
        db.session.add(row)
    else:
        row.code = code
        row.expires_at = datetime.utcnow() + timedelta(minutes=10)
    db.session.commit()

    return jsonify({"ok": True, "code_for_demo": code})


@api_bp.post("/auth/register-parent")
def register_parent():
    """家长注册：校验唯一性与验证码后创建账号，初始密码由配置给出。"""
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip()
    full_name = (payload.get("full_name") or "").strip()
    email = (payload.get("email") or "").strip().lower() or None
    phone = (payload.get("phone") or "").strip() or None
    verify_target = (payload.get("verify_target") or "").strip().lower()
    verify_code = (payload.get("verify_code") or "").strip()

    if not all([username, full_name, verify_target, verify_code]):
        return jsonify({"error": "missing required fields"}), 400

    ok, msg = _is_unique(username, email, phone)
    if not ok:
        return jsonify({"error": msg}), 400

    verify_row = RegisterVerification.query.filter_by(target=verify_target).first()
    if not verify_row or verify_row.expires_at < datetime.utcnow() or verify_row.code != verify_code:
        return jsonify({"error": "invalid verification code"}), 400

    user = User(
        username=username,
        password_hash=hash_password(current_app.config["INIT_USER_PASSWORD"]),
        role="parent",
        full_name=full_name,
        email=email,
        phone=phone,
    )
    db.session.add(user)
    db.session.delete(verify_row)
    db.session.commit()
    return jsonify(
        {
            "ok": True,
            "user": _public_user(user),
            "initial_password": current_app.config["INIT_USER_PASSWORD"],
        }
    )


_ROLE_HOME = {
    "parent": "/parent/home",
    "child": "/child/home",
    "admin": "/admin/home",
}


@api_bp.post("/auth/login")
def login():
    """登录：校验密码 → 连续失败 5 次锁定 15 分钟 → 签发 Bearer token。"""
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip()
    password = (payload.get("password") or "").strip()
    remember_me = bool(payload.get("remember_me"))

    if not username or not password:
        return jsonify({"error": "username and password are required"}), 400

    user = User.query.filter_by(username=username).first()
    if not user:
        return jsonify({"error": "invalid credentials"}), 401
    if not user.is_active:
        return jsonify({"error": "account disabled"}), 403

    now = datetime.utcnow()
    if user.locked_until and user.locked_until > now:
        remain = int((user.locked_until - now).total_seconds())
        return jsonify({"error": "account locked", "remaining_seconds": remain}), 423

    if not verify_password(user.password_hash, password):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= 5:
            user.locked_until = now + timedelta(minutes=15)
            user.failed_login_attempts = 0
        db.session.commit()
        return jsonify({"error": "invalid credentials"}), 401

    user.failed_login_attempts = 0
    user.locked_until = None
    db.session.commit()
    token = create_session(user.id, remember_me=remember_me)

    return jsonify({"token": token, "user": _public_user(user), "redirect": _ROLE_HOME[user.role]})


@api_bp.post("/auth/forgot-password")
def forgot_password():
    """找回密码：生成短时 reset token 供演示（真实场景应发送邮件/短信）。"""
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip()
    user = User.query.filter_by(username=username).first()
    if not user:
        return jsonify({"ok": True})

    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    token = serializer.dumps({"uid": user.id}, salt="pwd-reset")
    return jsonify({"ok": True, "reset_token_for_demo": token})


@api_bp.post("/auth/reset-password")
def reset_password():
    """重置密码：校验 token（15 分钟有效）→ 改密。"""
    payload = request.get_json(silent=True) or {}
    token = (payload.get("token") or "").strip()
    new_password = (payload.get("new_password") or "").strip()
    if not token or not new_password:
        return jsonify({"error": "token and new_password are required"}), 400

    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    try:
        data = serializer.loads(token, salt="pwd-reset", max_age=900)
    except Exception:
        return jsonify({"error": "invalid or expired token"}), 400

    user = User.query.get(data.get("uid"))
    if not user:
        return jsonify({"error": "user not found"}), 404
    user.password_hash = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    db.session.commit()
    return jsonify({"ok": True})

# 获取当前用户信息。
@api_bp.get("/me")
@require_auth()
def me():
    return jsonify({"user": _public_user(request.current_user)})


@api_bp.patch("/me")
@require_auth()
def update_me():
    """更新当前用户的姓名 / 邮箱 / 手机（邮箱、手机唯一性校验）。"""
    payload = request.get_json(silent=True) or {}
    user = request.current_user
    full_name = payload.get("full_name")
    email = payload.get("email")
    phone = payload.get("phone")

    if isinstance(full_name, str) and full_name.strip():
        user.full_name = full_name.strip()
    if email is not None:
        email = email.strip().lower() or None
        if email and User.query.filter(User.email == email, User.id != user.id).first():
            return jsonify({"error": "email already exists"}), 400
        user.email = email
    if phone is not None:
        phone = phone.strip() or None
        if phone and User.query.filter(User.phone == phone, User.id != user.id).first():
            return jsonify({"error": "phone already exists"}), 400
        user.phone = phone

    db.session.commit()
    return jsonify({"ok": True, "user": _public_user(user)})


@api_bp.post("/auth/change-password")
@require_auth()
def change_password():
    """修改当前账号密码：校验旧密码 → 重置失败计数与锁定。"""
    payload = request.get_json(silent=True) or {}
    old_password = (payload.get("old_password") or "").strip()
    new_password = (payload.get("new_password") or "").strip()
    if not old_password or not new_password:
        return jsonify({"error": "old_password and new_password are required"}), 400
    if len(new_password) < 3:
        return jsonify({"error": "new_password is too short"}), 400

    user = request.current_user
    if not verify_password(user.password_hash, old_password):
        return jsonify({"error": "old password is incorrect"}), 400

    user.password_hash = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    db.session.commit()
    return jsonify({"ok": True})


# ── 家长对儿童账号的 CRUD ─────────────────────────────────────────────────

@api_bp.post("/parent/children")
@require_auth(roles={"parent"})
def parent_add_child():
    """添加子账号：用户名唯一，初始密码使用 INIT_USER_PASSWORD。"""
    payload = request.get_json(silent=True) or {}
    parent = request.current_user

    child_name = (payload.get("full_name") or "").strip()
    child_username = (payload.get("username") or "").strip()
    if not all([child_name, child_username]):
        return jsonify({"error": "missing required fields"}), 400

    ok, msg = _is_unique(child_username, None, None)
    if not ok:
        return jsonify({"error": msg}), 400

    child = User(
        username=child_username,
        password_hash=hash_password(current_app.config["INIT_USER_PASSWORD"]),
        role="child",
        full_name=child_name,
        parent_id=parent.id,
    )
    db.session.add(child)
    db.session.commit()
    return jsonify(
        {
            "ok": True,
            "child": _public_user(child),
            "initial_password": current_app.config["INIT_USER_PASSWORD"],
        }
    )


@api_bp.get("/parent/children")
@require_auth(roles={"parent"})
def parent_children():
    """获取当前家长名下儿童列表，附带每个儿童的学习档案摘要。"""
    rows = User.query.filter_by(parent_id=request.current_user.id, role="child").all()
    children_out = []
    for item in rows:
        d = _public_user(item)
        p = get_or_create_profile(item.id)
        d["learning"] = profile_to_dict(p)
        children_out.append(d)
    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("parent_children commit failed")
        return jsonify({"error": str(exc)}), 500
    return jsonify({"children": children_out})


def _apply_learning_payload_to_profile(p: ChildLearningProfile, payload: dict) -> None:
    """把前端传来的学习设置应用到档案对象（非法值静默忽略）。"""
    level = payload.get("english_level")
    if isinstance(level, str) and level.strip() in VALID_LEVELS:
        p.english_level = level.strip()

    tier_raw = payload.get("difficulty_tier")
    if tier_raw is not None and tier_raw != "":
        try:
            tier = int(float(tier_raw))
            if tier in VALID_TIERS:
                p.difficulty_tier = tier
        except (TypeError, ValueError):
            pass

    if "manual_difficulty_lock" in payload:
        p.manual_difficulty_lock = bool(payload.get("manual_difficulty_lock"))

    for key in ("max_daily_minutes", "max_weekly_minutes"):
        if key not in payload:
            continue
        val = payload[key]
        if val is None or val == "" or val == 0:
            setattr(p, key, None)
            continue
        try:
            v = int(val)
            setattr(p, key, max(1, v) if v > 0 else None)
        except (TypeError, ValueError):
            pass


_LEARNING_PROFILE_KEYS = (
    "english_level",
    "difficulty_tier",
    "manual_difficulty_lock",
    "max_daily_minutes",
    "max_weekly_minutes",
)


@api_bp.patch("/parent/children/<int:child_id>")
@require_auth(roles={"parent"})
def parent_update_child(child_id: int):
    """更新子账号：姓名 / 密码 / 启用状态 / 学习档案。"""
    child = _get_owned_child(request.current_user, child_id)
    if not child:
        return jsonify({"error": "child not found"}), 404

    payload = request.get_json(silent=True, force=True) or {}
    full_name = payload.get("full_name")
    password = payload.get("password")
    is_active = payload.get("is_active")
    if isinstance(full_name, str) and full_name.strip():
        child.full_name = full_name.strip()
    if isinstance(password, str) and password.strip():
        child.password_hash = hash_password(password.strip())
    if isinstance(is_active, bool):
        child.is_active = is_active

    learning_profile_dict = None
    if any(k in payload for k in _LEARNING_PROFILE_KEYS):
        p = get_or_create_profile(child_id)
        _apply_learning_payload_to_profile(p, payload)
        learning_profile_dict = profile_to_dict(p)

    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("parent_update_child commit failed")
        return jsonify({"error": f"save failed: {str(exc)}"}), 500

    out = {"ok": True, "child": _public_user(child)}
    if learning_profile_dict is not None:
        out["learning_profile"] = learning_profile_dict
    return jsonify(out)


@api_bp.delete("/parent/children/<int:child_id>")
@require_auth(roles={"parent"})
def parent_delete_child(child_id: int):
    """删除子账号：同时清掉其登录会话。"""
    child = _get_owned_child(request.current_user, child_id)
    if not child:
        return jsonify({"error": "child not found"}), 404

    LoginSession.query.filter_by(user_id=child.id).delete()
    db.session.delete(child)
    db.session.commit()
    return jsonify({"ok": True})


# ── 管理员账号管理 ────────────────────────────────────────────────────────

@api_bp.get("/admin/users")
@require_auth(roles={"admin"})
def admin_users():
    rows = User.query.order_by(User.id.desc()).all()
    return jsonify({"users": [_public_user(item) for item in rows]})


@api_bp.post("/admin/users")
@require_auth(roles={"admin"})
def admin_create_user():
    """创建任意角色账号；child 必须带 parent_id。"""
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip()
    full_name = (payload.get("full_name") or "").strip()
    role = (payload.get("role") or "").strip()
    email = (payload.get("email") or "").strip().lower() or None
    phone = (payload.get("phone") or "").strip() or None
    parent_id = payload.get("parent_id")

    if role not in VALID_ROLES:
        return jsonify({"error": "invalid role"}), 400
    if not all([username, full_name]):
        return jsonify({"error": "missing required fields"}), 400

    ok, msg = _is_unique(username, email, phone)
    if not ok:
        return jsonify({"error": msg}), 400

    if role == "child":
        if not parent_id:
            return jsonify({"error": "child must have parent_id"}), 400
        parent = User.query.filter_by(id=parent_id, role="parent").first()
        if not parent:
            return jsonify({"error": "parent not found"}), 404
    else:
        parent_id = None

    initial_password = (
        current_app.config["INIT_ADMIN_PASSWORD"]
        if role == "admin"
        else current_app.config["INIT_USER_PASSWORD"]
    )

    user = User(
        username=username,
        password_hash=hash_password(initial_password),
        role=role,
        full_name=full_name,
        email=email,
        phone=phone,
        parent_id=parent_id,
    )
    db.session.add(user)
    db.session.commit()
    return jsonify({"ok": True, "user": _public_user(user), "initial_password": initial_password})


@api_bp.patch("/admin/users/<int:user_id>")
@require_auth(roles={"admin"})
def admin_update_user(user_id: int):
    """管理员更新任意用户的姓名/角色/启用状态。"""
    user = User.query.get(user_id)
    if not user:
        return jsonify({"error": "user not found"}), 404

    payload = request.get_json(silent=True) or {}
    full_name = payload.get("full_name")
    role = payload.get("role")
    is_active = payload.get("is_active")
    if isinstance(full_name, str) and full_name.strip():
        user.full_name = full_name.strip()
    if role in VALID_ROLES:
        user.role = role
    if isinstance(is_active, bool):
        if user.id == request.current_user.id and not is_active:
            return jsonify({"error": "cannot disable current admin"}), 400
        user.is_active = is_active
    db.session.commit()
    return jsonify({"ok": True, "user": _public_user(user)})


@api_bp.delete("/admin/parents/<int:parent_id>")
@require_auth(roles={"admin"})
def admin_delete_parent(parent_id: int):
    """仅允许删除没有绑定儿童的家长账号。"""
    parent = User.query.filter_by(id=parent_id, role="parent").first()
    if not parent:
        return jsonify({"error": "parent not found"}), 404

    child_count = User.query.filter_by(parent_id=parent.id, role="child").count()
    if child_count > 0:
        return jsonify({"error": "parent has child accounts, delete children first"}), 400

    LoginSession.query.filter_by(user_id=parent.id).delete()
    db.session.delete(parent)
    db.session.commit()
    return jsonify({"ok": True})


@api_bp.delete("/admin/users/<int:user_id>")
@require_auth(roles={"admin"})
def admin_delete_user(user_id: int):
    """删除任意用户（不能删当前管理员，也不能删有儿童的家长）。"""
    user = User.query.get(user_id)
    if not user:
        return jsonify({"error": "user not found"}), 404
    if user.id == request.current_user.id:
        return jsonify({"error": "cannot delete current admin"}), 400

    if user.role == "parent":
        child_count = User.query.filter_by(parent_id=user.id, role="child").count()
        if child_count > 0:
            return jsonify({"error": "parent has child accounts, delete children first"}), 400

    LoginSession.query.filter_by(user_id=user.id).delete()
    db.session.delete(user)
    db.session.commit()
    return jsonify({"ok": True})


# ── 场景 / 视觉识别 ───────────────────────────────────────────────────────

@api_bp.post("/scene/detect")
def detect_scene():
    """根据 scene_hint 快速识别场景（本地兜底用）。"""
    payload = request.get_json(silent=True) or {}
    hint = payload.get("scene_hint")
    return jsonify(SceneService.detect_scene(hint))


@api_bp.post("/vision/analyze")
@require_auth(roles={"child"})
def vision_analyze():
    """摄像头帧 base64 → 场景 / 情绪 / 手势识别并留痕。"""
    payload = request.get_json(silent=True) or {}
    image_base64 = payload.get("image_base64", "")
    manual_scene = payload.get("manual_scene")
    affect_only = bool(payload.get("affect_only"))
    fixed_scene = payload.get("fixed_scene")
    fixed_items = payload.get("fixed_items")

    data = VisionService.analyze(
        image_base64=image_base64,
        user_key=str(request.current_user.id),
        manual_scene=manual_scene,
        affect_only=affect_only,
        fixed_scene=fixed_scene if isinstance(fixed_scene, str) else None,
        fixed_items=fixed_items if isinstance(fixed_items, list) else None,
    )
    current_app.logger.info(
        "vision/analyze response: scene=%s items=%s",
        data.get("scene"),
        [it.get("keyword") for it in (data.get("items") or [])[:5]],
    )

    record = VisionRecord(
        user_id=str(request.current_user.id),
        scene=data["scene"],
        emotion=data["emotion"],
        gesture=data["gesture"],
    )
    db.session.add(record)
    db.session.commit()
    return jsonify(data)


# ── 儿童学习档案 / 会话 / 发音评测 ────────────────────────────────────────
# 获取儿童学习档案。
@api_bp.get("/child/learning-profile")
@require_auth(roles={"child"})
def child_learning_profile():
    p = get_or_create_profile(request.current_user.id)
    db.session.commit()
    return jsonify({"profile": profile_to_dict(p)})

# 获取指定儿童的学习档案。
@api_bp.get("/parent/children/<int:child_id>/learning")
@require_auth(roles={"parent"})
def parent_get_child_learning(child_id: int):
    if not _get_owned_child(request.current_user, child_id):
        return jsonify({"error": "child not found"}), 404
    p = get_or_create_profile(child_id)
    db.session.commit()
    return jsonify({"profile": profile_to_dict(p)})

# 更新指定儿童的学习档案。
@api_bp.patch("/parent/children/<int:child_id>/learning")
@require_auth(roles={"parent"})
def parent_patch_child_learning(child_id: int):
    if not _get_owned_child(request.current_user, child_id):
        return jsonify({"error": "child not found"}), 404
    payload = request.get_json(silent=True, force=True) or {}

    p = get_or_create_profile(child_id)
    _apply_learning_payload_to_profile(p, payload)

    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("parent_patch_child_learning commit failed")
        return jsonify({"error": f"save failed: {str(exc)}"}), 500

    return jsonify({"ok": True, "profile": profile_to_dict(p)})

# 获取指定儿童的对话会话列表。
@api_bp.get("/child/dialogue-sessions")
@require_auth(roles={"child"})
def child_list_dialogue_sessions():
    """近 40 条已结束的对话会话（按开始时间升序）。"""
    uid = str(request.current_user.id)
    rows = (
        DialogueSession.query.filter_by(user_id=uid)
        .filter(DialogueSession.ended_at.isnot(None))
        .order_by(DialogueSession.started_at.asc(), DialogueSession.id.asc())
        .limit(40)
        .all()
    )
    out = []
    for idx, s in enumerate(rows, start=1):
        n = DialogueTurn.query.filter_by(session_id=s.id).count()
        out.append(
            {
                "id": s.id,
                "session_no": idx,
                "scene": s.scene,
                "english_level": s.english_level,
                "difficulty_tier": s.difficulty_tier,
                "started_at": s.started_at.isoformat() if s.started_at else None,
                "ended_at": s.ended_at.isoformat() if s.ended_at else None,
                "turn_count": n,
            }
        )
    return jsonify({"sessions": out})

# 结束指定儿童的对话会话。
@api_bp.post("/child/dialogue-sessions/<int:session_id>/end")
@require_auth(roles={"child"})
def child_end_dialogue_session(session_id: int):
    """结束本轮对话：落盘 LearningLog（时长、轮次、发音均分、错词等）。"""
    uid = str(request.current_user.id)
    user = request.current_user
    s = DialogueSession.query.filter_by(id=session_id, user_id=uid).first()
    if not s:
        return jsonify({"error": "session not found"}), 404
    s.ended_at = datetime.utcnow()

    turn_count = DialogueTurn.query.filter_by(session_id=s.id).count()
    duration = int((s.ended_at - s.started_at).total_seconds()) if s.started_at else 0

    profile = get_or_create_profile(user.id)
    err_dict = _parse_errors(profile.pronunciation_errors_json)
    top_errors = sorted(err_dict.items(), key=lambda x: -x[1])[:10]

    last_vision = VisionRecord.query.filter_by(user_id=uid).order_by(VisionRecord.id.desc()).first()
    emotion = last_vision.emotion if last_vision else None

    avg_score = None
    if profile.pronunciation_attempts:
        avg_score = round(profile.cumulative_pronunciation_score / profile.pronunciation_attempts)

    create_learning_log(
        child_id=user.id,
        session_id=s.id,
        duration_seconds=duration,
        dialogue_turns=turn_count,
        pronunciation_score=avg_score,
        pronunciation_attempts=profile.pronunciation_attempts,
        error_words=[w for w, _ in top_errors],
        scene=s.scene,
        emotion_summary=emotion,
        task_completed=True,
        english_level=s.english_level,
        difficulty_tier=s.difficulty_tier,
    )

    db.session.commit()
    return jsonify({"ok": True})

# 获取指定儿童的对话会话详情。
@api_bp.get("/child/dialogue-sessions/<int:session_id>")
@require_auth(roles={"child"})
def child_dialogue_session_detail(session_id: int):
    uid = str(request.current_user.id)
    s = DialogueSession.query.filter_by(id=session_id, user_id=uid).first()
    if not s:
        return jsonify({"error": "session not found"}), 404
    turns = DialogueTurn.query.filter_by(session_id=s.id).order_by(DialogueTurn.id.asc()).all()
    return jsonify(
        {
            "session": {
                "id": s.id,
                "scene": s.scene,
                "english_level": s.english_level,
                "difficulty_tier": s.difficulty_tier,
                "started_at": s.started_at.isoformat() if s.started_at else None,
                "ended_at": s.ended_at.isoformat() if s.ended_at else None,
            },
            "turns": [
                {"id": t.id, "role": t.role, "content": t.content, "created_at": t.created_at.isoformat()}
                for t in turns
            ],
        }
    )


@api_bp.post("/child/pronunciation/evaluate")
@require_auth(roles={"child"})
def child_pronunciation_evaluate():
    """上传音频 + expected_text → Whisper 转写 → 打分与弱词；同时更新学习档案。"""
    if "audio" not in request.files:
        return jsonify({"error": "audio file field required"}), 400
    f = request.files["audio"]
    expected = (request.form.get("expected_text") or "").strip()
    if not expected:
        return jsonify({"error": "expected_text is required"}), 400
    raw = f.read()
    if not raw:
        return jsonify({"error": "empty audio"}), 400

    raw, filename = _convert_audio_to_wav(raw, f.filename or "audio.webm")

    result = evaluate_pronunciation(raw, filename, expected)
    p = record_pronunciation_result(
        request.current_user.id, result["score"], result.get("weak_words") or []
    )
    result["learning_profile"] = profile_to_dict(p)
    db.session.commit()
    return jsonify(result)


# ── 对话核心：文本 / 语音 共享实现 ────────────────────────────────────────

def _resolve_or_create_session(
    is_child: bool,
    user_id_str: str,
    session_id_raw,
    new_session: bool,
    scene_name: str,
    english_level: str,
    difficulty_tier: int,
) -> tuple[DialogueSession | None, list[dict], str | None]:
    """为儿童返回 (session, prior_turns, error)。非儿童返回 (None, [], None)。"""
    if not is_child:
        return None, [], None

    if new_session or not session_id_raw:
        session = DialogueSession(
            user_id=user_id_str,
            scene=scene_name,
            english_level=english_level,
            difficulty_tier=difficulty_tier,
        )
        db.session.add(session)
        db.session.flush()
        return session, [], None

    session = DialogueSession.query.filter_by(id=int(session_id_raw), user_id=user_id_str).first()
    if not session:
        return None, [], "invalid session_id"

    prev = DialogueTurn.query.filter_by(session_id=session.id).order_by(DialogueTurn.id.asc()).all()
    prior = [{"role": t.role, "content": t.content} for t in prev]
    return session, prior, None


def _normalize_recognized_items(raw) -> list[dict]:
    """把 payload.recognized_items 宽松解析成 [{keyword, score}] 列表。"""
    if raw is None:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            return [{"keyword": s.strip()} for s in raw.split(",") if s.strip()][:8]
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for it in raw[:8]:
        if isinstance(it, dict):
            kw = str(it.get("keyword") or "").strip()
            if not kw:
                continue
            try:
                score = float(it.get("score") or 0.0)
            except (TypeError, ValueError):
                score = 0.0
            out.append({"keyword": kw, "score": score})
        elif isinstance(it, str) and it.strip():
            out.append({"keyword": it.strip(), "score": 0.0})
    return out

def _process_interaction(
    *,
    user: User,
    user_text: str,
    scene_hint,
    emotion_hint,
    gesture_hint,
    session_id_raw,
    new_session: bool,
    end_session: bool,
    variety_seed: int | None,
    enable_tts: bool,
    recognized_items: list[dict] | None = None,
    extra_resp: dict | None = None,
    llm_user_text: str | None = None,
    skip_user_turn: bool = False,
) -> tuple[dict | None, tuple[str, int] | None]:
    """对话主流程（文本 / 语音共用）。成功返回 (resp, None)；失败返回 (None, (error, status))。

    user_text：写入 ConversationRecord 的孩子侧原文；写入 DialogueTurn 的 user 轮（除非 skip_user_turn）。
    llm_user_text：若提供，则仅用于调用大模型（例如背景开场白），否则与 user_text 相同。
    skip_user_turn：为 True 时不写入 user 的 DialogueTurn（背景开场，由 AI 直接开头）。
    """
    is_child = user.role == "child"
    user_id_str = str(user.id)

    english_level = "beginner"
    difficulty_tier = 1
    profile = None
    if is_child:
        profile = get_or_create_profile(user.id)
        english_level = profile.english_level
        difficulty_tier = profile.difficulty_tier

    scene_data = SceneService.detect_scene(scene_hint)
    affect_data = AffectService.analyze(emotion_hint, gesture_hint)
    scene_name = scene_data["scene"]

    session, prior_turns, err = _resolve_or_create_session(
        is_child,
        user_id_str,
        session_id_raw,
        new_session,
        scene_name,
        english_level,
        difficulty_tier,
    )
    if err:
        return None, (err, 400)

    text_for_model = llm_user_text if llm_user_text is not None else user_text

    ai_data = DialogueService.generate_reply(
        scene=scene_name,
        emotion=affect_data["emotion"],
        gesture=affect_data["gesture"],
        user_text=text_for_model,
        english_level=english_level,
        difficulty_tier=difficulty_tier,
        variety_seed=variety_seed,
        prior_turns=prior_turns if is_child else [],
        recognized_items=recognized_items or [],
    )

    db.session.add(
        ConversationRecord(
            user_id=user_id_str,
            scene=scene_name,
            emotion=affect_data["emotion"],
            gesture=affect_data["gesture"],
            user_text=user_text,
            ai_text=ai_data["ai_text"],
            pronunciation_feedback=ai_data["pronunciation_feedback"],
        )
    )

    if is_child and session:
        if not skip_user_turn:
            db.session.add(DialogueTurn(session_id=session.id, role="user", content=user_text))
        db.session.add(DialogueTurn(session_id=session.id, role="assistant", content=ai_data["ai_text"]))
        if end_session:
            session.ended_at = datetime.utcnow()

    if is_child:
        profile = increment_dialogue_task(user.id)

    db.session.commit()

    resp = {
        "scene": scene_name,
        "emotion": affect_data["emotion"],
        "gesture": affect_data["gesture"],
        "ai_text": ai_data["ai_text"],
        "pronunciation_feedback": ai_data["pronunciation_feedback"],
    }
    if extra_resp:
        resp.update(extra_resp)
    if is_child and profile:
        resp["learning_profile"] = profile_to_dict(profile)
    if is_child and session:
        resp["session_id"] = session.id

    _apply_tts(resp, enable_tts, ai_data.get("ai_text") or "")
    return resp, None


@api_bp.post("/interaction")
@require_auth(roles={"child", "parent"})
def interaction():
    """文本对话：解析场景/情绪 → DeepSeek 生成回复；儿童会写入 DialogueSession/Turn 与 ConversationRecord。"""
    payload = request.get_json(silent=True) or {}
    user_text = (payload.get("user_text") or "").strip()
    recognized = _normalize_recognized_items(payload.get("recognized_items"))
    prologue = bool(payload.get("background_prologue"))
    affect_prologue = bool(payload.get("affect_prologue"))

    if prologue and affect_prologue:
        return jsonify({"error": "background_prologue 与 affect_prologue 不能同时使用"}), 400

    if prologue:
        if request.current_user.role != "child":
            return jsonify({"error": "background_prologue 仅支持儿童账号"}), 400
        if not recognized:
            return jsonify({"error": "background_prologue 需要先有识别到的物品"}), 400
        if user_text:
            return jsonify({"error": "background_prologue 时不要填写 user_text"}), 400
        llm_override = BACKGROUND_PROLOGUE_LLM
        stored_user = ""
        skip_turn = True
    elif affect_prologue:
        if request.current_user.role != "child":
            return jsonify({"error": "affect_prologue 仅支持儿童账号"}), 400
        if user_text:
            return jsonify({"error": "affect_prologue 时不要填写 user_text"}), 400
        emo_val = (payload.get("emotion_hint") or "").strip().lower()
        ges_val = (payload.get("gesture_hint") or "").strip().lower()
        if emo_val in TRIVIAL_AFFECT_EMOTIONS and ges_val in TRIVIAL_AFFECT_GESTURES:
            return jsonify({"error": "affect_prologue 需要明确的情绪或手势"}), 400
        llm_override = AFFECT_PROLOGUE_LLM
        stored_user = ""
        skip_turn = True
    else:
        if not user_text:
            return jsonify({"error": "user_text is required"}), 400
        llm_override = None
        stored_user = user_text
        skip_turn = False

    resp, err = _process_interaction(
        user=request.current_user,
        user_text=stored_user,
        scene_hint=payload.get("scene_hint"),
        emotion_hint=payload.get("emotion_hint"),
        gesture_hint=payload.get("gesture_hint"),
        session_id_raw=None if prologue else payload.get("session_id"),
        new_session=True if prologue else bool(payload.get("new_session")),
        end_session=bool(payload.get("end_session")),
        variety_seed=_parse_int_or(payload.get("variety_seed"), None),
        enable_tts=bool(payload.get("enable_tts")),
        recognized_items=recognized,
        llm_user_text=llm_override,
        skip_user_turn=skip_turn,
    )
    if err:
        return jsonify({"error": err[0]}), err[1]
    return jsonify(resp)


@api_bp.post("/interaction/audio")
@require_auth(roles={"child", "parent"})
def interaction_audio():
    """语音对话：multipart 上传音频 → ffmpeg 转 wav → Whisper 转写 → 与 interaction 相同后续流程。"""
    if "audio" not in request.files:
        return jsonify({"error": "audio file field required"}), 400

    f = request.files["audio"]
    raw = f.read()
    if not raw:
        return jsonify({"error": "empty audio"}), 400

    raw, fname = _convert_audio_to_wav(raw, f.filename or "audio.webm")
    transcript = (transcribe_audio(raw, fname, mode="en_primary") or "").strip()
    transcription_failed = not transcript
    user_text = transcript or "(inaudible)"
    if transcription_failed:
        current_app.logger.warning("interaction_audio: whisper returned empty transcript")

    resp, err = _process_interaction(
        user=request.current_user,
        user_text=user_text,
        scene_hint=request.form.get("scene_hint"),
        emotion_hint=request.form.get("emotion_hint"),
        gesture_hint=request.form.get("gesture_hint"),
        session_id_raw=request.form.get("session_id"),
        new_session=_to_bool(request.form.get("new_session")),
        end_session=_to_bool(request.form.get("end_session")),
        variety_seed=_parse_int_or(request.form.get("variety_seed"), None),
        enable_tts=_to_bool(request.form.get("enable_tts")),
        recognized_items=_normalize_recognized_items(request.form.get("recognized_items")),
        extra_resp={"transcript": user_text, "transcription_failed": transcription_failed},
        llm_user_text=None,
        skip_user_turn=False,
    )
    if err:
        return jsonify({"error": err[0]}), err[1]
    return jsonify(resp)


@api_bp.post("/interaction/transcribe")
@require_auth(roles={"child", "parent"})
def interaction_transcribe():
    """仅做语音转写，返回文本给前端输入框（不走对话生成）。"""
    if "audio" not in request.files:
        return jsonify({"error": "audio file field required"}), 400

    f = request.files["audio"]
    raw = f.read()
    if not raw:
        return jsonify({"error": "empty audio"}), 400

    fname = f.filename or "audio.webm"
    current_app.logger.info(
        "interaction_transcribe: received %d bytes, filename=%s, content_type=%s",
        len(raw), fname, f.content_type,
    )

    raw, fname = _convert_audio_to_wav(raw, fname)

    started = time.perf_counter()
    transcript = transcribe_audio(raw, fname, mode="en_primary")
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    cleaned = (transcript or "").strip()
    current_app.logger.info(
        "interaction_transcribe: result=%r, elapsed_ms=%d", cleaned[:80] if cleaned else "", elapsed_ms,
    )
    return jsonify(
        {
            "transcript": cleaned,
            "transcription_failed": not bool(cleaned),
            "elapsed_ms": elapsed_ms,
            "target_latency_ms": 2000,
            "mode": "en_primary_with_zh_compat",
        }
    )


# ── 学习日志 / 心跳 / 报表 ────────────────────────────────────────────────

@api_bp.post("/child/learning-heartbeat")
@require_auth(roles={"child"})
def child_learning_heartbeat():
    """儿童端定时上报学习时长（默认 30s），累加到 LearningLog。

    首次无 log_id 则新建当日一条日志并返回 log_id；后续带 log_id 续写同一条。
    若家长设置了每日/每周上限，通过 resolve_learning_heartbeat_seconds 截断或拒绝写入，
    返回 limit_reached + limits 供前端停止训练。
    """
    payload = request.get_json(silent=True) or {}
    log_id = payload.get("log_id")
    seconds = max(0, int(payload.get("seconds", 30)))
    uid = request.current_user.id

    allowed, reason = resolve_learning_heartbeat_seconds(uid, seconds)
    if allowed <= 0:
        return jsonify(
            {
                "ok": False,
                "limit_reached": True,
                "reason": reason or "limit",
                "limits": check_time_limits(uid),
            }
        )

    if log_id and not LearningLog.query.filter_by(id=log_id, child_user_id=uid).first():
        log_id = None

    if log_id:
        update_learning_log_duration(log_id, allowed)
    else:
        profile = get_or_create_profile(uid)
        log = create_learning_log(
            child_id=uid,
            duration_seconds=allowed,
            english_level=profile.english_level,
            difficulty_tier=profile.difficulty_tier,
        )
        db.session.flush()
        log_id = log.id

    db.session.commit()
    return jsonify(
        {
            "ok": True,
            "log_id": log_id,
            "applied_seconds": allowed,
            "limits": check_time_limits(uid),
        }
    )

# 获取儿童的学习日志。
@api_bp.get("/child/learning-logs")
@require_auth(roles={"child"})
def child_learning_logs():
    return jsonify({"logs": query_learning_logs(request.current_user.id, _days_arg())})

# 获取儿童的学习概览。
@api_bp.get("/child/learning-summary")
@require_auth(roles={"child"})
def child_learning_summary():
    return jsonify(query_learning_summary(request.current_user.id, _days_arg()))

# 获取儿童的每日/每周时长上限。
@api_bp.get("/child/time-limits")
@require_auth(roles={"child"})
def child_time_limits():
    data = check_time_limits(request.current_user.id)
    db.session.commit()
    return jsonify(data)

# 获取指定儿童的学习日志。
@api_bp.get("/parent/children/<int:child_id>/learning-logs")
@require_auth(roles={"parent"})
def parent_child_learning_logs(child_id: int):
    if not _get_owned_child(request.current_user, child_id):
        return jsonify({"error": "child not found"}), 404
    return jsonify({"logs": query_learning_logs(child_id, _days_arg())})

# 获取指定儿童的学习概览。
@api_bp.get("/parent/children/<int:child_id>/learning-summary")
@require_auth(roles={"parent"})
def parent_child_learning_summary(child_id: int):
    if not _get_owned_child(request.current_user, child_id):
        return jsonify({"error": "child not found"}), 404
    return jsonify(query_learning_summary(child_id, _days_arg()))

# 获取儿童的学习趋势。
@api_bp.get("/child/learning-trend")
@require_auth(roles={"child"})
def child_learning_trend():
    return jsonify(query_learning_trend(request.current_user.id, _days_arg()))

# 解析报告周期，默认 week。
def _resolve_report_period(raw: str | None) -> str:
    return raw if raw in ("day", "week", "month") else "week"

# 获取儿童的学习报告。
@api_bp.get("/child/learning-report")
@require_auth(roles={"child"})
def child_learning_report():
    period = _resolve_report_period(request.args.get("period", "week"))
    user = request.current_user
    report = generate_report(user.id, period, child_name=user.full_name or user.username)
    return jsonify(report)

# 导出儿童的学习日志。
@api_bp.get("/child/learning-export")
@require_auth(roles={"child"})
def child_learning_export():
    data = export_child_logs(request.current_user.id, _days_arg())
    return Response(
        data,
        mimetype=EXCEL_MIME,
        headers={"Content-Disposition": "attachment; filename=learning_records.xlsx"},
    )

# 获取指定儿童的学习趋势。
@api_bp.get("/parent/children/<int:child_id>/learning-trend")
@require_auth(roles={"parent"})
def parent_child_learning_trend(child_id: int):
    if not _get_owned_child(request.current_user, child_id):
        return jsonify({"error": "child not found"}), 404
    return jsonify(query_learning_trend(child_id, _days_arg()))

# 获取指定儿童的学习报告。
@api_bp.get("/parent/children/<int:child_id>/learning-report")
@require_auth(roles={"parent"})
def parent_child_learning_report(child_id: int):
    child = _get_owned_child(request.current_user, child_id)
    if not child:
        return jsonify({"error": "child not found"}), 404
    period = _resolve_report_period(request.args.get("period", "week"))
    return jsonify(generate_report(child_id, period, child_name=child.full_name or child.username))

# 导出指定儿童的学习日志。
@api_bp.get("/parent/children/<int:child_id>/learning-export")
@require_auth(roles={"parent"})
def parent_child_learning_export(child_id: int):
    child = _get_owned_child(request.current_user, child_id)
    if not child:
        return jsonify({"error": "child not found"}), 404
    data = export_child_logs(child_id, _days_arg())
    fname = f"{child.full_name or child.username}_learning.xlsx"
    return Response(
        data,
        mimetype=EXCEL_MIME,
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )

# 获取系统统计。
@api_bp.get("/admin/system-stats")
@require_auth(roles={"admin"})
def admin_system_stats():
    return jsonify(query_system_stats(_days_arg()))

# 导出系统统计。
@api_bp.get("/admin/system-export")
@require_auth(roles={"admin"})
def admin_system_export():
    data = export_system_logs(_days_arg())
    return Response(
        data,
        mimetype=EXCEL_MIME,
        headers={"Content-Disposition": "attachment; filename=system_learning_records.xlsx"},
    )


# ── 家长任务 ─────────────────────────────────────────────────────────────

def _task_to_dict(t: Task) -> dict:
    return {
        "id": t.id,
        "parent_id": t.parent_id,
        "child_id": t.child_id,
        "title": t.title,
        "requirements": t.requirements,
        "difficulty": t.difficulty,
        "deadline": t.deadline.isoformat() if t.deadline else None,
        "status": t.status,
        "remind_before_hours": t.remind_before_hours,
        "points_awarded": bool(t.points_awarded),
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }

# 规范化难度值，默认 1。
def _normalize_difficulty(raw, default: int = 1) -> int:
    try:
        d = int(raw)
        return d if d in VALID_TIERS else default
    except (TypeError, ValueError):
        return default

# 创建家长任务。
@api_bp.post("/parent/tasks")
@require_auth(roles={"parent"})
def parent_create_task():
    payload = request.get_json(silent=True) or {}
    parent = request.current_user
    child_id = payload.get("child_id")
    title = (payload.get("title") or "").strip()
    requirements = (payload.get("requirements") or "").strip()
    deadline_str = (payload.get("deadline") or "").strip()

    if not title:
        return jsonify({"error": "任务名称不能为空"}), 400
    if not child_id:
        return jsonify({"error": "请选择儿童"}), 400

    if not _get_owned_child(parent, child_id):
        return jsonify({"error": "儿童不存在"}), 404

    deadline = None
    if deadline_str:
        deadline = _parse_iso_datetime(deadline_str)
        if deadline is None:
            return jsonify({"error": "截止日期格式无效"}), 400

    remind_before_hours = max(0, _parse_int_or(payload.get("remind_before_hours", 24), 24) or 0)

    task = Task(
        parent_id=parent.id,
        child_id=child_id,
        title=title,
        requirements=requirements,
        difficulty=_normalize_difficulty(payload.get("difficulty", 1)),
        deadline=deadline,
        remind_before_hours=remind_before_hours,
    )
    db.session.add(task)
    db.session.commit()
    return jsonify({"ok": True, "task": _task_to_dict(task)})

# 获取家长任务列表。
@api_bp.get("/parent/tasks")
@require_auth(roles={"parent"})
def parent_list_tasks():
    parent = request.current_user
    child_id = request.args.get("child_id", type=int)
    q = Task.query.filter_by(parent_id=parent.id)
    if child_id:
        q = q.filter_by(child_id=child_id)
    tasks = q.order_by(Task.created_at.desc()).all()

    children = User.query.filter_by(parent_id=parent.id, role="child").all()
    child_map = {c.id: c.full_name or c.username for c in children}

    out = []
    for t in tasks:
        d = _task_to_dict(t)
        d["child_name"] = child_map.get(t.child_id, str(t.child_id))
        out.append(d)
    return jsonify({"tasks": out})

# 更新家长任务。
@api_bp.patch("/parent/tasks/<int:task_id>")
@require_auth(roles={"parent"})
def parent_update_task(task_id: int):
    task = Task.query.filter_by(id=task_id, parent_id=request.current_user.id).first()
    if not task:
        return jsonify({"error": "任务不存在"}), 404

    payload = request.get_json(silent=True) or {}
    title = payload.get("title")
    if isinstance(title, str) and title.strip():
        task.title = title.strip()

    requirements = payload.get("requirements")
    if isinstance(requirements, str):
        task.requirements = requirements.strip()

    if "difficulty" in payload:
        task.difficulty = _normalize_difficulty(payload.get("difficulty"), task.difficulty)

    if "deadline" in payload:
        deadline_str = payload.get("deadline")
        if isinstance(deadline_str, str) and deadline_str.strip():
            dl = _parse_iso_datetime(deadline_str)
            if dl is not None:
                task.deadline = dl

    status = payload.get("status")
    awarded = 0
    if status in VALID_TASK_STATUSES:
        task.status = status
        if status == "completed":
            awarded = _maybe_award_task_points(task)

    if "remind_before_hours" in payload:
        parsed = _parse_int_or(payload.get("remind_before_hours"), None)
        if parsed is not None:
            task.remind_before_hours = max(0, parsed)

    db.session.commit()
    resp = {"ok": True, "task": _task_to_dict(task)}
    if awarded:
        resp["points_awarded"] = awarded
    return jsonify(resp)

# 删除家长任务。
@api_bp.delete("/parent/tasks/<int:task_id>")
@require_auth(roles={"parent"})
def parent_delete_task(task_id: int):
    task = Task.query.filter_by(id=task_id, parent_id=request.current_user.id).first()
    if not task:
        return jsonify({"error": "任务不存在"}), 404
    db.session.delete(task)
    db.session.commit()
    return jsonify({"ok": True})

# 获取儿童的任务列表。
@api_bp.get("/child/tasks")
@require_auth(roles={"child"})
def child_list_tasks():
    """儿童视角的任务列表，额外附带 is_overdue / remind_now 字段。"""
    tasks = (
        Task.query.filter_by(child_id=request.current_user.id)
        .order_by(Task.created_at.desc())
        .all()
    )
    now = datetime.utcnow()
    out = []
    for t in tasks:
        d = _task_to_dict(t)
        is_overdue = bool(t.deadline and t.deadline < now and t.status != "completed")
        remind_now = False
        if t.deadline and t.status != "completed":
            delta = (t.deadline - now).total_seconds()
            remind_now = 0 < delta <= t.remind_before_hours * 3600
        d["is_overdue"] = is_overdue
        d["remind_now"] = remind_now
        out.append(d)
    return jsonify({"tasks": out})

# 若任务状态为已完成且未发放过，则发放积分，返回本次发放数量（未发放返回 0）。
def _maybe_award_task_points(task: Task) -> int:
    """若任务状态为已完成且未发放过，则发放积分，返回本次发放数量（未发放返回 0）。"""
    if task.status != "completed" or task.points_awarded:
        return 0
    tx = award_task_points(task.child_id, task.id, task.difficulty, task.title)
    task.points_awarded = True
    return int(tx.delta or 0)

# 更新儿童任务状态。
@api_bp.patch("/child/tasks/<int:task_id>/status")
@require_auth(roles={"child"})
def child_update_task_status(task_id: int):
    task = Task.query.filter_by(id=task_id, child_id=request.current_user.id).first()
    if not task:
        return jsonify({"error": "任务不存在"}), 404
    payload = request.get_json(silent=True) or {}
    status = payload.get("status")
    awarded = 0
    if status in {"in_progress", "completed"}:
        task.status = status
        if status == "completed":
            awarded = _maybe_award_task_points(task)
    db.session.commit()
    resp = {"ok": True, "task": _task_to_dict(task)}
    if awarded:
        resp["points_awarded"] = awarded
        resp["points_balance"] = get_balance(task.child_id)
    return jsonify(resp)


# ── 积分与奖励商店 ───────────────────────────────────────────────────────

REWARD_IMAGE_MAX_BYTES = 5 * 1024 * 1024  # 允许上送的 base64 图片最大原始字节数（~6.7MB 字符）


def _reward_to_dict(r: RewardItem, child_name: str | None = None) -> dict:
    return {
        "id": r.id,
        "parent_id": r.parent_id,
        "child_user_id": r.child_user_id,
        "child_name": child_name,
        "title": r.title,
        "description": r.description,
        "image_url": r.image_url,
        "cost_points": r.cost_points,
        "stock": r.stock,
        "is_active": bool(r.is_active),
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def _redemption_to_dict(rd: Redemption, child_name: str | None = None) -> dict:
    return {
        "id": rd.id,
        "child_user_id": rd.child_user_id,
        "child_name": child_name,
        "parent_id": rd.parent_id,
        "reward_id": rd.reward_id,
        "reward_title": rd.reward_title,
        "cost_points": rd.cost_points,
        "status": rd.status,
        "note": rd.note,
        "created_at": rd.created_at.isoformat() if rd.created_at else None,
        "updated_at": rd.updated_at.isoformat() if rd.updated_at else None,
    }


def _validate_image(image_url: str) -> tuple[bool, str]:
    """简单校验：允许 http(s) 外链或 data:image/...;base64,...；同时限制 base64 大小。"""
    if not image_url:
        return True, ""
    if image_url.startswith(("http://", "https://")):
        return True, ""
    if image_url.startswith("data:image/"):
        if len(image_url) > REWARD_IMAGE_MAX_BYTES * 4 // 3 + 100:
            return False, "图片过大（建议不超过 2MB）"
        return True, ""
    return False, "图片格式不支持（请使用 http/https 链接或 base64 数据 URL）"

# 获取指定家长拥有的奖励。
def _get_owned_reward(parent_user: User, reward_id: int) -> RewardItem | None:
    return RewardItem.query.filter_by(id=reward_id, parent_id=parent_user.id).first()

# 规范化整数，默认 default，最小值为 minimum。
def _normalize_int(value, default: int, minimum: int | None = None) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        return default
    if minimum is not None and v < minimum:
        return minimum
    return v


# 获取家长奖励列表。
@api_bp.get("/parent/rewards")
@require_auth(roles={"parent"})
def parent_list_rewards():
    parent = request.current_user
    items = (
        RewardItem.query.filter_by(parent_id=parent.id)
        .order_by(RewardItem.created_at.desc())
        .all()
    )
    children = User.query.filter_by(parent_id=parent.id, role="child").all()
    name_map = {c.id: c.full_name or c.username for c in children}
    return jsonify(
        {
            "rewards": [_reward_to_dict(r, name_map.get(r.child_user_id)) for r in items],
        }
    )

# 创建家长奖励。
@api_bp.post("/parent/rewards")
@require_auth(roles={"parent"})
def parent_create_reward():
    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip()
    if not title:
        return jsonify({"error": "请填写奖励名称"}), 400

    cost_points = _normalize_int(payload.get("cost_points", 10), 10, minimum=1)
    stock = _normalize_int(payload.get("stock", -1), -1)  # -1 不限
    image_url = (payload.get("image_url") or "").strip()
    ok, err = _validate_image(image_url)
    if not ok:
        return jsonify({"error": err}), 400

    child_user_id = payload.get("child_user_id")
    if child_user_id is not None:
        try:
            child_user_id = int(child_user_id)
        except (TypeError, ValueError):
            return jsonify({"error": "child_user_id 无效"}), 400
        if child_user_id and not _get_owned_child(request.current_user, child_user_id):
            return jsonify({"error": "儿童不存在"}), 404
        if not child_user_id:
            child_user_id = None

    item = RewardItem(
        parent_id=request.current_user.id,
        child_user_id=child_user_id,
        title=title,
        description=(payload.get("description") or "").strip(),
        image_url=image_url,
        cost_points=cost_points,
        stock=stock,
        is_active=bool(payload.get("is_active", True)),
    )
    db.session.add(item)
    db.session.commit()
    return jsonify({"ok": True, "reward": _reward_to_dict(item)})

# 更新家长奖励。
@api_bp.patch("/parent/rewards/<int:reward_id>")
@require_auth(roles={"parent"})
def parent_update_reward(reward_id: int):
    item = _get_owned_reward(request.current_user, reward_id)
    if not item:
        return jsonify({"error": "奖励不存在"}), 404
    payload = request.get_json(silent=True) or {}

    if "title" in payload:
        t = (payload.get("title") or "").strip()
        if t:
            item.title = t
    if "description" in payload:
        item.description = (payload.get("description") or "").strip()
    if "image_url" in payload:
        img = (payload.get("image_url") or "").strip()
        ok, err = _validate_image(img)
        if not ok:
            return jsonify({"error": err}), 400
        item.image_url = img
    if "cost_points" in payload:
        item.cost_points = _normalize_int(payload.get("cost_points"), item.cost_points, minimum=1)
    if "stock" in payload:
        item.stock = _normalize_int(payload.get("stock"), item.stock)
    if "is_active" in payload:
        item.is_active = bool(payload.get("is_active"))
    if "child_user_id" in payload:
        cid = payload.get("child_user_id")
        if cid in (None, 0, "", "0"):
            item.child_user_id = None
        else:
            try:
                cid = int(cid)
            except (TypeError, ValueError):
                return jsonify({"error": "child_user_id 无效"}), 400
            if not _get_owned_child(request.current_user, cid):
                return jsonify({"error": "儿童不存在"}), 404
            item.child_user_id = cid

    db.session.commit()
    return jsonify({"ok": True, "reward": _reward_to_dict(item)})

# 删除家长奖励。
@api_bp.delete("/parent/rewards/<int:reward_id>")
@require_auth(roles={"parent"})
def parent_delete_reward(reward_id: int):
    item = _get_owned_reward(request.current_user, reward_id)
    if not item:
        return jsonify({"error": "奖励不存在"}), 404
    db.session.delete(item)
    db.session.commit()
    return jsonify({"ok": True})

# 获取指定儿童的积分。
@api_bp.get("/parent/children/<int:child_id>/points")
@require_auth(roles={"parent"})
def parent_child_points(child_id: int):
    if not _get_owned_child(request.current_user, child_id):
        return jsonify({"error": "child not found"}), 404
    txs = list_transactions(child_id, limit=50)
    return jsonify(
        {
            "balance": get_balance(child_id),
            "transactions": [transaction_to_dict(t) for t in txs],
        }
    )

# 获取家长兑换记录列表。
@api_bp.get("/parent/redemptions")
@require_auth(roles={"parent"})
def parent_list_redemptions():
    parent = request.current_user
    status = request.args.get("status")
    q = Redemption.query.filter_by(parent_id=parent.id)
    if status in {"pending", "delivered", "rejected"}:
        q = q.filter_by(status=status)
    items = q.order_by(Redemption.created_at.desc()).limit(200).all()
    children = User.query.filter_by(parent_id=parent.id, role="child").all()
    name_map = {c.id: c.full_name or c.username for c in children}
    return jsonify(
        {
            "redemptions": [_redemption_to_dict(rd, name_map.get(rd.child_user_id)) for rd in items],
        }
    )

# 更新家长兑换记录状态。
@api_bp.patch("/parent/redemptions/<int:redemption_id>")
@require_auth(roles={"parent"})
def parent_update_redemption(redemption_id: int):
    parent = request.current_user
    rd = Redemption.query.filter_by(id=redemption_id, parent_id=parent.id).first()
    if not rd:
        return jsonify({"error": "兑换记录不存在"}), 404
    payload = request.get_json(silent=True) or {}
    new_status = payload.get("status")
    if new_status not in {"pending", "delivered", "rejected"}:
        return jsonify({"error": "status 无效"}), 400

    if rd.status == new_status:
        return jsonify({"ok": True, "redemption": _redemption_to_dict(rd)})

    if new_status == "rejected" and rd.status == "pending":
        # 退回积分并恢复库存
        refund_for_redemption(rd.child_user_id, rd.id, rd.cost_points, rd.reward_title)
        reward = RewardItem.query.filter_by(id=rd.reward_id).first() if rd.reward_id else None
        if reward and reward.stock >= 0:
            reward.stock += 1
    elif new_status == "pending" and rd.status == "rejected":
        # 不允许从 rejected 回到 pending（避免重复计费）
        return jsonify({"error": "已拒绝的兑换不能恢复"}), 400

    rd.status = new_status
    if "note" in payload and isinstance(payload.get("note"), str):
        rd.note = payload.get("note", "").strip()[:255]
    db.session.commit()
    return jsonify({"ok": True, "redemption": _redemption_to_dict(rd)})

# 获取指定儿童的积分。
@api_bp.get("/child/points")
@require_auth(roles={"child"})
def child_get_points():
    me = request.current_user
    txs = list_transactions(me.id, limit=50)
    return jsonify(
        {
            "balance": get_balance(me.id),
            "transactions": [transaction_to_dict(t) for t in txs],
        }
    )

# 获取儿童的奖励列表。
@api_bp.get("/child/rewards")
@require_auth(roles={"child"})
def child_list_rewards():
    """儿童可看到的奖励：自己家长的上架商品，且没有绑定到其他孩子。"""
    me = request.current_user
    if not me.parent_id:
        return jsonify({"rewards": [], "balance": get_balance(me.id)})
    items = (
        RewardItem.query.filter_by(parent_id=me.parent_id, is_active=True)
        .filter((RewardItem.child_user_id.is_(None)) | (RewardItem.child_user_id == me.id))
        .order_by(RewardItem.created_at.desc())
        .all()
    )
    return jsonify(
        {
            "rewards": [_reward_to_dict(r) for r in items],
            "balance": get_balance(me.id),
        }
    )

# 兑换奖励。
@api_bp.post("/child/rewards/<int:reward_id>/redeem")
@require_auth(roles={"child"})
def child_redeem_reward(reward_id: int):
    me = request.current_user
    if not me.parent_id:
        return jsonify({"error": "未绑定家长"}), 400
    item = RewardItem.query.filter_by(id=reward_id, parent_id=me.parent_id).first()
    if not item or not item.is_active:
        return jsonify({"error": "奖励已下架或不存在"}), 404
    if item.child_user_id is not None and item.child_user_id != me.id:
        return jsonify({"error": "你没有权限兑换此奖励"}), 403
    if item.stock == 0:
        return jsonify({"error": "库存不足"}), 400

    balance = get_balance(me.id)
    if balance < item.cost_points:
        return jsonify({"error": f"积分不足（当前 {balance} / 需要 {item.cost_points}）"}), 400

    redemption = Redemption(
        child_user_id=me.id,
        parent_id=me.parent_id,
        reward_id=item.id,
        reward_title=item.title,
        cost_points=item.cost_points,
        status="pending",
    )
    db.session.add(redemption)
    db.session.flush()  # 获取 id 用于流水关联

    deduct_for_redemption(me.id, redemption.id, item.cost_points, item.title)
    if item.stock > 0:
        item.stock -= 1
    db.session.commit()

    return jsonify(
        {
            "ok": True,
            "redemption": _redemption_to_dict(redemption),
            "balance": get_balance(me.id),
        }
    )

# 获取儿童的兑换记录列表。
@api_bp.get("/child/redemptions")
@require_auth(roles={"child"})
def child_list_redemptions():
    me = request.current_user
    items = (
        Redemption.query.filter_by(child_user_id=me.id)
        .order_by(Redemption.created_at.desc())
        .limit(100)
        .all()
    )
    return jsonify({"redemptions": [_redemption_to_dict(rd) for rd in items]})
