"""积分业务逻辑：计算余额、发放/扣减、查询流水。

设计上不为账户单独建表，余额 = 该儿童所有 PointsTransaction.delta 之和。
这样做可以避免「余额表与流水表不一致」问题；并发写入时依赖数据库事务保证原子性。
"""
from __future__ import annotations

from typing import Iterable, Optional

from sqlalchemy import func

from extensions import db
from models import PointsTransaction

# 不同难度任务奖励的积分
TASK_POINTS_BY_DIFFICULTY = {1: 10, 2: 20, 3: 30}
DEFAULT_TASK_POINTS = 10

#获取积分余额
def get_balance(child_user_id: int) -> int:
    #获取积分余额
    total = db.session.query(func.coalesce(func.sum(PointsTransaction.delta), 0)).filter(PointsTransaction.child_user_id == child_user_id).scalar()
    #返回积分余额
    return int(total or 0)

#追加一条积分流水
def _add_transaction(
    child_user_id: int,
    delta: int,
    reason: str,
    *,
    source_type: Optional[str] = None,
    source_id: Optional[int] = None,
    note: str = "",
) -> PointsTransaction:
    #计算新余额
    new_balance = get_balance(child_user_id) + delta
    #创建积分流水
    tx = PointsTransaction(
        child_user_id=child_user_id,
        delta=delta,
        balance_after=new_balance,
        reason=reason,
        source_type=source_type,
        source_id=source_id,
        note=note or "",
    )
    db.session.add(tx)
    return tx

#任务完成奖励积分
def award_task_points(child_user_id: int, task_id: int, difficulty: int, title: str) -> PointsTransaction:
    #获取任务难度积分
    amount = TASK_POINTS_BY_DIFFICULTY.get(int(difficulty or 1), DEFAULT_TASK_POINTS)
    #追加积分流水
    return _add_transaction(
        child_user_id,
        amount,
        reason="earn_task",
        source_type="task",
        source_id=task_id,
        note=f"完成任务：{title}"[:255],
    )

#兑换扣减积分
def deduct_for_redemption(
    child_user_id: int, redemption_id: int, cost: int, title: str
) -> PointsTransaction:
    #追加积分流水
    return _add_transaction(
        child_user_id,
        -abs(int(cost)),
        reason="redeem",
        source_type="redemption",
        source_id=redemption_id,
        note=f"兑换：{title}"[:255],
    )

#兑换退款
def refund_for_redemption(
    child_user_id: int, redemption_id: int, cost: int, title: str
) -> PointsTransaction:
    #兑换被拒绝 / 撤销时退回积分
    return _add_transaction(
        child_user_id,
        abs(int(cost)),
        reason="refund",
        source_type="redemption",
        source_id=redemption_id,
        note=f"兑换退款：{title}"[:255],
    )

#查询积分流水
def list_transactions(child_user_id: int, limit: int = 50) -> Iterable[PointsTransaction]:
    #按时间倒序返回该儿童最近的积分流水
    return (
        PointsTransaction.query.filter_by(child_user_id=child_user_id)
        .order_by(PointsTransaction.created_at.desc())
        .limit(max(1, min(500, int(limit or 50))))
        .all()
    )

#将积分流水转换为字典
def transaction_to_dict(tx: PointsTransaction) -> dict:
    return {
        "id": tx.id,
        "delta": tx.delta,
        "balance_after": tx.balance_after,
        "reason": tx.reason,
        "source_type": tx.source_type,
        "source_id": tx.source_id,
        "note": tx.note,
        "created_at": tx.created_at.isoformat() if tx.created_at else None,
    }
