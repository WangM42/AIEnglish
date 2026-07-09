"""根据 LearningLog 聚合生成儿童日/周/月学习报告（与上期对比、薄弱词、文字建议）。"""
import json
from datetime import date, timedelta

from models import LearningLog

#收集学习日志
def _collect_logs(child_id: int, start: date, end: date) -> list[LearningLog]:
    return (
        LearningLog.query
        .filter(
            LearningLog.child_user_id == child_id,
            LearningLog.date >= start,
            LearningLog.date <= end,
        )
        .order_by(LearningLog.date.asc())
        .all()
    )

#汇总学习日志
def _aggregate(logs: list[LearningLog]) -> dict:
    #获取总时长
    total_dur = sum(lg.duration_seconds for lg in logs)
    #获取总轮次
    total_turns = sum(lg.dialogue_turns for lg in logs)
    #获取平均分
    scores = [lg.pronunciation_score for lg in logs if lg.pronunciation_score is not None]
    #获取平均分
    avg_score = round(sum(scores) / len(scores), 1) if scores else None
    #获取发音次数
    pron_attempts = sum(lg.pronunciation_attempts for lg in logs)
    #获取完成任务数
    completed = sum(1 for lg in logs if lg.task_completed)
    #获取错误词
    errors: dict[str, int] = {}
    #遍历学习日志
    for lg in logs:
        #遍历错误词
        for w in json.loads(lg.error_words_json or "[]"):
            errors[w] = errors.get(w, 0) + 1
    #返回汇总结果
    return {
        "total_duration_seconds": total_dur,
        "total_sessions": len(logs),
        "completed_sessions": completed,
        "total_dialogue_turns": total_turns,
        "avg_pronunciation_score": avg_score,
        "total_pronunciation_attempts": pron_attempts,
        "error_words": sorted(errors.items(), key=lambda x: -x[1])[:10],
    }

#格式化时长
def _fmt_dur(s: int) -> str:
    #如果时长小于60秒，则返回秒
    if s < 60:
        #返回秒
        return f"{s}秒"
    m, sec = divmod(s, 60)
    if m < 60:
        #返回分钟和秒
        return f"{m}分{sec}秒"
    #如果分钟小于60分钟，则返回小时和分钟
    h, m = divmod(m, 60)
    #返回小时和分钟
    return f"{h}时{m}分"

#计算百分比变化
def _pct_change(cur: float, prev: float) -> float:
    #如果上一期不为0，则计算百分比变化
    if prev > 0:
        #返回百分比变化
        return round((cur - prev) / prev * 100, 1)
    #如果上一期为0，则返回100%
    return 100.0 if cur > 0 else 0.0

#计算发音分数变化
def _progress(cur: dict, prev: dict) -> dict:
    #获取当前发音分数
    cs = cur["avg_pronunciation_score"]
    #获取上一期发音分数
    ps = prev["avg_pronunciation_score"]
    #如果当前发音分数或上一期发音分数为空，则返回无数据
    if cs is None or ps is None:
        #返回无数据
        score_trend, score_change = "no_data", 0
    else:
        #计算发音分数差
        diff = round(cs - ps, 1)
        #如果发音分数差大于2，则返回改善
        if diff > 2:
            score_trend = "improving"
        #如果发音分数差小于-2，则返回下降
        elif diff < -2:
            #返回下降
            score_trend = "declining"
        else:
            #返回稳定
            score_trend = "stable"
        #计算发音分数变化
        score_change = diff
    #返回发音分数变化
    return {
        "score_trend": score_trend,
        "score_change": score_change,
        "duration_change_pct": _pct_change(cur["total_duration_seconds"], prev["total_duration_seconds"]),
        "session_change_pct": _pct_change(cur["total_sessions"], prev["total_sessions"]),
    }

#生成建议
def _suggestions(cur: dict, progress: dict) -> list[str]:
    #初始化建议列表
    tips: list[str] = []
    #获取当前发音分数
    avg = cur["avg_pronunciation_score"]
    #如果当前发音分数不为空
    if avg is not None:
        #根据发音分数，添加不同的建议
        if avg < 50:
            tips.append("发音得分偏低，建议每天跟读示范句 3-5 遍，重点模仿语调和节奏。")
        elif avg < 70:
            tips.append("发音已有基础，建议关注易错单词的反复练习，争取突破 70 分。")
        elif avg < 90:
            tips.append("发音不错！可以尝试更长、更复杂的句子来提升流利度。")
        else:
            tips.append("发音非常棒！可以挑战更难的场景对话来保持水准。")
    #如果总学习次数为0
    if cur["total_sessions"] == 0:
        tips.append("本期没有学习记录，建议每天至少完成 1 次对话练习。")
    #如果总学习时长小于300秒
    elif cur["total_duration_seconds"] < 300:
        tips.append("学习时间较短，建议每次至少练习 5 分钟以上效果更好。")
    #如果错误词不为空
    errs = cur.get("error_words", [])
    if errs:
        #获取前3个错误词
        words = [w for w, _ in errs[:3]]
        tips.append(f"高频错误词：{', '.join(words)}，建议多跟读包含这些词的句子。")
    #获取发音分数趋势
    trend = progress.get("score_trend")
    #根据发音分数趋势，添加不同的建议
    if trend == "declining":
        tips.append("发音分数有下降趋势，不要着急，回顾之前做得好的内容巩固一下。")
    elif trend == "improving":
        tips.append("发音持续进步，继续保持！")
    #返回建议列表
    return tips

#解析周期范围
def _resolve_period_range(period: str) -> tuple[date, date, date, date, str]:
    #获取今天日期
    today = date.today()
    #按天统计
    if period == "day":
        yesterday = today - timedelta(days=1)
        return today, today, yesterday, yesterday, today.isoformat()
    #按月统计
    if period == "month":
        start = today.replace(day=1)
        prev_month = start - timedelta(days=1)
        return start, today, prev_month.replace(day=1), prev_month, today.strftime("%Y-%m")
    #按周统计
    #today - weekday天数 = 本周一
    start = today - timedelta(days=today.weekday()) 
    #上周最后一天（周日）= 本周一 - 1天
    prev_end = start - timedelta(days=1)
    #上周第一天（周一）= 上周日 - 6天
    prev_start = prev_end - timedelta(days=6)
    return start, today, prev_start, prev_end, f"{start.isoformat()} ~ {today.isoformat()}"

#生成报告
def generate_report(child_id: int, period: str = "week", child_name: str = "") -> dict:
    #解析周期范围
    start, end, prev_start, prev_end, label = _resolve_period_range(period)
    #汇总当前周期学习日志
    cur = _aggregate(_collect_logs(child_id, start, end))
    #汇总上一期学习日志
    prev = _aggregate(_collect_logs(child_id, prev_start, prev_end))
    #计算发音分数变化
    prog = _progress(cur, prev)
    #生成建议
    tips = _suggestions(cur, prog)
    #返回报告
    return {
        "period": period,
        "label": label,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "child_name": child_name,
        "summary": {
            "total_duration_display": _fmt_dur(cur["total_duration_seconds"]),
            "total_duration_seconds": cur["total_duration_seconds"],
            "total_sessions": cur["total_sessions"],
            "completed_sessions": cur["completed_sessions"],
            "total_dialogue_turns": cur["total_dialogue_turns"],
            "avg_pronunciation_score": cur["avg_pronunciation_score"],
            "total_pronunciation_attempts": cur["total_pronunciation_attempts"],
        },
        "progress": prog,
        "weaknesses": [w for w, _ in cur["error_words"]],
        "suggestions": tips,
    }
