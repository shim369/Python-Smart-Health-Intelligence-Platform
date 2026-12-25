"""24時間の帯(睡眠・食事・運動を、18時から翌18時までの1本の帯に並べる)。

日付Xの行は、日本時間の「X-1日 18:00 〜 X日 18:00」(開始を含み、終了を
含まない)を表す。夜の食事と、そのあとの睡眠が同じ行に並ぶようにするため。

前半は表示位置の計算(Streamlitの画面にも表示言語にも依存しない純粋関数)、
後半はHTMLの生成と描画。CSSはこのファイル内で完結し、依存する外部のクラスは
`key`から作られる`st-key-day-band*`だけ。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from html import escape

import streamlit as st
from i18n import t

from health_intelligence.domain.enums import ExerciseCategory, MealType
from health_intelligence.domain.models import MealLog, SleepLog, WorkoutLog
from health_intelligence.local_time import APP_TIMEZONE, local_date_of, local_datetime

# ============================================================
# 位置の計算
# ============================================================
BAND_START = time(18, 0)
_DAY_MINUTES = 24 * 60
# 6時間未満を短い睡眠とする(features/sleep_features.pyの睡眠不足の判定と同じ値)。
SHORT_SLEEP_MINUTES = 360


@dataclass(frozen=True, kw_only=True, slots=True)
class SleepMark:
    """睡眠の棒。位置は帯の左端(18時)からの割合(%)。"""

    left: float
    width: float
    minutes: int
    """記録された睡眠時間。棒が帯の端で切れていても、切らずに持つ。"""


@dataclass(frozen=True, kw_only=True, slots=True)
class MealMark:
    left: float
    meal_type: MealType | None
    """Noneは区分が決まらない「最後の食事」(平均の時刻を出すとき)。"""
    at: str
    """日本時間の時刻(HH:MM)。"""

    @property
    def is_large(self) -> bool:
        return self.meal_type in (MealType.DINNER, None)


@dataclass(frozen=True, kw_only=True, slots=True)
class WorkoutMark:
    """運動。筋トレは所要時間の記録が無いため、有酸素の時間が無ければ
    `width`と`minutes`をNoneにする(推測した長さを出さない)。"""

    left: float
    width: float | None
    minutes: int | None


@dataclass(frozen=True, kw_only=True, slots=True)
class NowMark:
    left: float
    at: str


@dataclass(frozen=True, kw_only=True, slots=True)
class BandRow:
    day: date
    sleeps: tuple[SleepMark, ...] = ()
    meals: tuple[MealMark, ...] = ()
    workouts: tuple[WorkoutMark, ...] = ()
    sleep_minutes: int | None = None
    """その日に起きた睡眠の合計。記録が無ければNone(0分と区別する)。"""
    label: str | None = None
    """日付の代わりに出す見出し。"""
    now: NowMark | None = None

    @property
    def is_short_sleep(self) -> bool:
        """仮眠を分けて記録した日を短いと誤らないよう、1日の合計で判定する。"""
        return self.sleep_minutes is not None and self.sleep_minutes < SHORT_SLEEP_MINUTES


def band_day_of(moment: datetime) -> date:
    """ある時刻が、どの日付の行に入るか。18時以降は翌日の行になる。"""
    local = moment.astimezone(APP_TIMEZONE)
    return local.date() + timedelta(days=1) if local.time() >= BAND_START else local.date()


def _percent(day: date, moment: datetime) -> float:
    start = local_datetime(day - timedelta(days=1), BAND_START)
    return (moment - start).total_seconds() / 60 / _DAY_MINUTES * 100


def _clock(moment: datetime) -> str:
    return moment.astimezone(APP_TIMEZONE).strftime("%H:%M")


def build_band_rows(
    days: Iterable[date],
    *,
    sleep_logs: Iterable[SleepLog],
    meal_logs: Iterable[MealLog],
    workout_logs: Iterable[WorkoutLog],
    now: datetime | None = None,
) -> list[BandRow]:
    """`days`の並び順で、1日1行の配置を返す。記録が無い日も行として残す。
    `now`を渡すと、その時刻が入る行に「いま」の線を付ける。"""
    ordered = list(days)
    sleeps: dict[date, list[SleepMark]] = {d: [] for d in ordered}
    totals: dict[date, int] = {}
    meals: dict[date, list[MealMark]] = {d: [] for d in ordered}
    workouts: dict[date, list[WorkoutMark]] = {d: [] for d in ordered}

    for sleep in sleep_logs:
        day = local_date_of(sleep.wake_time)
        if day not in sleeps:
            continue
        totals[day] = totals.get(day, 0) + sleep.duration_minutes
        left = max(0.0, _percent(day, sleep.bedtime))
        right = min(100.0, _percent(day, sleep.wake_time))
        # 18時以降だけの仮眠は起きた日の行の範囲に入らない。合計には含める。
        if right > left:
            sleeps[day].append(
                SleepMark(left=left, width=right - left, minutes=sleep.duration_minutes)
            )

    for meal in meal_logs:
        day = band_day_of(meal.consumed_at)
        if day in meals:
            meals[day].append(
                MealMark(
                    left=_percent(day, meal.consumed_at),
                    meal_type=meal.meal_type,
                    at=_clock(meal.consumed_at),
                )
            )

    for workout in workout_logs:
        day = band_day_of(workout.performed_at)
        if day not in workouts:
            continue
        minutes = sum(
            e.duration_minutes or 0
            for e in workout.exercises
            if e.category == ExerciseCategory.CARDIO
        )
        left = _percent(day, workout.performed_at)
        workouts[day].append(
            WorkoutMark(
                left=left,
                width=min(minutes / _DAY_MINUTES * 100, 100 - left) if minutes else None,
                minutes=minutes or None,
            )
        )

    return [
        BandRow(
            day=d,
            sleeps=tuple(sorted(sleeps[d], key=lambda m: m.left)),
            meals=tuple(sorted(meals[d], key=lambda m: m.left)),
            workouts=tuple(sorted(workouts[d], key=lambda m: m.left)),
            sleep_minutes=totals.get(d),
            now=NowMark(left=_percent(d, now), at=_clock(now))
            if now is not None and band_day_of(now) == d
            else None,
        )
        for d in ordered
    ]


def is_night_sleep(sleep: SleepLog, wake_day: date) -> bool:
    """`wake_day`の朝に終わる夜の睡眠か(昼以降に始めた仮眠を除く)。"""
    return local_date_of(sleep.wake_time) == wake_day and sleep.bedtime < local_datetime(
        wake_day, time(12, 0)
    )


def build_day_rows(
    day: date,
    *,
    sleep_logs: Iterable[SleepLog],
    meal_logs: Iterable[MealLog],
    workout_logs: Iterable[WorkoutLog],
    now: datetime,
) -> list[BandRow]:
    """「今日」ページ用の行。`day`の行に、必要なら「今夜」の行を足す。

    帯は18時で次の行に移るため、`day`の夕食は`day`の行に現れない。`day`の
    18時を過ぎたか、18時以降の記録があるときに2行目を出す。2行目に入れるのは
    `day`の夜の記録だけで、翌朝以降の食事や運動は含めない。
    """
    sleeps, meals, workouts = list(sleep_logs), list(meal_logs), list(workout_logs)
    [today] = build_band_rows(
        [day], sleep_logs=sleeps, meal_logs=meals, workout_logs=workouts, now=now
    )
    following = day + timedelta(days=1)
    [night] = build_band_rows(
        [following],
        sleep_logs=[s for s in sleeps if is_night_sleep(s, following)],
        meal_logs=[m for m in meals if local_date_of(m.consumed_at) == day],
        workout_logs=[w for w in workouts if local_date_of(w.performed_at) == day],
        now=now if local_date_of(now) == day else None,
    )
    if not (night.sleeps or night.meals or night.workouts or night.now):
        return [today]
    label = t("今夜") if local_date_of(now) == day else t("この日の夜")
    return [today, replace(night, label=label)]


# ============================================================
# 文字の配置
# ============================================================
# 文字を出すのは画面幅1024px以上だけ(それ未満はCSSで隠す)。そのときの帯の
# 最小幅(約780px)を基準に、文字と印の大きさを割合へ直す。
_TRACK_PX = 780
_GAP = 8 / _TRACK_PX * 100
_RIGHT_LIMIT = 100 + 48 / _TRACK_PX * 100  # 右端の余白までは、はみ出してよい

_Interval = tuple[float, float]


def _text_percent(text: str) -> float:
    pixels = sum(8 if ch.isascii() else 14 for ch in text)
    return pixels / _TRACK_PX * 100


def place_label(mark: _Interval, width: float, occupied: Iterable[_Interval]) -> str | None:
    """印の文字を置く側("right" / "left")を返す。どちらも重なるならNone。"""
    taken = list(occupied)
    for side, start in (("right", mark[1] + _GAP), ("left", mark[0] - _GAP - width)):
        end = start + width
        inside = start >= 0 and end <= _RIGHT_LIMIT
        if inside and all(end <= a or b <= start for a, b in taken):
            return side
    return None


def _meal_interval(meal: MealMark) -> _Interval:
    radius = (9 if meal.is_large else 7) / _TRACK_PX * 100
    return (meal.left - radius, meal.left + radius)


def _workout_interval(workout: WorkoutMark) -> _Interval:
    width = workout.width if workout.width is not None else 18 / _TRACK_PX * 100
    return (workout.left, workout.left + width)


# ============================================================
# HTMLの生成
# ============================================================
def format_duration(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    if not hours:
        return t("{minutes}分", minutes=rest)
    if not rest:
        return t("{hours}時間", hours=hours)
    return t("{hours}時間{minutes}分", hours=hours, minutes=rest)


def _weekday(day: date) -> str:
    return t("月,火,水,木,金,土,日").split(",")[day.weekday()]


def _label_html(mark: _Interval, text: str, occupied: list[_Interval]) -> str:
    width = _text_percent(text)
    side = place_label(mark, width, occupied)
    if side is None:
        return ""
    if side == "right":
        occupied.append((mark[1] + _GAP, mark[1] + _GAP + width))
        style = f"left:calc({mark[1]:.3f}% + 8px)"
    else:
        occupied.append((mark[0] - _GAP - width, mark[0] - _GAP))
        style = f"right:calc({100 - mark[0]:.3f}% + 8px)"
    return f'<span class="db-text" style="{style}">{escape(text)}</span>'


def _meal_name(meal_type: MealType | None) -> str:
    names = {
        MealType.BREAKFAST: t("朝食"),
        MealType.LUNCH: t("昼食"),
        MealType.DINNER: t("夕食"),
        MealType.SNACK: t("間食"),
        MealType.PRE_WORKOUT: t("運動前の食事"),
    }
    return t("最後の食事") if meal_type is None else names[meal_type]


def _workout_text(workout: WorkoutMark) -> str:
    if workout.minutes is None:
        return t("運動")
    return f"{t('運動')} {t('{minutes}分', minutes=workout.minutes)}"


def _labels_below(row: BandRow) -> list[str]:
    """大きい表示で、印の下に中央揃えで置く文字。重なるときは1段下げ、
    2段とも埋まっていれば省く。"""
    items = [(m.left, f"{_meal_name(m.meal_type)} {m.at}") for m in row.meals]
    items += [(w.left + (w.width or 0) / 2, _workout_text(w)) for w in row.workouts]
    lanes: list[float] = [-100.0, -100.0]  # 各段の、最後の文字の右端
    parts = []
    for center, text in sorted(items):
        half = _text_percent(text) / 2
        lane = next((i for i, end in enumerate(lanes) if center - half >= end + _GAP), None)
        if lane is None:
            continue
        lanes[lane] = center + half
        parts.append(
            f'<span class="db-text db-below db-lane-{lane}" style="left:{center:.3f}%">'
            f"{escape(text)}</span>"
        )
    return parts


def _now_html(now: NowMark) -> str:
    side = " db-now-right" if now.left < 15 else ""
    return (
        f'<span class="db-now{side}" style="left:{now.left:.3f}%">'
        f"<span>{escape(t('いま {time}', time=now.at))}</span></span>"
    )


def _row_html(row: BandRow, *, with_text: bool, show_date: bool, large: bool = False) -> str:
    parts: list[str] = []
    if row.now is not None:
        parts.append(_now_html(row.now))  # 印や文字の下に描くため、最初に置く
    if show_date:
        if row.label is not None:
            name = escape(row.label)
        else:
            # 毎日の日付を出す表示では、スマホ幅で月を省く。
            name = (
                f'<span class="db-month">{row.day.month}/</span>'
                f"{row.day.day} {escape(_weekday(row.day))}"
            )
        parts.append(f'<span class="db-date">{name}</span>')

    for sleep in row.sleeps:
        text, prefix = format_duration(sleep.minutes), ""
        if large:
            longer = f"{t('睡眠')} {text}"
            if _text_percent(longer) + _GAP <= sleep.width:
                prefix = f'<span class="db-wide">{escape(t("睡眠"))} </span>'
        inner = ""
        if with_text and _text_percent(text) + _GAP <= sleep.width:
            inner = f"<span>{prefix}{escape(text)}</span>"
        parts.append(
            f'<span class="db-sleep" style="left:{sleep.left:.3f}%;width:{sleep.width:.3f}%">'
            f"{inner}</span>"
        )
    for workout in row.workouts:
        width = f"width:{workout.width:.3f}%" if workout.width is not None else ""
        kind = "db-workout" if workout.width is not None else "db-workout db-fixed"
        parts.append(f'<span class="{kind}" style="left:{workout.left:.3f}%;{width}"></span>')
    for meal in row.meals:
        kind = "db-meal db-dinner" if meal.is_large else "db-meal"
        parts.append(f'<span class="{kind}" style="left:{meal.left:.3f}%"></span>')

    if large:
        parts += _labels_below(row)
    elif with_text:
        occupied: list[_Interval] = [
            *((s.left, s.left + s.width) for s in row.sleeps),
            *(_meal_interval(m) for m in row.meals),
            *(_workout_interval(w) for w in row.workouts),
        ]
        for meal in row.meals:
            if meal.meal_type == MealType.DINNER:
                parts.append(_label_html(_meal_interval(meal), f"{t('夕食')} {meal.at}", occupied))
        for workout in row.workouts:
            parts.append(_label_html(_workout_interval(workout), _workout_text(workout), occupied))

    short = " db-short" if row.is_short_sleep else ""
    return f'<div class="db-row{short}">{"".join(parts)}</div>'


def _aria_label(rows: list[BandRow]) -> str:
    days = []
    for row in rows:
        name = row.label or f"{row.day.month}/{row.day.day} {_weekday(row.day)}"
        value = t("記録なし") if row.sleep_minutes is None else format_duration(row.sleep_minutes)
        days.append(f"{name} {value}")
    return t("18時から翌18時までの睡眠・食事・運動。睡眠時間: {days}", days=t("、").join(days))


def build_band_html(rows: list[BandRow], *, large: bool = False) -> str:
    """帯全体のHTML。行数が多いほど行を細くし、文字と日付を省く。
    `large`は1〜2行を大きく出すときに使う。"""
    size = "db-week" if len(rows) <= 14 else "db-month-view" if len(rows) <= 45 else "db-quarter"
    with_text = size == "db-week"
    ticks = "".join(
        f'<span class="db-tick{" db-minor" if i % 2 else ""}" style="left:{i * 12.5}%">'
        f"<span>{escape(t('{hour}時', hour=(18 + 3 * i) % 24))}</span></span>"
        for i in range(9)
    )
    body = "".join(
        _row_html(
            row, with_text=with_text, show_date=with_text or row.day.weekday() == 0, large=large
        )
        for row in rows
    )
    if large:
        size += " db-large"
    return (
        f'<div class="day-band {size}" role="img" aria-label="{escape(_aria_label(rows))}">'
        f'<div class="db-track">{ticks}<div class="db-rows">{body}</div></div></div>'
    )


_CSS = """
<style>
/* 帯は本文の幅を超えて、画面の端まで広げる。 */
[class*="st-key-day-band"] {
    width: 100vw !important;
    max-width: 100vw !important;
    margin-left: calc(50% - 50vw);
}
.day-band {
    --edge: max(64px, calc((100% - 1312px) / 2));
    background: linear-gradient(90deg, #6b4a7e, #33366e 20%, #1d2756 33%, #2b3b78 50%,
                #a35d78 58%, #456c9a 66%, #3f6a97 90%, #6d6c9c);
    box-sizing: border-box;
    color: #ffffff;
    font-size: 14px;
    line-height: 1.4;
    padding: 12px var(--edge) 20px calc(var(--edge) + 106px);
}
.db-track { position: relative; padding-top: 36px; }
.db-tick {
    position: absolute; top: 28px; bottom: 0; width: 1px;
    background: rgba(255, 255, 255, 0.22);
}
.db-tick > span {
    position: absolute; top: -28px; left: 0; transform: translateX(-50%); white-space: nowrap;
}
.db-row { position: relative; height: 56px; }
.db-row > span { position: absolute; top: 50%; transform: translateY(-50%); }
.db-date { left: -106px; white-space: nowrap; }
/* 日付を週の初めしか出さない表示では、太字が誤解を招くため使わない。 */
.db-week .db-short .db-date { font-weight: 700; }
.db-row > .db-sleep {
    align-items: center; background: #dfe5ff; border-radius: 999px; color: #161d3a;
    display: flex; font-weight: 700; height: 26px; justify-content: center;
    overflow: hidden; white-space: nowrap;
}
.db-short > .db-sleep { background: #ffd9a0; }
/* 食事と運動の印は、帯の明るい部分では背景との差が小さいため、濃い縁を付ける。 */
.db-row > .db-meal {
    background: #f6b45a; border: 1.5px solid #161d3a; border-radius: 50%;
    box-sizing: border-box; height: 14px; width: 14px; transform: translate(-50%, -50%);
}
.db-row > .db-dinner { height: 18px; width: 18px; }
.db-row > .db-workout {
    background: #ffb3c4; border: 1.5px solid #161d3a; border-radius: 4px;
    box-sizing: border-box; height: 26px; min-width: 6px;
}
.db-row > .db-fixed { width: 18px; }
.db-text { white-space: nowrap; }

.db-large .db-row { height: 128px; }
.db-large .db-row > .db-sleep { font-size: 16px; height: 38px; }
.db-large .db-row > .db-meal { height: 18px; width: 18px; }
.db-large .db-row > .db-dinner { height: 22px; width: 22px; }
.db-large .db-row > .db-workout { height: 34px; }
.db-large .db-row > .db-below { transform: translateX(-50%); }
.db-large .db-row > .db-lane-0 { top: 88px; }
.db-large .db-row > .db-lane-1 { top: 107px; }
.db-row > .db-now { background: #ffffff; height: 100%; width: 3px; }
.db-now > span {
    font-weight: 700; position: absolute; right: 9px; top: 0; white-space: nowrap;
}
.db-now-right > span { left: 9px; right: auto; }

.db-month-view .db-row { height: 14px; }
.db-month-view .db-row > .db-sleep { height: 9px; }
.db-month-view .db-row > .db-workout { height: 10px; border-width: 1px; border-radius: 2px; }
.db-month-view .db-row > .db-fixed { width: 10px; }
.db-month-view .db-row > .db-meal { height: 7px; width: 7px; border-width: 1px; }
.db-month-view .db-row > .db-dinner { height: 10px; width: 10px; }
.db-quarter .db-row { height: 6px; }
.db-quarter .db-row > .db-sleep { height: 4px; }
.db-quarter .db-row > .db-workout { height: 5px; border-width: 0; border-radius: 1px; }
.db-quarter .db-row > .db-fixed { width: 6px; }
.db-quarter .db-row > .db-meal { height: 4px; width: 4px; border-width: 0; }
.db-quarter .db-row > .db-dinner { height: 5px; width: 5px; }

@media (max-width: 1023px) {
    .db-text { display: none; }
}
@media (max-width: 640px) {
    .day-band { font-size: 12px; padding: 10px 24px 16px; }
    .db-minor > span, .db-week .db-month, .db-wide { display: none; }
    .db-large .db-row > .db-sleep { font-size: 12px; }
    .db-minor { visibility: hidden; }
    .db-week .db-row { height: 52px; }
    /* 日付は印の上に置く。 */
    .db-week .db-row > span { top: 68%; }
    .db-week .db-row > .db-date { left: 0; top: 20%; }
    .db-large .db-row { height: 108px; }
    .db-large .db-row > .db-now { top: 50%; }
    .db-now > span { bottom: 0; top: auto; }
    .db-month-view, .db-quarter { padding-left: 66px; }
    .db-month-view .db-date, .db-quarter .db-date { left: -58px; font-size: 11px; }
}
</style>
"""


def render_day_band(rows: list[BandRow], *, key: str = "day-band", large: bool = False) -> None:
    """帯を画面幅いっぱいに描く。1ページに複数置くときは`key`を
    `day-band-...`の形で変える(CSSが`st-key-day-band`で始まるクラスを見るため)。"""
    with st.container(key=key):
        st.html(_CSS + build_band_html(rows, large=large))
