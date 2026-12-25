"""TaskService.delete_taskのテスト。"""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from health_intelligence.domain.enums import GoalCategory, TaskLogType
from health_intelligence.domain.models import DailyTaskLog, Task
from health_intelligence.services.task_service import TaskService

DAY = date(2026, 12, 25)


def _task(user_id: UUID) -> Task:
    return Task(
        task_id=uuid4(),
        user_id=user_id,
        category=GoalCategory.STUDY,
        title="問題集",
        log_type=TaskLogType.COUNT_AND_DURATION,
        created_at=datetime.now(UTC),
    )


def _log(task: Task) -> DailyTaskLog:
    return DailyTaskLog(
        daily_task_log_id=uuid4(),
        user_id=task.user_id,
        journal_date=DAY,
        task_id=task.task_id,
        quantity=1,
    )


def test_delete_task_removes_its_plans_and_records_only(
    make_fake_uow_factory, fake_task_repo, fake_daily_plan_item_repo, fake_daily_task_log_repo
) -> None:
    user_id = uuid4()
    target, other = _task(user_id), _task(user_id)
    for task in (target, other):
        fake_task_repo.add(task)
        fake_daily_task_log_repo.add(_log(task))
    fake_daily_plan_item_repo.replace_for_date(user_id, DAY, [target.task_id, other.task_id])
    service = TaskService(
        make_fake_uow_factory(
            tasks=fake_task_repo,
            daily_plan_items=fake_daily_plan_item_repo,
            daily_task_logs=fake_daily_task_log_repo,
        )
    )
    assert service.get_record_days(user_id, target.task_id) == 1

    service.delete_task(uuid4(), target.task_id)  # 他人のタスクは消せない
    assert len(service.list_tasks(user_id)) == 2

    service.delete_task(user_id, target.task_id)
    assert service.list_tasks(user_id) == [other]
    plans = fake_daily_plan_item_repo.list_by_date(user_id, DAY)
    logs = fake_daily_task_log_repo.list_by_date(user_id, DAY)
    assert [p.task_id for p in plans] == [log.task_id for log in logs] == [other.task_id]
