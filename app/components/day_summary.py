"""ダッシュボードと「今日」ページに出す要約(見出しの文章、睡眠の集計、健康スコア)。

文章と数値はすべてコードで作る(AIは使わない)。画面の状態に依存しない関数だけを置く。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, time, timedelta
from html import escape

from components.day_band import BandRow, format_duration, is_night_sleep
from i18n import t

from health_intelligence.analysis import HealthScore
from health_intelligence.analysis.types import AnalysisResult
from health_intelligence.domain.enums import MealType
from health_intelligence.domain.models import MealLog, SleepLog
from health_intelligence.local_time import local_datetime


# ============================================================
# 見出し
# ============================================================
def last_night_sleep(sleep_logs: Iterable[SleepLog], day: date) -> SleepLog | None:
    """`day`の朝に終わった睡眠。分けて記録されていれば最も長いもの
    (「AIに質問」の主睡眠と同じ選び方)。"""
    nights = [s for s in sleep_logs if is_night_sleep(s, day)]
    return max(nights, key=lambda s: s.duration_minutes, default=None)


def last_meal_before(sleep: SleepLog, meal_logs: Iterable[MealLog], day: date) -> MealLog | None:
    """寝る前の最後の食事。前日の0時より前の食事は、別の日のものとして使わない。"""
    since = local_datetime(day - timedelta(days=1), time.min)
    meals = [m for m in meal_logs if since <= m.consumed_at <= sleep.bedtime]
    return max(meals, key=lambda m: m.consumed_at, default=None)


def build_headline(
    day: date, *, sleep_logs: Iterable[SleepLog], meal_logs: Iterable[MealLog]
) -> str | None:
    """昨夜の睡眠についての文章。`day`の睡眠が未記録ならNone。"""
    sleep = last_night_sleep(sleep_logs, day)
    if sleep is None:
        return None
    first = t("昨夜の睡眠は{duration}。", duration=format_duration(sleep.duration_minutes))
    meal = last_meal_before(sleep, meal_logs, day)
    if meal is None:
        return first
    gap = format_duration(int((sleep.bedtime - meal.consumed_at).total_seconds() // 60))
    if meal.meal_type == MealType.DINNER:
        second = t("夕食から寝るまでが、{duration}でした。", duration=gap)
    else:
        second = t("最後の食事から寝るまでが、{duration}でした。", duration=gap)
    return f"{first} {second}"


def format_day_heading(day: date, today: date) -> str:
    """「12月25日 金曜日」。今年でなければ年も付ける。"""
    months = t("1月,2月,3月,4月,5月,6月,7月,8月,9月,10月,11月,12月").split(",")
    weekdays = t("月曜日,火曜日,水曜日,木曜日,金曜日,土曜日,日曜日").split(",")
    text = t(
        "{month}{day}日 {weekday}",
        month=months[day.month - 1],
        day=day.day,
        weekday=weekdays[day.weekday()],
    )
    return text if day.year == today.year else t("{year}年{date}", year=day.year, date=text)


# ============================================================
# 期間内の睡眠
# ============================================================
@dataclass(frozen=True, kw_only=True, slots=True)
class PeriodSleep:
    recorded_days: int
    average_minutes: int
    short_days: int


def summarize_sleep(rows: Iterable[BandRow]) -> PeriodSleep | None:
    """帯と同じ1日ごとの合計から集計する。記録が無い日は平均に含めない。"""
    recorded = [r for r in rows if r.sleep_minutes is not None]
    if not recorded:
        return None
    total = sum(r.sleep_minutes or 0 for r in recorded)
    return PeriodSleep(
        recorded_days=len(recorded),
        average_minutes=round(total / len(recorded)),
        short_days=sum(r.is_short_sleep for r in recorded),
    )


# ============================================================
# 健康スコア
# ============================================================
_NO_DATA_SUFFIX = "記録が不足しているため評価できません"


def has_no_data(result: AnalysisResult) -> bool:
    """記録不足のとき、各Analyzerは仮の50点とこの所見だけを返す。"""
    return len(result.findings) == 1 and result.findings[0].endswith(_NO_DATA_SUFFIX)


def _domains(score: HealthScore) -> list[tuple[str, AnalysisResult]]:
    return [
        (t("睡眠"), score.sleep),
        (t("食事"), score.nutrition),
        (t("体重"), score.weight),
        (t("運動"), score.workout),
    ]


def overall_text(score: HealthScore) -> str | None:
    """総合点。どの領域にも記録が無ければ、仮の点を見せないようNone。"""
    if all(has_no_data(result) for _, result in _domains(score)):
        return None
    return f"{score.overall_score:.0f}"


def missing_note(score: HealthScore) -> str | None:
    missing = [name for name, result in _domains(score) if has_no_data(result)]
    if not missing or overall_text(score) is None:
        return None
    return t(
        "{domains}は記録が足りないため、仮に50点として総合に入れています。",
        domains=t("、").join(missing),
    )


_SCORE_CSS = """
<style>
.score-bars { color: var(--fg); display: grid; gap: 8px 16px;
              grid-template-columns: max-content 1fr max-content; }
.score-bars > div { align-items: center; display: grid; grid-column: 1 / -1;
                    grid-template-columns: subgrid; }
.score-track { background: #2b3560; border-radius: 999px; height: 6px; }
.score-track > span { background: #aab6f2; border-radius: 999px; display: block; height: 6px; }
</style>
"""


def build_score_html(score: HealthScore) -> str:
    rows = []
    for name, result in _domains(score):
        if has_no_data(result):
            width, value = 0.0, t("記録なし")
        else:
            width, value = result.score, f"{result.score:.0f}"
        rows.append(
            f"<div><span>{escape(name)}</span>"
            f'<span class="score-track"><span style="width:{width:.0f}%"></span></span>'
            f"<span>{escape(value)}</span></div>"
        )
    return f'{_SCORE_CSS}<div class="score-bars">{"".join(rows)}</div>'
