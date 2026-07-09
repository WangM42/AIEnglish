"""儿童学习档案、LearningLog 聚合统计、家长设置的每日/每周时长上限与心跳截断逻辑。"""
import json
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func

from extensions import db
from models import ChildLearningProfile, LearningLog, User


# ── JSON 列的序列化/反序列化小工具 ────────────────────────────────────────
def _parse_scores(raw: str | None) -> list[int]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return [int(x) for x in data if isinstance(x, (int, float))][-10:]
    except Exception:
        return []

#序列化分数
def _dump_scores(scores: list[int]) -> str:
    return json.dumps(scores[-10:])

#反序列化错误
def _parse_errors(raw: str | None) -> dict[str, int]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return {str(k): int(v) for k, v in data.items()}
    except Exception:
        return {}

#序列化错误
def _dump_errors(errs: dict[str, int]) -> str:
    return json.dumps(errs)

#获取或创建学习档案
def get_or_create_profile(child_id: int) -> ChildLearningProfile:
    """按儿童用户 id 取或初始化一条学习档案"""
    row = ChildLearningProfile.query.filter_by(child_user_id=child_id).first()
    #如果存在，则返回
    if row:
        return row
    #如果不存在，则创建学习档案
    row = ChildLearningProfile(
        child_user_id=child_id,
        english_level="beginner",
        difficulty_tier=1,
        manual_difficulty_lock=False,
        recent_scores_json="[]",
        pronunciation_errors_json="{}",
        total_dialogue_tasks=0,
        cumulative_pronunciation_score=0,
        pronunciation_attempts=0,
    )
    #添加到数据库
    db.session.add(row)
    #刷新数据库
    db.session.flush()
    return row

#将档案对象转换为前端 friendly 的 dict
def profile_to_dict(p: ChildLearningProfile) -> dict[str, Any]:
    #计算平均分数
    avg_score = (
        round(p.cumulative_pronunciation_score / p.pronunciation_attempts, 1)
        if p.pronunciation_attempts
        else None
    )
    return {
        "english_level": p.english_level,
        "difficulty_tier": p.difficulty_tier,
        "manual_difficulty_lock": p.manual_difficulty_lock,
        "recent_scores": _parse_scores(p.recent_scores_json),
        "pronunciation_error_top": sorted(
            _parse_errors(p.pronunciation_errors_json).items(), key=lambda x: -x[1]
        )[:10],
        "total_dialogue_tasks": p.total_dialogue_tasks,
        "avg_pronunciation_score": avg_score,
        "max_daily_minutes": p.max_daily_minutes,
        "max_weekly_minutes": p.max_weekly_minutes,
    }

#记录发音结果
def record_pronunciation_result(child_id: int, score: int, weak_words: list[str]) -> ChildLearningProfile:
    #获取或创建学习档案
    p = get_or_create_profile(child_id)
    #限制分数范围
    clamped = max(0, min(100, score))
    #增加发音次数
    p.pronunciation_attempts += 1
    #增加累计分数
    p.cumulative_pronunciation_score += clamped
    #解析错误
    errs = _parse_errors(p.pronunciation_errors_json)
    #遍历错误单词
    for raw in weak_words:
        #限制单词长度
        w = raw.strip().lower()[:64]
        #如果单词不为空，则增加错误次数
        if w:
            errs[w] = errs.get(w, 0) + 1
    p.pronunciation_errors_json = _dump_errors(errs)
    #解析分数
    scores = _parse_scores(p.recent_scores_json)
    scores.append(clamped)
    #序列化分数
    p.recent_scores_json = _dump_scores(scores)

    if not p.manual_difficulty_lock and len(scores) >= 3:
        last3 = scores[-3:]
        # 连续 3 次 ≥90 升一档；连续 3 次 ≤50 降一档
        if all(s >= 90 for s in last3) and p.difficulty_tier < 3:
            p.difficulty_tier += 1
        elif all(s <= 50 for s in last3) and p.difficulty_tier > 1:
            p.difficulty_tier -= 1

    return p

#增加对话任务
def increment_dialogue_task(child_id: int) -> ChildLearningProfile:
    p = get_or_create_profile(child_id)
    p.total_dialogue_tasks += 1
    return p

