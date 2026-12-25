"""Fake LLM + Fake Repositoryで、質問→ツール→回答を通しで確認する。"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID, uuid4

import pytest

from health_intelligence.domain.enums import Locale, MealType
from health_intelligence.domain.models import MealLog, SleepLog
from health_intelligence.insight_agent.factory import build_insight_agent
from health_intelligence.insight_agent.llm.rule_based_fake import RuleBasedFakeLLM
from health_intelligence.insight_agent.services.insight_data_service import InsightDataService
from health_intelligence.insight_agent.tools.builtin import build_default_registry
from health_intelligence.local_time import local_date_of, local_datetime, local_today

USER, OTHER = uuid4(), uuid4()
QUESTIONS = [
    "この3か月で、睡眠が短かった日の共通点は?",
    "夕食が遅い日は、睡眠が短くなっている?",
    "運動した日としなかった日で、睡眠時間に違いはある?",
    "今の健康スコアと、優先して直すべき点は?",
]


def _sleep(bed: datetime, wake: datetime, user_id: UUID = USER) -> SleepLog:
    return SleepLog(sleep_log_id=uuid4(), user_id=user_id, bedtime=bed, wake_time=wake)


def _meal(at: datetime, user_id: UUID = USER) -> MealLog:
    return MealLog(
        meal_log_id=uuid4(),
        user_id=user_id,
        consumed_at=at,
        meal_type=MealType.DINNER,
        calories=600,
        protein_g=20,
        fat_g=20,
        carbohydrate_g=80,
    )


def _late_dinner_data() -> tuple[list[MealLog], list[SleepLog]]:
    """3日に1日は夕食が遅く、その夜は睡眠が約1時間短い30日分。"""
    meals, sleeps = [], []
    for i in range(1, 31):
        day = local_today() - timedelta(days=i)
        late = i % 3 == 0
        meals.append(_meal(local_datetime(day, time(22 if late else 18, 0))))
        bed = local_datetime(day, time(23, 30))
        sleeps.append(_sleep(bed, bed + timedelta(minutes=(360 if late else 420) + i % 5)))
    return meals, sleeps


def test_late_dinner_question_finds_the_difference(make_insight_uow_factory) -> None:
    meals, sleeps = _late_dinner_data()
    agent = build_insight_agent(
        llm=RuleBasedFakeLLM(), uow_factory=make_insight_uow_factory(meals=meals, sleeps=sleeps)
    )
    answer = agent.ask(USER, QUESTIONS[1])
    result = answer.tool_trace[0].content["data"]
    assert answer.status == "ok"
    assert (result["n_group_a"], result["n_group_b"]) == (10, 20)
    assert result["metrics"]["sleep_duration_min"]["interpretation"] == "a_lower"
    # 他ユーザーとして聞くと、同じデータは一切使われない
    other = agent.ask(OTHER, QUESTIONS[1]).tool_trace[0].content["data"]
    assert other["n_group_a"] == other["n_group_b"] == 0


@pytest.mark.parametrize("question", QUESTIONS)
def test_no_data_is_reported_as_insufficient_not_an_error(
    make_insight_uow_factory, question: str
) -> None:
    agent = build_insight_agent(llm=RuleBasedFakeLLM(), uow_factory=make_insight_uow_factory())
    answer = agent.ask(USER, question)
    assert answer.status == "ok" and all(e.ok for e in answer.tool_trace)
    assert "件数不足" in answer.text or "記録が不足" in answer.text
    assert "None" not in answer.text


def test_every_tool_accepts_an_empty_account(make_insight_uow_factory) -> None:
    factory = make_insight_uow_factory()
    from health_intelligence.services import RecommendationService

    registry = build_default_registry(InsightDataService(factory), RecommendationService(factory))
    period = {"start_date": "2026-11-01", "end_date": "2026-11-30"}
    arguments = {
        "get_sleep_logs": period,
        "get_meal_logs": period,
        "get_workout_logs": period,
        "correlate": {
            **period,
            "x_metric": "prev_day_late_meal",
            "y_metric": "sleep_duration_min",
        },
        "compare_days": {
            **period,
            "condition": {"metric": "prev_day_late_meal", "op": "==", "value": 1},
            "compare_metrics": ["sleep_duration_min"],
        },
    }
    for name in registry.names:
        execution = registry.execute(USER, name, arguments.get(name, {}))
        assert execution.ok, (name, execution.content)
        if name in ("correlate", "compare_days"):
            assert "insufficient_data" in str(execution.content)


def test_health_score_does_not_accept_an_ignored_date(make_insight_uow_factory) -> None:
    """本体のServiceは基準日を指定できないため、受け取って無視する引数を残さない。"""
    agent_tools = build_default_registry(None, None)  # type: ignore[arg-type]
    for name in ("get_health_score", "get_recommendations"):
        assert not agent_tools.execute(USER, name, {"as_of_date": "2026-11-01"}).ok


@pytest.mark.parametrize("hour", [0, 8])
def test_early_morning_jst_records_belong_to_that_day(make_insight_uow_factory, hour: int) -> None:
    """JST 0:00〜8:59はUTCでは前日だが、当日の記録として扱う。"""
    day = date(2026, 11, 2)
    at = local_datetime(day, time(hour, 59 if hour else 0)).astimezone(UTC)
    assert at.date() < day and local_date_of(at) == day
    data = InsightDataService(
        make_insight_uow_factory(meals=[_meal(at)], sleeps=[_sleep(at - timedelta(hours=7), at)])
    )
    assert len(data.meal_logs(USER, day, day)) == len(data.sleep_logs(USER, day, day)) == 1
    previous = day - timedelta(days=1)
    assert data.meal_logs(USER, previous, previous) == []
    [row] = data.day_rows(USER, day, day)
    assert row.sleep_duration_min == 420


def test_answer_follows_the_requested_language(make_insight_uow_factory) -> None:
    meals, sleeps = _late_dinner_data()
    agent = build_insight_agent(
        llm=RuleBasedFakeLLM(), uow_factory=make_insight_uow_factory(meals=meals, sleeps=sleeps)
    )
    answer = agent.ask(USER, "Do I sleep less on days with a late dinner?", locale=Locale.EN)
    assert "Group A is shorter" in answer.text and "medical" in answer.text
    assert not any("ぁ" <= ch <= "龠" for ch in answer.text)
