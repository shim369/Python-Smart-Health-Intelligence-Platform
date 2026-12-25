"""ダッシュボードと「今日」ページの要約(見出しの文章・睡眠の集計・健康スコア)のテスト。"""

from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))

from components.day_band import BandRow  # noqa: E402
from components.day_summary import (  # noqa: E402
    build_headline,
    build_score_html,
    format_day_heading,
    has_no_data,
    missing_note,
    overall_text,
    summarize_sleep,
)

from health_intelligence.analysis import (  # noqa: E402
    HealthScore,
    NutritionAnalyzer,
    SleepAnalyzer,
    WeightAnalyzer,
    WorkoutAnalyzer,
    compute_health_score,
)
from health_intelligence.analysis.types import AnalysisResult  # noqa: E402
from health_intelligence.domain.enums import MealType  # noqa: E402
from health_intelligence.domain.models import MealLog, SleepLog  # noqa: E402
from health_intelligence.features import (  # noqa: E402
    compute_nutrition_features,
    compute_sleep_features,
    compute_weight_features,
    compute_workout_features,
)
from health_intelligence.local_time import APP_TIMEZONE  # noqa: E402

DAY = date(2026, 12, 25)


def _jst(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=APP_TIMEZONE)


def _sleep(bedtime: datetime, wake_time: datetime) -> SleepLog:
    return SleepLog(sleep_log_id=uuid4(), user_id=uuid4(), bedtime=bedtime, wake_time=wake_time)


def _meal(at: datetime, meal_type: MealType) -> MealLog:
    return MealLog(
        meal_log_id=uuid4(),
        user_id=uuid4(),
        consumed_at=at,
        meal_type=meal_type,
        calories=500,
        protein_g=20,
        fat_g=10,
        carbohydrate_g=60,
    )


NIGHT = _sleep(_jst(25, 0, 55), _jst(25, 6, 40))
DINNER = _meal(_jst(24, 22, 10), MealType.DINNER)


@pytest.mark.parametrize(
    ("sleeps", "meals", "expected"),
    [
        (
            [NIGHT],
            [DINNER, _meal(_jst(25, 7), MealType.BREAKFAST)],
            "昨夜の睡眠は5時間45分。 夕食から寝るまでが、2時間45分でした。",
        ),
        (
            [NIGHT],
            [DINNER, _meal(_jst(25, 0, 25), MealType.SNACK)],
            "昨夜の睡眠は5時間45分。 最後の食事から寝るまでが、30分でした。",
        ),
        # おとといの食事は使わない。
        ([NIGHT], [_meal(_jst(23, 23), MealType.DINNER)], "昨夜の睡眠は5時間45分。"),
        # 仮眠は昨夜の睡眠ではない。
        ([NIGHT, _sleep(_jst(25, 13), _jst(25, 20))], [], "昨夜の睡眠は5時間45分。"),
        ([_sleep(_jst(25, 13), _jst(25, 14))], [DINNER], None),
        ([_sleep(_jst(23, 23), _jst(24, 6))], [DINNER], None),
        ([], [], None),
    ],
)
def test_headline(sleeps: list[SleepLog], meals: list[MealLog], expected: str | None) -> None:
    assert build_headline(DAY, sleep_logs=sleeps, meal_logs=meals) == expected


def test_day_heading_shows_the_year_only_for_other_years() -> None:
    assert format_day_heading(DAY, DAY) == "12月25日 金曜日"
    assert format_day_heading(date(2025, 1, 1), DAY) == "2025年1月1日 水曜日"


def test_sleep_summary_ignores_days_without_records() -> None:
    rows = [BandRow(day=DAY, sleep_minutes=m) for m in (420, None, 300, 360)]
    summary = summarize_sleep(rows)
    assert summary is not None
    assert (summary.recorded_days, summary.average_minutes, summary.short_days) == (3, 360, 1)
    assert summarize_sleep([BandRow(day=DAY)]) is None


def _score_without_records() -> HealthScore:
    return compute_health_score(
        nutrition=NutritionAnalyzer().analyze(compute_nutrition_features([])),
        weight=WeightAnalyzer().analyze(compute_weight_features([])),
        sleep=SleepAnalyzer().analyze(compute_sleep_features([])),
        workout=WorkoutAnalyzer().analyze(compute_workout_features([])),
    )


def test_score_of_domains_without_records_is_not_shown_as_a_measurement() -> None:
    empty = _score_without_records()
    # 実際のAnalyzerの所見で判定できることを確かめる(文言が変わったら気づけるように)。
    assert all(has_no_data(r) for r in (empty.nutrition, empty.weight, empty.sleep, empty.workout))
    assert overall_text(empty) is None and missing_note(empty) is None

    good = AnalysisResult(score=90, findings=["睡眠不足の日が1日あります"])
    partial = compute_health_score(
        nutrition=good, weight=empty.weight, sleep=good, workout=empty.workout
    )
    assert overall_text(partial) == "70"
    assert (missing_note(partial) or "").startswith("体重、運動は記録が足りない")
    html = build_score_html(partial)
    assert html.count("記録なし") == 2 and ">50<" not in html and html.count(">90<") == 2