#创建学习日志
def create_learning_log(
    child_id: int,
    session_id: int | None = None,
    duration_seconds: int = 0,
    dialogue_turns: int = 0,
    pronunciation_score: int | None = None,
    pronunciation_attempts: int = 0,
    error_words: list[str] | None = None,
    scene: str | None = None,
    emotion_summary: str | None = None,
    task_completed: bool = False,
    english_level: str | None = None,
    difficulty_tier: int | None = None,
) -> LearningLog:
    """新建一条当日学习日志（date=今天）"""
    log = LearningLog(
        child_user_id=child_id,
        session_id=session_id,
        date=date.today(),
        duration_seconds=max(0, duration_seconds),
        dialogue_turns=dialogue_turns,
        pronunciation_score=pronunciation_score,
        pronunciation_attempts=pronunciation_attempts,
        error_words_json=json.dumps(error_words or []),
        scene=scene,
        emotion_summary=emotion_summary,
        task_completed=task_completed,
        english_level=english_level,
        difficulty_tier=difficulty_tier,
    )
    db.session.add(log)
    return log

#更新学习日志时长
def update_learning_log_duration(log_id: int, extra_seconds: int) -> None:
    log = LearningLog.query.get(log_id)
    if log:
        log.duration_seconds += max(0, extra_seconds)

#查询学习日志
def query_learning_logs(child_id: int, days: int = 30) -> list[dict]:
    since = date.today() - timedelta(days=days)
    logs = (
        LearningLog.query
        .filter(LearningLog.child_user_id == child_id, LearningLog.date >= since)
        .order_by(LearningLog.created_at.desc())
        .all()
    )
    return [_log_to_dict(lg) for lg in logs]


#获取周开始日期
def _week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())

#获取今日和本周的学习时长
def _sum_durations(child_id: int) -> tuple[int, int]:
    #获取今日日期
    today = date.today()
    start_of_week = _week_start(today)
    #获取本周学习日志
    week_logs = LearningLog.query.filter(
        LearningLog.child_user_id == child_id,
        LearningLog.date >= start_of_week,
    ).all()
    #获取今日学习时长
    today_seconds = sum(lg.duration_seconds for lg in week_logs if lg.date == today)
    #获取本周学习时长
    week_seconds = sum(lg.duration_seconds for lg in week_logs)
    return today_seconds, week_seconds

#检查时间限制
def check_time_limits(child_id: int) -> dict:
    #获取或创建学习档案
    p = get_or_create_profile(child_id)
    today_seconds, week_seconds = _sum_durations(child_id)
    #计算今日和本周的学习时长
    today_minutes = round(today_seconds / 60, 1)
    week_minutes = round(week_seconds / 60, 1)
    #获取每日和每周的学习时长限制
    daily_limit = p.max_daily_minutes
    weekly_limit = p.max_weekly_minutes
    #检查每日和每周的学习时长是否超过限制
    daily_exceeded = bool(daily_limit and today_minutes >= daily_limit)
    #检查每周的学习时长是否超过限制
    weekly_exceeded = bool(weekly_limit and week_minutes >= weekly_limit)

    return {
        "today_minutes": today_minutes,
        "week_minutes": week_minutes,
        "max_daily_minutes": daily_limit,
        "max_weekly_minutes": weekly_limit,
        "daily_exceeded": daily_exceeded,
        "weekly_exceeded": weekly_exceeded,
        "exceeded": daily_exceeded or weekly_exceeded,
    }

#截断心跳秒数
def resolve_learning_heartbeat_seconds(child_id: int, proposed_seconds: int) -> tuple[int, str | None]:
    #如果心跳秒数小于等于0，则返回0和None
    if proposed_seconds <= 0:
        return 0, None
    #获取或创建学习档案
    p = get_or_create_profile(child_id)
    if not p.max_daily_minutes and not p.max_weekly_minutes:
        return proposed_seconds, None
    #获取今日和本周的学习时长
    today_seconds, week_seconds = _sum_durations(child_id)
    allowed = proposed_seconds
    #检查每日的学习时长是否超过限制
    if p.max_daily_minutes:
        remain = max(0, p.max_daily_minutes * 60 - today_seconds)
        if remain == 0:
            return 0, "daily"
        allowed = min(allowed, remain)
    #检查每周的学习时长是否超过限制
    if p.max_weekly_minutes:
        remain = max(0, p.max_weekly_minutes * 60 - week_seconds)
        if remain == 0:
            return 0, "weekly"
        allowed = min(allowed, remain)

    if allowed <= 0:
        return 0, "weekly" if p.max_weekly_minutes else "daily"
    return allowed, None

