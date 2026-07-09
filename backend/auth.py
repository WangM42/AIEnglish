"""登录与会话：密码哈希、签发 Bearer Token（login_sessions 表）、require_auth 角色校验。"""
import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db
from models import LoginSession, User


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    return check_password_hash(password_hash, password)


def create_session(user_id: int, remember_me: bool) -> str:
    """登录成功：生成随机 token，写入 DB，过期时间由「记住我」决定。"""
    token = secrets.token_urlsafe(48)
    ttl = timedelta(days=30) if remember_me else timedelta(hours=8)
    session = LoginSession(user_id=user_id, token=token, expires_at=datetime.utcnow() + ttl)
    db.session.add(session)
    db.session.commit()
    return token


def get_current_user():
    """从 Authorization: Bearer <token> 解析当前用户；过期或无效返回 None。"""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header.replace("Bearer ", "", 1).strip()
    if not token:
        return None

    session = LoginSession.query.filter_by(token=token).first()
    if not session:
        return None
    if session.expires_at < datetime.utcnow():
        db.session.delete(session)
        db.session.commit()
        return None

    user = User.query.get(session.user_id)
    if not user or not user.is_active:
        return None
    return user


def require_auth(roles: set[str] | None = None):
    """接口装饰器：401 未登录，403 角色不在 roles 内；成功则 request.current_user = User。"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user:
                return jsonify({"error": "unauthorized"}), 401
            if roles and user.role not in roles:
                return jsonify({"error": "forbidden"}), 403
            request.current_user = user
            return func(*args, **kwargs)

        return wrapper

    return decorator
