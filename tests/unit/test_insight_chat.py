"""「AIに質問」ページの、Streamlitの画面に依存しない部分のテスト。"""

from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

import pytest

from health_intelligence.auth import AuthSessionState
from health_intelligence.domain.enums import Locale
from health_intelligence.insight_agent.loop import AgentAnswer
from health_intelligence.insight_agent.prompts import DISCLAIMERS
from health_intelligence.insight_agent.tools import charts
from health_intelligence.insight_agent.tools.base import ToolExecution

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))

from components.insight_chat import (  # noqa: E402
    Conversation,
    Turn,
    build_chart,
    build_history,
    comparison_band_rows,
    conversation_key,
)


def _turn(i: int, status: str = "ok", locale: Locale = Locale.JA) -> Turn:
    return Turn(f"q{i}", AgentAnswer(text=f"a{i}\n\n{DISCLAIMERS[locale]}", status=status))


def test_history_is_last_three_answers_without_the_disclaimer() -> None:
    turns = [_turn(1), _turn(2), _turn(3, locale=Locale.EN), _turn(4)]
    assert build_history(turns) == [("q2", "a2"), ("q3", "a3"), ("q4", "a4")]


def test_history_skips_failed_and_interrupted_turns() -> None:
    turns = [_turn(1), _turn(2, "llm_error"), Turn("q3"), _turn(4, "empty")]
    assert build_history(turns) == [("q1", "a1")]


def test_logout_removes_every_conversation() -> None:
    state: dict[str, object] = {"unrelated": 1}
    auth = AuthSessionState(state)
    user_id = uuid4()
    auth.login(user_id)
    state[conversation_key(user_id)] = Conversation([Turn("private")])
    auth.logout()
    assert conversation_key(user_id) not in state and state["unrelated"] == 1


@pytest.mark.parametrize(
    ("chart", "mark"),
    [
        (charts.line_chart("t", [("2026-11-01", 7.0)], y_label="h"), "line"),
        (charts.bar_chart("t", [("a.b:c", 1.0)], y_label="h"), "bar"),
        (charts.scatter_chart("t", [(1.0, 2.0)], x_label="x", y_label="y"), "circle"),
    ],
)
def test_every_chart_kind_is_drawable(chart: dict, mark: str) -> None:
    assert build_chart(chart).to_dict()["mark"]["type"] == mark


def _comparison(metric: str = "sleep_duration_min", op: str = "<", **means: tuple) -> ToolExecution:
    metrics = {
        name: {"group_a": {"n": 21, "mean": a}, "group_b": {"n": 66, "mean": b}}
        for name, (a, b) in means.items()
    }
    return ToolExecution(
        name="compare_days",
        arguments={},
        ok=True,
        content={
            "ok": True,
            "data": {
                "condition": {"metric": metric, "op": op, "value": 360},
                "n_group_a": 21,
                "n_group_b": 66,
                "metrics": metrics,
            },
        },
        duration_ms=1.0,
    )


def test_comparison_band_uses_exactly_the_returned_means() -> None:
    rows = comparison_band_rows(
        _comparison(
            sleep_duration_min=(330.0, 435.0),
            sleep_bedtime_hour=(24.75, 23.5),
            prev_day_last_meal_hour=(21.8, None),
        )
    )
    assert rows is not None
    short, others = rows
    assert (short.label, others.label) == ("短かった日", "それ以外")
    assert short.sleeps[0].minutes == 330 and others.sleeps[0].minutes == 435
    assert short.sleeps[0].left == pytest.approx(6.75 / 24 * 100)
    assert [m.at for m in short.meals] == ["21:48"]
    assert others.meals == ()  # 平均が無い食事は補わない


def test_comparison_band_is_skipped_unless_every_required_mean_exists() -> None:
    both = {"sleep_duration_min": (330.0, 435.0), "sleep_bedtime_hour": (24.75, 23.5)}
    assert comparison_band_rows(_comparison(**both)) is not None
    assert comparison_band_rows(_comparison(op="==", **both)) is None
    assert comparison_band_rows(_comparison(metric="late_meal", **both)) is None
    assert comparison_band_rows(_comparison(sleep_duration_min=(330.0, 435.0))) is None
    missing = both | {"sleep_bedtime_hour": (24.75, None)}
    assert comparison_band_rows(_comparison(**missing)) is None