#汇总统计
def query_learning_summary(child_id: int, days: int = 30) -> dict:
    #获取近N天的学习日志
    since = date.today() - timedelta(days=days)
    #获取学习日志
    logs = (
        LearningLog.query
        .filter(LearningLog.child_user_id == child_id, LearningLog.date >= since)
        .all()
    )
    #获取总时长
    total_duration = sum(lg.duration_seconds for lg in logs)
    #获取总对话轮次
    total_turns = sum(lg.dialogue_turns for lg in logs)
    #获取完成任务数
    completed = sum(1 for lg in logs if lg.task_completed)
    #获取发音分数
    scores = [lg.pronunciation_score for lg in logs if lg.pronunciation_score is not None]
    #获取平均分数
    avg_score = round(sum(scores) / len(scores), 1) if scores else None
    #获取发音次数
    pron_attempts = sum(lg.pronunciation_attempts for lg in logs)
    #获取错误单词
    all_errors: dict[str, int] = {}
    #获取情绪分布
    emotions: dict[str, int] = {}
    #遍历学习日志
    for lg in logs:
        #获取错误单词
        for w in json.loads(lg.error_words_json or "[]"):
            #增加错误单词次数
            all_errors[w] = all_errors.get(w, 0) + 1
        #获取情绪分布
        if lg.emotion_summary:
            #增加情绪次数
            emotions[lg.emotion_summary] = emotions.get(lg.emotion_summary, 0) + 1

    #返回统计结果
    return {
        "days": days,
        "total_duration_seconds": total_duration,
        "total_duration_display": _format_duration(total_duration),
        "total_sessions": len(logs),
        "completed_sessions": completed,
        "total_dialogue_turns": total_turns,
        "avg_pronunciation_score": avg_score,
        "total_pronunciation_attempts": pron_attempts,
        "top_error_words": sorted(all_errors.items(), key=lambda x: -x[1])[:10],
        "emotion_distribution": emotions,
    }


#查询学习趋势
def query_learning_trend(child_id: int, days: int = 30) -> dict:
    #获取近N天的学习日志
    since = date.today() - timedelta(days=days)
    #获取学习日志
    rows = (
        db.session.query(
            LearningLog.date,
            func.sum(LearningLog.duration_seconds).label("dur"),
            func.sum(LearningLog.dialogue_turns).label("turns"),
            func.avg(LearningLog.pronunciation_score).label("avg_score"),
            func.count(LearningLog.id).label("sessions"),
        )
        .filter(LearningLog.child_user_id == child_id, LearningLog.date >= since)
        .group_by(LearningLog.date)
        .order_by(LearningLog.date.asc())
        .all()
    )
    dates, duration_minutes, dialogue_turns, pronunciation_scores, sessions = [], [], [], [], []
    #遍历学习日志
    for r in rows:
        #获取日期
        dates.append(r.date.isoformat())
        duration_minutes.append(round(float(r.dur or 0) / 60, 1))
        dialogue_turns.append(int(r.turns or 0))
        pronunciation_scores.append(round(float(r.avg_score), 1) if r.avg_score is not None else None)
        sessions.append(int(r.sessions or 0))
    return {
        "dates": dates,
        "duration_minutes": duration_minutes,
        "dialogue_turns": dialogue_turns,
        "pronunciation_scores": pronunciation_scores,
        "sessions": sessions,
    }

