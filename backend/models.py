"""SQLAlchemy 数据模型：用户与登录会话、对话与视觉记录、儿童学习档案与日志、家长任务等。"""
from datetime import datetime

from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.types import Text

from extensions import db

# 图片 base64 data URL 可能超过 64KB，单条记录上限放宽到 MEDIUMTEXT（16MB）；
# 非 MySQL 方言（例如 SQLite 测试）退回到普通 TEXT 避免不兼容。
LongImageText = Text().with_variant(MEDIUMTEXT(), "mysql")


class User(db.Model):
    """系统用户：家长 / 儿童 / 管理员；儿童通过 parent_id 归属家长。"""
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(16), nullable=False, index=True)  # parent / child / admin
    full_name = db.Column(db.String(128), nullable=False)
    email = db.Column(db.String(128), nullable=True, unique=True)
    phone = db.Column(db.String(32), nullable=True, unique=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    parent_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    failed_login_attempts = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class LoginSession(db.Model):
    """API 鉴权令牌及过期时间，对应前端 localStorage 中的 token。"""
    __tablename__ = "login_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    token = db.Column(db.String(128), nullable=False, unique=True, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class RegisterVerification(db.Model):
    """注册验证码：target 为 email 或 phone，发送后 10 分钟内有效。"""
    __tablename__ = "register_verifications"

    id = db.Column(db.Integer, primary_key=True)
    target = db.Column(db.String(128), nullable=False, unique=True, index=True)  # email or phone
    code = db.Column(db.String(8), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class ConversationRecord(db.Model):
    """对话记录：一次交互的完整原始文本及场景/情绪/手势。"""
    __tablename__ = "conversation_records"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(64), nullable=False, default="guest")
    scene = db.Column(db.String(64), nullable=False)
    emotion = db.Column(db.String(32), nullable=False, default="neutral")
    gesture = db.Column(db.String(32), nullable=False, default="none")
    user_text = db.Column(db.Text, nullable=False)
    ai_text = db.Column(db.Text, nullable=False)
    pronunciation_feedback = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class VisionRecord(db.Model):
    """视觉记录：每次 /vision/analyze 的场景/情绪/手势结果。"""
    __tablename__ = "vision_records"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(64), nullable=False, index=True)
    scene = db.Column(db.String(64), nullable=False)
    emotion = db.Column(db.String(32), nullable=False)
    gesture = db.Column(db.String(32), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class ChildLearningProfile(db.Model):
    """儿童学习档案：英语水平、难度、发音统计；家长可设每日/每周最大学习时长（分钟，空为不限制）。"""
    __tablename__ = "child_learning_profiles"

    id = db.Column(db.Integer, primary_key=True)
    child_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    english_level = db.Column(db.String(32), nullable=False, default="beginner")  # beginner / intermediate / advanced
    difficulty_tier = db.Column(db.Integer, nullable=False, default=1)  # 1初 2中 3高
    manual_difficulty_lock = db.Column(db.Boolean, nullable=False, default=False)
    recent_scores_json = db.Column(db.Text, nullable=False, default="[]")
    pronunciation_errors_json = db.Column(db.Text, nullable=False, default="{}")
    total_dialogue_tasks = db.Column(db.Integer, nullable=False, default=0)
    cumulative_pronunciation_score = db.Column(db.Integer, nullable=False, default=0)
    pronunciation_attempts = db.Column(db.Integer, nullable=False, default=0)
    max_daily_minutes = db.Column(db.Integer, nullable=True)
    max_weekly_minutes = db.Column(db.Integer, nullable=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class DialogueSession(db.Model):
    """儿童一次连续口语对话会话（多轮 DialogueTurn）；ended_at 非空表示已结束。"""
    __tablename__ = "dialogue_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(64), nullable=False, index=True)
    scene = db.Column(db.String(64), nullable=False)
    english_level = db.Column(db.String(32), nullable=False, default="beginner")
    difficulty_tier = db.Column(db.Integer, nullable=False, default=1)
    started_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    ended_at = db.Column(db.DateTime, nullable=True)


class DialogueTurn(db.Model):
    """对话轮次：user / assistant 两种角色，按创建顺序依次排列。"""
    __tablename__ = "dialogue_turns"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("dialogue_sessions.id"), nullable=False, index=True)
    role = db.Column(db.String(16), nullable=False)  # user / assistant
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class LearningLog(db.Model):
    """学习行为日志（按自然日一条或多条）：时长累加、轮次、发音分、场景情绪等；用于统计与家长时长上限。
    保留约 1 年，启动时 purge_expired_logs 清理。"""
    __tablename__ = "learning_logs"

    id = db.Column(db.Integer, primary_key=True)
    child_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = db.Column(db.Integer, db.ForeignKey("dialogue_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    date = db.Column(db.Date, nullable=False, index=True)

    duration_seconds = db.Column(db.Integer, nullable=False, default=0)
    dialogue_turns = db.Column(db.Integer, nullable=False, default=0)
    pronunciation_score = db.Column(db.Integer, nullable=True)
    pronunciation_attempts = db.Column(db.Integer, nullable=False, default=0)
    error_words_json = db.Column(db.Text, nullable=False, default="[]")

    scene = db.Column(db.String(64), nullable=True)
    emotion_summary = db.Column(db.String(64), nullable=True)
    task_completed = db.Column(db.Boolean, nullable=False, default=False)

    english_level = db.Column(db.String(32), nullable=True)
    difficulty_tier = db.Column(db.Integer, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class Task(db.Model):
    """家长为儿童布置的任务：名称、要求、难度、截止时间与提前提醒小时数。

    points_awarded=True 表示完成后已经发放过积分奖励，用于防止重复发放。
    """
    __tablename__ = "tasks"

    id = db.Column(db.Integer, primary_key=True)
    parent_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    child_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    requirements = db.Column(db.Text, nullable=False, default="")
    difficulty = db.Column(db.Integer, nullable=False, default=1)
    deadline = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="pending")
    remind_before_hours = db.Column(db.Integer, nullable=False, default=24)
    points_awarded = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class PointsTransaction(db.Model):
    """积分流水：儿童账户每一笔积分增减（任务完成奖励 / 兑换扣减 / 兑换退回）。

    delta 为正数表示增加，负数表示扣减；reason 为 earn_task / redeem / refund 等。
    source_type + source_id 指向触发该笔的业务对象（如 task / redemption）。
    """
    __tablename__ = "points_transactions"

    id = db.Column(db.Integer, primary_key=True)
    child_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    delta = db.Column(db.Integer, nullable=False)
    balance_after = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(32), nullable=False, default="manual")
    source_type = db.Column(db.String(32), nullable=True)
    source_id = db.Column(db.Integer, nullable=True)
    note = db.Column(db.String(255), nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)


class RewardItem(db.Model):
    """家长上传的奖励商品：名称、图片（base64 数据 URL 或外链）、所需积分、库存。

    child_user_id 为 NULL 表示对该家长名下所有孩子开放；否则仅某个孩子可兑换。
    is_active=False 表示暂时下架。
    """
    __tablename__ = "reward_items"

    id = db.Column(db.Integer, primary_key=True)
    parent_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    child_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    image_url = db.Column(LongImageText, nullable=False, default="")
    cost_points = db.Column(db.Integer, nullable=False, default=10)
    stock = db.Column(db.Integer, nullable=False, default=-1)  # -1 表示不限库存
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class Redemption(db.Model):
    """积分兑换记录：儿童发起兑换，扣减积分；家长可标记 delivered 或 rejected。

    rejected 时会退回积分并恢复库存。status: pending / delivered / rejected。
    """
    __tablename__ = "redemptions"

    id = db.Column(db.Integer, primary_key=True)
    child_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reward_id = db.Column(
        db.Integer, db.ForeignKey("reward_items.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reward_title = db.Column(db.String(200), nullable=False)
    cost_points = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(16), nullable=False, default="pending")
    note = db.Column(db.String(255), nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
