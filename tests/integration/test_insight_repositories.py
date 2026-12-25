"""分析エージェントが使う`list_between`/`bounds`と、読み取り専用UnitOfWorkのIntegration Test。

test_user_isolation.pyと同じく、テスト用のPostgreSQLに対してのみ実行する。
"""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import DBAPIError

from health_intelligence.domain.enums import ExerciseCategory, MealType
from health_intelligence.domain.models import (
    DailyJournal,
    HealthLog,
    MealLog,
    SleepLog,
    User,
    WeightLog,
    WorkoutExercise,
    WorkoutLog,
    WorkoutSet,
)
from health_intelligence.local_time import local_datetime, local_day_range

pytestmark = pytest.mark.skipif(
    os.environ.get("DATABASE_URL") is None,
    reason="DATABASE_URL が未設定のためIntegration Testをスキップ",
)

DAY = date(2026, 11, 2)
START, END = local_day_range(DAY, DAY)
LOG_REPOSITORIES = ["meal_logs", "workout_logs", "sleep_logs", "health_logs", "weight_logs"]


def _factory(*, read_only: bool = False):
    from health_intelligence.repositories.sqlalchemy import build_uow_factory

    return build_uow_factory(read_only=read_only)


def _add_logs(uow, user_id: UUID, at: datetime) -> None:
    uow.meal_logs.add(
        MealLog(
            meal_log_id=uuid4(),
            user_id=user_id,
            consumed_at=at,
            meal_type=MealType.LUNCH,
            calories=500,
            protein_g=20,
            fat_g=10,
            carbohydrate_g=60,
        )
    )
    uow.workout_logs.add(
        WorkoutLog(
            workout_log_id=uuid4(),
            user_id=user_id,
            performed_at=at,
            exercises=[
                WorkoutExercise(
                    exercise_name="press",
                    category=ExerciseCategory.STRENGTH,
                    sets=[WorkoutSet(reps=10, weight_kg=30), WorkoutSet(reps=8, weight_kg=20)],
                )
            ],
        )
    )
    # 就寝は常に前日。起床時刻(wake_time)だけで期間に入るかどうかが決まる。
    uow.sleep_logs.add(
        SleepLog(
            sleep_log_id=uuid4(), user_id=user_id, bedtime=at - timedelta(hours=30), wake_time=at
        )
    )
    uow.health_logs.add(HealthLog(health_log_id=uuid4(), user_id=user_id, recorded_at=at))
    uow.weight_logs.add(
        WeightLog(weight_log_id=uuid4(), user_id=user_id, recorded_at=at, weight_kg=60)
    )


@pytest.fixture
def two_users() -> tuple[UUID, UUID]:
    """利用者Aは境界の前後に4件ずつ、利用者Bは期間の中央に1件ずつ記録を持つ。"""
    user_a, user_b = uuid4(), uuid4()
    with _factory()() as uow:
        for user_id in (user_a, user_b):
            uow.users.add(
                User(
                    user_id=user_id,
                    email=f"{user_id}@example.com",
                    display_name="test",
                    created_at=datetime.now(UTC),
                )
            )
        uow.commit()
    second = timedelta(seconds=1)
    with _factory()() as uow:
        for at in (END, END - second, START, START - second):  # 昇順でない順に登録する
            _add_logs(uow, user_a, at)
        _add_logs(uow, user_b, START + timedelta(hours=12))
        uow.daily_journals.add(
            DailyJournal(daily_journal_id=uuid4(), user_id=user_a, journal_date=DAY)
        )
        uow.commit()
    return user_a, user_b


def _time_of(log: object) -> datetime:
    for name in ("consumed_at", "performed_at", "wake_time", "recorded_at"):
        if hasattr(log, name):
            return getattr(log, name)
    raise AssertionError(log)


@pytest.mark.parametrize("name", LOG_REPOSITORIES)
def test_list_between_is_half_open_sorted_and_isolated(two_users, name: str) -> None:
    user_a, user_b = two_users
    with _factory(read_only=True)() as uow:
        repository = getattr(uow, name)
        logs_a = repository.list_between(user_a, START, END)
        logs_b = repository.list_between(user_b, START, END)
        assert repository.list_between(uuid4(), START, END) == []
    assert [_time_of(x) for x in logs_a] == [START, END - timedelta(seconds=1)]
    assert {x.user_id for x in logs_a} == {user_a}
    assert [x.user_id for x in logs_b] == [user_b]


@pytest.mark.parametrize("name", LOG_REPOSITORIES)
def test_bounds_are_isolated_by_user(two_users, name: str) -> None:
    user_a, user_b = two_users
    with _factory(read_only=True)() as uow:
        a = getattr(uow, name).bounds(user_a)
        b = getattr(uow, name).bounds(user_b)
        nobody = getattr(uow, name).bounds(uuid4())
    assert (a.count, a.first, a.last) == (4, START - timedelta(seconds=1), END)
    assert b.count == 1 and b.first == b.last == START + timedelta(hours=12)
    assert (nobody.count, nobody.first, nobody.last) == (0, None, None)


def test_daily_journal_bounds_are_jst_midnight_and_isolated(two_users) -> None:
    user_a, user_b = two_users
    with _factory(read_only=True)() as uow:
        a, b = uow.daily_journals.bounds(user_a), uow.daily_journals.bounds(user_b)
    assert a.count == 1 and a.first == a.last == local_datetime(DAY, time.min)
    assert (b.count, b.first) == (0, None)


def test_workouts_are_loaded_with_exercises_and_sets_without_n_plus_one(two_users) -> None:
    from sqlalchemy import event

    from health_intelligence.database.connection import get_engine

    statements: list[str] = []

    def record(conn, cursor, statement, *args) -> None:
        statements.append(statement)

    event.listen(get_engine(), "before_cursor_execute", record)
    try:
        with _factory()() as uow:
            logs = uow.workout_logs.list_between(two_users[0], START, END)
    finally:
        event.remove(get_engine(), "before_cursor_execute", record)
    assert [len(x.exercises[0].sets) for x in logs] == [2, 2]
    assert len(statements) == 3  # セッション・種目・セットを1回ずつ


def test_read_only_unit_of_work_cannot_write(two_users) -> None:
    user_a, _ = two_users
    log = WeightLog(weight_log_id=uuid4(), user_id=user_a, recorded_at=START, weight_kg=99)
    with _factory(read_only=True)() as uow:
        uow.weight_logs.add(log)
        with pytest.raises(DBAPIError, match="read-only transaction"):
            uow.weight_logs.list_by_user(user_a)  # autoflushでINSERTが送られ、DBが拒否する
        uow.rollback()
        uow.weight_logs.add(log)  # rollback後の新しいトランザクションでも拒否される
        with pytest.raises(DBAPIError, match="read-only transaction"):
            uow.weight_logs.list_by_user(user_a)
        with pytest.raises(RuntimeError):
            uow.commit()
    # 読み取り専用の指定は、プールに戻った接続を使う通常の書き込みに影響しない
    with _factory()() as uow:
        assert uow.weight_logs.bounds(user_a).count == 4
        uow.weight_logs.add(log)
        uow.commit()