#查询系统统计   
def query_system_stats(days: int = 30) -> dict:
    #获取近N天的学习日志
    since = date.today() - timedelta(days=days)
    #获取今日日期
    today = date.today()
    #获取儿童用户数
    total_children = User.query.filter_by(role="child", is_active=True).count()
    #获取学习日志
    logs = LearningLog.query.filter(LearningLog.date >= since).all()
    today_ids = {lg.child_user_id for lg in logs if lg.date == today}
    #获取总时长
    total_duration = sum(lg.duration_seconds for lg in logs)
    #获取总对话轮次
    total_turns = sum(lg.dialogue_turns for lg in logs)
    #获取完成任务数
    completed = sum(1 for lg in logs if lg.task_completed)
    #获取发音分数
    scores = [lg.pronunciation_score for lg in logs if lg.pronunciation_score is not None]
    #获取平均分数
    avg_score = round(sum(scores) / len(scores), 1) if scores else None
    #获取发音次数
    pron_attempts = sum(lg.pronunciation_attempts for lg in logs)
    #获取每日活跃用户
    daily_active: dict[str, set] = defaultdict(set)
    #获取每日会话数
    daily_sessions: dict[str, int] = defaultdict(int)
    #获取场景分布
    scenes: dict[str, int] = defaultdict(int)
    #获取情绪分布
    emotions: dict[str, int] = defaultdict(int)
    #获取错误单词分布
    all_errors: dict[str, int] = defaultdict(int)
    #遍历学习日志
    for lg in logs:
        #获取日期
        d_str = lg.date.isoformat()
        #增加每日活跃用户
        daily_active[d_str].add(lg.child_user_id)
        #增加每日会话数
        daily_sessions[d_str] += 1
        #增加场景分布
        if lg.scene:
            #增加场景次数
            scenes[lg.scene] += 1
        #增加情绪分布
        if lg.emotion_summary:
            #增加情绪次数
            emotions[lg.emotion_summary] += 1
        #遍历错误单词
        for w in json.loads(lg.error_words_json or "[]"):
            #增加错误单词次数
            all_errors[w] += 1
    #获取所有日期
    all_dates = sorted(daily_active.keys())
    #返回统计结果
    return {
        "days": days,
        "total_children": total_children,
        "active_today": len(today_ids),
        "total_sessions": len(logs),
        "completed_sessions": completed,
        "total_duration_seconds": total_duration,
        "total_duration_display": _format_duration(total_duration),
        "total_dialogue_turns": total_turns,
        "avg_pronunciation_score": avg_score,
        "total_pronunciation_attempts": pron_attempts,
        "trend_dates": all_dates,
        "trend_daily_active": [len(daily_active.get(d, set())) for d in all_dates],
        "trend_daily_sessions": [daily_sessions.get(d, 0) for d in all_dates],
        "scene_distribution": dict(scenes),
        "emotion_distribution": dict(emotions),
        "top_error_words": sorted(all_errors.items(), key=lambda x: -x[1])[:10],
    }

#删除过期学习日志
def purge_expired_logs(retention_days: int = 365) -> int:
    #获取过期日期
    cutoff = date.today() - timedelta(days=retention_days)
    #删除过期学习日志
    deleted = LearningLog.query.filter(LearningLog.date < cutoff).delete()
    #提交事务
    db.session.commit()
    return deleted

#将学习日志对象转换为前端 friendly 的 dict
def _log_to_dict(lg: LearningLog) -> dict:
    return {
        "id": lg.id,
        "date": lg.date.isoformat(),
        "duration_seconds": lg.duration_seconds,
        "duration_display": _format_duration(lg.duration_seconds),
        "dialogue_turns": lg.dialogue_turns,
        "pronunciation_score": lg.pronunciation_score,
        "pronunciation_attempts": lg.pronunciation_attempts,
        "error_words": json.loads(lg.error_words_json or "[]"),
        "scene": lg.scene,
        "emotion_summary": lg.emotion_summary,
        "task_completed": lg.task_completed,
        "english_level": lg.english_level,
        "difficulty_tier": lg.difficulty_tier,
        "created_at": lg.created_at.isoformat() if lg.created_at else None,
    }

#格式化时长
def _format_duration(seconds: int) -> str:
    if seconds < 60: #如果秒数小于60，则返回秒数
        return f"{seconds}秒"
    m, s = divmod(seconds, 60) #如果分钟数小于60，则返回分钟数和秒数
    if m < 60:
        return f"{m}分{s}秒"
    h, m = divmod(m, 60) #如果小时数小于24，则返回小时数和分钟数
    return f"{h}时{m}分"
