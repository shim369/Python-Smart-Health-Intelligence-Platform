"""「AIに質問」ページの会話の状態と、回答(グラフ・所見・根拠)の描画。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from uuid import UUID

import altair as alt
import pandas as pd
import streamlit as st
from components.day_band import BandRow, MealMark, SleepMark, render_day_band
from i18n import current_locale, t

from health_intelligence.auth.session_keys import INSIGHT_CHAT_KEY_PREFIX
from health_intelligence.insight_agent.loop import AgentAnswer
from health_intelligence.insight_agent.prompts import DISCLAIMERS
from health_intelligence.insight_agent.services.findings import (
    ComparisonFinding,
    CorrelationFinding,
    build_findings,
)
from health_intelligence.insight_agent.tools.base import ToolExecution
from health_intelligence.insight_agent.tools.charts import localize

MAX_HISTORY_TURNS = 3
"""LLMに渡す直近の往復数。"""
_ANSWERED = ("ok", "max_tool_calls")


@dataclass
class Turn:
    question: str
    answer: AgentAnswer | None = None
    """生成中、または生成が中断された場合はNone。"""


@dataclass
class Conversation:
    turns: list[Turn] = field(default_factory=list)
    pending: str | None = None
    """送信済みで、まだ処理を始めていない質問。"""


def conversation_key(user_id: UUID) -> str:
    return f"{INSIGHT_CHAT_KEY_PREFIX}{user_id}"


def build_history(turns: list[Turn]) -> list[tuple[str, str]]:
    """LLMに渡す直近の(質問, 回答)。回答できなかった分と、固定の注意書きは除く。"""
    history = []
    for turn in turns:
        if turn.answer is None or turn.answer.status not in _ANSWERED:
            continue
        text = turn.answer.text
        for disclaimer in DISCLAIMERS.values():
            text = text.removesuffix(disclaimer).rstrip()
        history.append((turn.question, text))
    return history[-MAX_HISTORY_TURNS:]


def _tool_label(name: str) -> str:
    labels = {
        "get_data_overview": t("記録の件数と期間"),
        "get_sleep_logs": t("睡眠の記録"),
        "get_meal_logs": t("食事の記録"),
        "get_workout_logs": t("運動の記録"),
        "compare_days": t("日どうしの比較"),
        "correlate": t("2つの指標の関係"),
        "get_health_score": t("健康スコア"),
        "get_recommendations": t("改善提案"),
        "search_notes": t("メモの検索"),
    }
    return labels.get(name, name)


def evidence_line(execution: ToolExecution) -> str:
    """根拠1件分の表示(ツール名・期間・使った件数)。"""
    label = f"{_tool_label(execution.name)} (`{execution.name}`)"
    if not execution.ok:
        return f"{label}: {t('取得できませんでした')}"
    if execution.name in ("get_health_score", "get_recommendations"):
        return f"{label}: {t('食事・睡眠・運動は直近7日、体重は直近30日')}"
    period = execution.content["evidence"]["period"]
    shown = period.replace("..", " – ").strip() if period else t("全期間")
    # 比較・相関は記録の件数ではなく、計算に使えた日数を数えている。
    by_day = execution.name in ("compare_days", "correlate")
    used = t("{n}日", n=execution.rows_used) if by_day else t("{n}件", n=execution.rows_used)
    if execution.name == "search_notes" and execution.content["data"]["hits"]:
        dates = sorted({hit["date"] for hit in execution.content["data"]["hits"]})
        used = f"{used} ({', '.join(dates)})"
    return f"{label}: {shown} / {used}"


def build_chart(chart: dict[str, Any]) -> alt.Chart:
    """言語を解決済みのグラフ仕様(line / bar / scatter)をAltairで描く。"""
    df = pd.DataFrame(chart["series"][0]["points"])
    y = alt.Y("y:Q", title=chart["y_label"] or None)
    if chart["kind"] == "scatter":
        return (
            alt.Chart(df)
            .mark_circle(size=60, opacity=0.6)
            .encode(
                x=alt.X("x:Q", title=chart["x_label"], scale=alt.Scale(zero=False)),
                y=y.scale(zero=False),
            )
        )
    many = df["x"].nunique() > 7
    x = alt.X(
        "x:N",
        sort=None,
        title=None,
        axis=alt.Axis(labelAngle=-45 if many else 0, labelOverlap=True, labelLimit=240),
    )
    if chart["kind"] == "line":
        return alt.Chart(df).mark_line(point=True).encode(x=x, y=y.scale(zero=False))
    return alt.Chart(df).mark_bar(cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(x=x, y=y)


def _render_correlation(finding: CorrelationFinding) -> None:
    st.markdown(f"**{finding.verdict_text}**")
    details = [t("{n}日", n=finding.n), finding.reliability_text]
    if finding.r is not None:
        details.insert(0, f"r = {finding.r:.2f}")
    st.caption(" / ".join(details))


def _render_comparison(finding: ComparisonFinding) -> None:
    st.markdown(f"**{finding.title}**")
    st.caption(
        t(
            "グループA: 条件に当てはまる{a}日 / グループB: それ以外の{b}日",
            a=finding.n_a,
            b=finding.n_b,
        )
    )
    for row in finding.rows:
        st.markdown(f"- {row.label}: {row.verdict_text}")
        means = " / ".join(
            f"{group} {'-' if mean is None else f'{mean:g}{row.unit}'} (n={n})"
            for group, mean, n in (("A", row.mean_a, row.n_a), ("B", row.mean_b, row.n_b))
        )
        st.caption(" / ".join(x for x in (means, row.strength_text, row.reliability_text) if x))


# ============================================================
# 2グループの平均を並べる帯
# ============================================================
_BAND_START_HOUR = 18
_SHORT_OPS, _LONG_OPS = ("<", "<="), (">", ">=")


def _band_position(hour: float) -> float:
    """前日0時からの時間(23.5や24.5)を、18時から翌18時までの帯の位置(%)にする。"""
    return (hour - _BAND_START_HOUR) / 24 * 100


def _group_row(label: str, metrics: Mapping[str, Any], group: str) -> BandRow | None:
    """1グループ分の行。就寝時刻か睡眠時間の平均が無ければNone(推測で補わない)。"""

    def mean(name: str) -> float | None:
        return metrics[name][group]["mean"] if name in metrics else None

    bedtime, duration = mean("sleep_bedtime_hour"), mean("sleep_duration_min")
    if bedtime is None or duration is None:
        return None
    left, width = _band_position(bedtime), duration / (24 * 60) * 100
    if left < 0 or left + width > 100:
        return None
    meals: tuple[MealMark, ...] = ()
    last_meal = mean("prev_day_last_meal_hour")
    if last_meal is not None and 0 <= _band_position(last_meal) <= 100:
        minutes = round(last_meal * 60)
        at = f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"
        meals = (MealMark(left=_band_position(last_meal), meal_type=None, at=at),)
    return BandRow(
        day=date.min,  # 特定の日ではないため使わない(labelを出す)
        label=label,
        sleeps=(SleepMark(left=left, width=width, minutes=round(duration)),),
        meals=meals,
        sleep_minutes=round(duration),
    )


def comparison_band_rows(execution: ToolExecution) -> list[BandRow] | None:
    """睡眠時間で日を2つに分けた`compare_days`の結果を、帯の2行にする。

    使うのはツールが返した平均値だけ。両方のグループに必要な平均がそろわなければ
    Noneを返し、通常のグラフに任せる。
    """
    if execution.name != "compare_days" or not execution.ok:
        return None
    data = execution.content["data"]
    condition, metrics = data["condition"], data["metrics"]
    if condition["metric"] != "sleep_duration_min":
        return None
    if condition["op"] in _SHORT_OPS:
        label = t("短かった日")
    elif condition["op"] in _LONG_OPS:
        label = t("長かった日")
    else:
        return None
    rows = [
        _group_row(label, metrics, "group_a"),
        _group_row(t("それ以外"), metrics, "group_b"),
    ]
    complete = [row for row in rows if row is not None]
    return complete if len(complete) == 2 else None


def _render_comparison_band(execution: ToolExecution, *, key: str) -> None:
    rows = comparison_band_rows(execution)
    if rows is None:
        return
    render_day_band(rows, key=f"day-band-{key}", large=True)
    st.caption(
        t(
            "それぞれの日の平均です。{label}: {a}日 / それ以外: {b}日",
            label=rows[0].label,
            a=execution.content["data"]["n_group_a"],
            b=execution.content["data"]["n_group_b"],
        )
    )


def render_question(question: str) -> None:
    """質問を見出しとして大きく出す。改行は、見出しが途中で切れないよう空白にする。"""
    st.header(" ".join(question.split()))


def render_answer(answer: AgentAnswer, *, key: str) -> None:
    """回答本文(注意書き込み)の下に、グラフ・所見・根拠を順に表示する。"""
    locale = current_locale().value
    for i, execution in enumerate(answer.tool_trace):
        _render_comparison_band(execution, key=f"{key}-{i}")
    st.markdown(answer.text)

    charts = [c for execution in answer.tool_trace for c in execution.charts]
    for i, chart in enumerate(localize(charts, locale)):
        with st.container(border=True, key=f"insight-card-{key}-chart-{i}"):
            st.caption(chart["title"])
            st.altair_chart(build_chart(chart), width="stretch", key=f"insight-chart-{key}-{i}")

    for i, finding in enumerate(build_findings(answer.tool_trace, locale)):
        with st.container(border=True, key=f"insight-card-{key}-finding-{i}"):
            if isinstance(finding, CorrelationFinding):
                _render_correlation(finding)
            else:
                _render_comparison(finding)

    if answer.tool_trace:
        with st.expander(t("根拠")):
            st.markdown("\n".join(f"- {evidence_line(e)}" for e in answer.tool_trace))
