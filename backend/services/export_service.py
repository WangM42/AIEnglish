"""学习记录 Excel 导出（openpyxl）：单儿童明细或管理员全站明细。"""
import io
import json
from datetime import date, timedelta
from typing import Callable, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from models import LearningLog, User

#excel表头样式
_HEADER_FONT = Font(bold=True, size=11)
_HEADER_FILL = PatternFill("solid", fgColor="FFC107")
_CENTER = Alignment(horizontal="center", vertical="center")

#自动调整列宽
def _auto_width(ws) -> None:
    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            val = str(cell.value) if cell.value is not None else ""
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = min(max_len + 4, 40)

#写入表头
def _write_header(ws, headers: Sequence[str]) -> None:
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = _CENTER

#格式化时长
def _fmt_dur(s: int) -> str:
    if s < 60:
        return f"{s}秒"
    m, sec = divmod(s, 60)
    if m < 60:
        return f"{m}分{sec}秒"
    h, m = divmod(m, 60)
    return f"{h}时{m}分"

#查询日志
def _query_logs_since(days: int, child_id: int | None = None) -> list[LearningLog]:
    since = date.today() - timedelta(days=days)
    q = LearningLog.query.filter(LearningLog.date >= since)
    if child_id is not None:
        q = q.filter(LearningLog.child_user_id == child_id)
    return q.order_by(LearningLog.date.asc()).all()

#写入工作簿
def _write_workbook(
    title: str,
    headers: Sequence[str],
    logs: Sequence[LearningLog],
    row_builder: Callable[[LearningLog], Sequence],
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = title
    _write_header(ws, headers)
    for i, lg in enumerate(logs, 2):
        for c, value in enumerate(row_builder(lg), 1):
            ws.cell(row=i, column=c, value=value)
    _auto_width(ws)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

#格式化错误单词
def _error_words_display(lg: LearningLog) -> str:
    return ", ".join(json.loads(lg.error_words_json or "[]"))

#导出儿童学习记录
def export_child_logs(child_id: int, days: int = 30) -> bytes:
    logs = _query_logs_since(days, child_id=child_id)
    headers = [
        "日期", "时长", "对话轮次", "发音得分", "发音次数",
        "场景", "情绪", "完成", "英语级别", "难度", "错误词",
    ]

    def row(lg: LearningLog) -> list:
        return [
            lg.date.isoformat(),
            _fmt_dur(lg.duration_seconds),
            lg.dialogue_turns,
            lg.pronunciation_score,
            lg.pronunciation_attempts,
            lg.scene or "",
            lg.emotion_summary or "",
            "是" if lg.task_completed else "否",
            lg.english_level or "",
            lg.difficulty_tier,
            _error_words_display(lg),
        ]

    return _write_workbook("学习记录", headers, logs, row)

#导出系统学习记录
def export_system_logs(days: int = 30) -> bytes:
    logs = _query_logs_since(days)
    child_ids = {lg.child_user_id for lg in logs}
    user_map: dict[int, str] = {}
    if child_ids:
        users = User.query.filter(User.id.in_(child_ids)).all()
        user_map = {u.id: u.full_name or u.username for u in users}

    headers = [
        "日期", "儿童", "时长", "对话轮次", "发音得分", "发音次数",
        "场景", "情绪", "完成", "英语级别", "难度", "错误词",
    ]

    def row(lg: LearningLog) -> list:
        return [
            lg.date.isoformat(),
            user_map.get(lg.child_user_id, str(lg.child_user_id)),
            _fmt_dur(lg.duration_seconds),
            lg.dialogue_turns,
            lg.pronunciation_score,
            lg.pronunciation_attempts,
            lg.scene or "",
            lg.emotion_summary or "",
            "是" if lg.task_completed else "否",
            lg.english_level or "",
            lg.difficulty_tier,
            _error_words_display(lg),
        ]

    return _write_workbook("系统学习记录", headers, logs, row)
