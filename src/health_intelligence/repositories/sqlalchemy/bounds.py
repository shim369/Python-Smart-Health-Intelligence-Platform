"""件数と最小・最大の日時を求める、Repository共通のクエリ。"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import InstrumentedAttribute, Session


def select_bounds(
    session: Session,
    user_id: UUID,
    user_column: InstrumentedAttribute[UUID],
    time_column: InstrumentedAttribute[Any],
) -> tuple[int, Any, Any]:
    """`user_id`で絞った(件数, 最小, 最大)。記録が無ければ(0, None, None)。"""
    row = session.execute(
        select(func.count(), func.min(time_column), func.max(time_column)).where(
            user_column == user_id
        )
    ).one()
    return int(row[0]), row[1], row[2]
