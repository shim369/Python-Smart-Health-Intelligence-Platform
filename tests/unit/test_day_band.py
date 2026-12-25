"""24時間の帯の、位置の計算とHTML生成のテスト。"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))

from components.day_band import (  # noqa: E402
    BandRow,
    MealMark,
    SleepMark,
    WorkoutMark,
    build_band_html,
    build_band_rows,
    build_day_rows,
    place_label,
)

from health_intelligence.domain.enums import ExerciseCategory, MealType  # noqa: E402
from health_intelligence.domain.models import (  # noqa: E402
    MealLog,
    SleepLog,
    WorkoutExercise,
    WorkoutLog,
    WorkoutSet,
)
from health_intelligence.local_time import APP_TIMEZONE  # noqa: E402

DAY = date(2026, 12, 25)
NEXT = DAY + timedelta(days=1)


def _jst(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=APP_TIMEZONE)


def _meal(at: datetime, meal_type: MealType = MealType.DINNER) -> MealLog:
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


def _sleep(bedtime: datetime, wake_time: datetime) -> SleepLog:
    return SleepLog(sleep_log_id=uuid4(), user_id=uuid4(), bedtime=bedtime, wake_time=wake_time)


def _workout(at: datetime, *cardio_minutes: int) -> WorkoutLog:
    exercises = [
        WorkoutExercise(
            exercise_name="ランニング", category=ExerciseCategory.CARDIO, duration_minutes=m
        )
        for m in cardio_minutes
    ]
    exercises.append(
        WorkoutExercise(
            exercise_name="レッグプレス",
            category=ExerciseCategory.STRENGTH,
            sets=[WorkoutSet(reps=10, weight_kg=75)],
        )
    )
    return WorkoutLog(workout_log_id=uuid4(), user_id=uuid4(), performed_at=at, exercises=exercises)


def _rows(
    *,
    sleeps: list[SleepLog] | None = None,
    meals: list[MealLog] | None = None,
    workouts: list[WorkoutLog] | None = None,
) -> list[BandRow]:
    return build_band_rows(
        [DAY, NEXT], sleep_logs=sleeps or [], meal_logs=meals or [], workout_logs=workouts or []
    )


def test_row_includes_previous_18_and_excludes_own_18() -> None:
    today, tomorrow = _rows(meals=[_meal(_jst(24, 18)), _meal(_jst(25, 17, 59))])
    assert [round(m.left, 1) for m in today.meals] == [0.0, 99.9]
    assert tomorrow.meals == ()

    today, tomorrow = _rows(meals=[_meal(_jst(25, 18))], workouts=[_workout(_jst(25, 18), 30)])
    assert (today.meals, today.workouts) == ((), ())
    assert tomorrow.meals[0].left == 0
    assert tomorrow.workouts[0].left == 0


def test_sleep_across_midnight_goes_to_wake_day() -> None:
    today, tomorrow = _rows(sleeps=[_sleep(_jst(24, 23), _jst(25, 6, 30))])
    (mark,) = today.sleeps
    assert mark.left == pytest.approx(5 / 24 * 100)
    assert mark.width == pytest.approx(7.5 / 24 * 100)
    assert today.sleep_minutes == 450
    assert tomorrow.sleeps == ()


@pytest.mark.parametrize(
    ("bedtime", "wake_time", "left", "right"),
    [
        (_jst(24, 16), _jst(25, 2), 0, 8 / 24 * 100),
        (_jst(25, 15), _jst(25, 20), 21 / 24 * 100, 100),
    ],
)
def test_sleep_is_clipped_to_the_band(
    bedtime: datetime, wake_time: datetime, left: float, right: float
) -> None:
    row = _rows(sleeps=[_sleep(bedtime, wake_time)])[0]
    (mark,) = row.sleeps
    assert mark.left == pytest.approx(left)
    assert mark.left + mark.width == pytest.approx(right)
    # 棒は切れても、時間は記録どおり。
    assert mark.minutes == row.sleep_minutes


def test_nap_entirely_after_18_draws_nothing_but_counts() -> None:
    row = _rows(sleeps=[_sleep(_jst(25, 19), _jst(25, 20))])[0]
    assert row.sleeps == ()
    assert row.sleep_minutes == 60


def test_short_sleep_uses_the_daily_total() -> None:
    night = _sleep(_jst(25, 1), _jst(25, 6, 30))
    nap = _sleep(_jst(25, 13), _jst(25, 13, 30))
    assert _rows(sleeps=[night])[0].is_short_sleep
    both = _rows(sleeps=[night, nap])[0]
    assert len(both.sleeps) == 2
    assert not both.is_short_sleep


def test_days_without_records_remain_as_rows() -> None:
    rows = _rows()
    assert [r.day for r in rows] == [DAY, NEXT]
    assert not rows[0].is_short_sleep
    html = build_band_html(rows)
    assert html.count('<div class="db-row">') == 2
    assert html.count("記録なし") == 2


def test_utc_times_are_placed_in_jst() -> None:
    row = _rows(meals=[_meal(datetime(2026, 12, 24, 10, 30, tzinfo=UTC))])[0]
    assert row.meals[0].at == "19:30"
    assert row.meals[0].left == pytest.approx(1.5 / 24 * 100)


def test_strength_only_workout_has_no_minutes() -> None:
    row = _rows(workouts=[_workout(_jst(25, 10))])[0]
    assert row.workouts == (
        WorkoutMark(left=pytest.approx(16 / 24 * 100), width=None, minutes=None),
    )
    html = build_band_html([row])
    assert ">運動</span>" in html
    assert "分</span>" not in html


def test_cardio_minutes_are_summed_and_clipped() -> None:
    row = _rows(workouts=[_workout(_jst(25, 10), 25, 20), _workout(_jst(25, 17, 30), 60)])[0]
    first, last = row.workouts
    assert (first.minutes, first.width) == (45, pytest.approx(45 / 1440 * 100))
    assert last.minutes == 60
    assert last.width is not None
    assert last.left + last.width == pytest.approx(100)
    assert ">運動 45分</span>" in build_band_html([row])


def test_text_is_escaped() -> None:
    html = build_band_html([BandRow(day=DAY, label='<b>"x"</b>')])
    assert "<b>" not in html
    assert "&lt;b&gt;&quot;x&quot;" in html


def test_label_moves_to_the_free_side_or_is_dropped() -> None:
    mark = (40.0, 42.0)
    assert place_label(mark, 10, []) == "right"
    assert place_label(mark, 10, [(45, 60)]) == "left"
    assert place_label(mark, 10, [(45, 60), (30, 35)]) is None
    assert place_label((98.0, 100.0), 20, []) == "left"


def test_rows_get_denser_and_drop_text_for_long_periods() -> None:
    def band(n: int) -> str:
        return build_band_html(
            [
                BandRow(
                    day=DAY - timedelta(days=n - 1 - i),
                    sleeps=(SleepMark(left=20, width=30, minutes=430),),
                    meals=(MealMark(left=5, meal_type=MealType.DINNER, at="19:12"),),
                    sleep_minutes=430,
                )
                for i in range(n)
            ]
        )

    assert ">夕食 19:12</span>" in band(7)
    assert band(7).count("db-date") == 7
    for n, size, mondays in ((30, "db-month-view", 4), (90, "db-quarter", 13)):
        html = band(n)
        assert size in html
        assert "19:12" not in html
        assert "<span>7時間10分" not in html
        assert html.count("db-date") == mondays
        assert html.count("7時間10分") == n  # 読み上げ用の文には毎日の時間が残る


def _day_rows(now: datetime, *, sleeps=(), meals=(), workouts=()) -> list[BandRow]:
    return build_day_rows(DAY, sleep_logs=sleeps, meal_logs=meals, workout_logs=workouts, now=now)


def test_now_line_is_on_today_and_moves_to_tonight_after_18() -> None:
    [today] = _day_rows(_jst(25, 17, 59))
    assert today.now is not None and today.now.at == "17:59" and today.now.left > 99
    today, tonight = _day_rows(_jst(25, 18))
    assert today.now is None and tonight.label == "今夜"
    assert tonight.now is not None and tonight.now.left == 0
    # 別の日を見ているときは線を出さない。
    [past] = _day_rows(_jst(27, 12))
    assert past.now is None
    [yesterday_of_now] = _day_rows(_jst(26, 1))
    assert yesterday_of_now.now is None


def test_evening_records_add_a_night_row_without_the_next_morning() -> None:
    [_, night] = _day_rows(
        _jst(27, 12),
        sleeps=[_sleep(_jst(25, 23), _jst(26, 6)), _sleep(_jst(26, 13), _jst(26, 14))],
        meals=[_meal(_jst(25, 19)), _meal(_jst(26, 7), MealType.BREAKFAST)],
    )
    assert night.label == "この日の夜"
    assert [m.at for m in night.meals] == ["19:00"]
    assert night.sleep_minutes == 420


def test_large_band_names_every_mark_and_avoids_overlap() -> None:
    rows = _day_rows(
        _jst(25, 17, 14),
        sleeps=[_sleep(_jst(25, 0), _jst(25, 7))],
        meals=[
            _meal(_jst(25, 12), MealType.LUNCH),
            _meal(_jst(25, 12, 30), MealType.SNACK),
            _meal(_jst(25, 13), MealType.SNACK),
        ],
        workouts=[_workout(_jst(25, 16), 30)],
    )
    html = build_band_html(rows, large=True)
    assert '<span class="db-wide">睡眠 </span>7時間</span>' in html
    for text in ("昼食 12:00", "間食 12:30", "運動 30分", "いま 17:14"):
        assert f">{text}</span>" in html
    assert "間食 13:00" not in html  # 2段とも埋まっているので省く(印は残る)
    assert html.count('class="db-meal"') == 3
