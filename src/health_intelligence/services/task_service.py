"""TaskService。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from uuid import UUID

from health_intelligence.domain.models import Task
from health_intelligence.repositories.unit_of_work import UnitOfWork


class TaskService:
    """Taskに関するユースケースを担当するService。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def create_task(self, task: Task) -> None:
        with self._uow_factory() as uow:
            uow.tasks.add(task)
            uow.commit()

    def list_tasks(
        self, user_id: UUID, *, goal_id: UUID | None = None, include_archived: bool = True
    ) -> list[Task]:
        with self._uow_factory() as uow:
            return uow.tasks.list_by_user(
                user_id, goal_id=goal_id, include_archived=include_archived
            )

    def get_task(self, user_id: UUID, task_id: UUID) -> Task | None:
        with self._uow_factory() as uow:
            return uow.tasks.get_by_id(user_id, task_id)

    def update_task(self, task: Task) -> None:
        with self._uow_factory() as uow:
            uow.tasks.update(task)
            uow.commit()

    def archive_task(self, user_id: UUID, task_id: UUID) -> None:
        self._set_archived(user_id, task_id, is_archived=True)

    def unarchive_task(self, user_id: UUID, task_id: UUID) -> None:
        self._set_archived(user_id, task_id, is_archived=False)

    def get_record_days(self, user_id: UUID, task_id: UUID) -> int:
        """そのTaskに実績が記録されている日数(削除前の確認に使う)。"""
        with self._uow_factory() as uow:
            return len(uow.daily_task_logs.list_by_task(user_id, task_id))

    def delete_task(self, user_id: UUID, task_id: UUID) -> None:
        """Taskを、過去の計画での選択と実績ごと削除する(元に戻せない)。

        計画と実績はTaskを外部キーで参照しているため、先に消す。3つの削除は
        1つのトランザクションで行い、途中で失敗したら何も消さない。
        """
        with self._uow_factory() as uow:
            if uow.tasks.get_by_id(user_id, task_id) is None:
                return
            uow.daily_plan_items.delete_by_task(user_id, task_id)
            uow.daily_task_logs.delete_by_task(user_id, task_id)
            uow.tasks.delete(user_id, task_id)
            uow.commit()

    def _set_archived(self, user_id: UUID, task_id: UUID, *, is_archived: bool) -> None:
        with self._uow_factory() as uow:
            task = uow.tasks.get_by_id(user_id, task_id)
            if task is None:
                return
            uow.tasks.update(replace(task, is_archived=is_archived))
            uow.commit()
