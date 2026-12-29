"""HealthService。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from health_intelligence.domain.models import HealthLog
from health_intelligence.repositories.unit_of_work import UnitOfWork
from health_intelligence.services.note_index_service import (
    NoteIndexService,
    changed_notes,
    health_note,
)


class HealthService:
    """HealthLogに関するユースケースを担当するService。"""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        note_index: NoteIndexService | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._note_index = note_index

    def _sync_notes(self, before: list[HealthLog], after: list[HealthLog]) -> None:
        if self._note_index is not None:
            self._note_index.sync(
                changed_notes([health_note(x) for x in before], [health_note(x) for x in after])
            )

    def record_health_log(self, health_log: HealthLog) -> None:
        with self._uow_factory() as uow:
            uow.health_logs.add(health_log)
            uow.commit()
        self._sync_notes([], [health_log])

    def record_health_logs(self, health_logs: list[HealthLog]) -> None:
        """複数件を1トランザクションでまとめて記録する(CSV一括インポート用)。

        1件ずつ`record_health_log`を呼ぶと件数分のDB往復・commitが発生し、
        リモートDBでは件数に比例して著しく遅くなるため。
        """
        with self._uow_factory() as uow:
            for health_log in health_logs:
                uow.health_logs.add(health_log)
            uow.commit()
        self._sync_notes([], health_logs)

    def list_health_logs(self, user_id: UUID) -> list[HealthLog]:
        with self._uow_factory() as uow:
            return uow.health_logs.list_by_user(user_id)

    def get_health_log(self, user_id: UUID, health_log_id: UUID) -> HealthLog | None:
        with self._uow_factory() as uow:
            return uow.health_logs.get_by_id(user_id, health_log_id)

    def update_health_log(self, health_log: HealthLog) -> None:
        with self._uow_factory() as uow:
            existing = uow.health_logs.get_by_id(health_log.user_id, health_log.health_log_id)
            uow.health_logs.update(health_log)
            uow.commit()
        self._sync_notes([existing] if existing is not None else [], [health_log])

    def delete_health_log(self, user_id: UUID, health_log_id: UUID) -> None:
        with self._uow_factory() as uow:
            # 検索用データは、外部キーのON DELETE CASCADEで一緒に消える。
            uow.health_logs.delete(user_id, health_log_id)
            uow.commit()
