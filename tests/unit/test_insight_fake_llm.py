"""キー無しで動くFake LLMの、ツール選択と回答言語の検証。"""

from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path

import pytest

from health_intelligence.domain.enums import Locale
from health_intelligence.insight_agent.llm.protocols import Message, ToolSpec
from health_intelligence.insight_agent.llm.rule_based_fake import RuleBasedFakeLLM
from health_intelligence.insight_agent.prompts import DISCLAIMERS, build_system_prompt
from health_intelligence.insight_agent.services.metrics import (
    METRICS,
    mean_display,
    metric_display,
)
from health_intelligence.insight_agent.tools import charts
from health_intelligence.insight_agent.tools.builtin import build_default_registry

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))

from i18n import TRANSLATIONS  # noqa: E402

TODAY = date(2026, 11, 7)
JAPANESE = re.compile(r"[ぁ-んァ-ヶ一-龠]")
SPECS = build_default_registry(None, None).specs()  # type: ignore[arg-type]

EXAMPLES = [
    ("この3か月で、睡眠が短かった日の共通点は?", ["compare_days"], "sleep_duration_min"),
    ("夕食が遅い日は、睡眠が短くなっている?", ["compare_days"], "prev_day_late_meal"),
    (
        "運動した日としなかった日で、睡眠時間に違いはある?",
        ["compare_days"],
        "prev_day_workout_intensity",
    ),
    (
        "今の健康スコアと、優先して直すべき点は?",
        ["get_health_score", "get_recommendations"],
        None,
    ),
]


def _ask(question: str, tools: list[ToolSpec] = SPECS, history: tuple[Message, ...] = ()):
    return (
        RuleBasedFakeLLM()
        .generate(
            system=build_system_prompt(today=TODAY),
            messages=[*history, Message("user", question)],
            tools=tools,
        )
        .message
    )


@pytest.mark.parametrize(("question", "tools", "condition"), EXAMPLES)
def test_example_questions_use_matching_tools_in_both_languages(
    question: str, tools: list[str], condition: str | None
) -> None:
    for text in (question, TRANSLATIONS[question]):
        calls = _ask(text).tool_calls
        assert [c.name for c in calls] == tools, text
        if condition is not None:
            assert calls[0].arguments["condition"]["metric"] == condition, text


@pytest.mark.parametrize(
    "question",
    [
        "疲れたとメモに書いてある日は?",
        "平日と休日の睡眠を集計して",
        "明日の睡眠時間を予測して。夕食は21時です",
        "睡眠に最も影響している要因は?",
        "What did I write in my notes about being tired?",
        "Which factors affect my sleep the most?",
        "How will I sleep tomorrow if I eat dinner late?",
    ],
)
def test_unregistered_tools_are_never_called(question: str) -> None:
    message = _ask(question)
    assert message.tool_calls == ()
    if JAPANESE.search(question):
        assert "まだ使えません" in message.text
    else:
        assert "not available yet" in message.text and not JAPANESE.search(message.text)


def test_same_metric_is_never_correlated_with_itself() -> None:
    calls = _ask("Is my sleep duration related to how I sleep?").tool_calls
    assert all(c.arguments.get("x_metric") != "sleep_duration_min" for c in calls)


def test_latest_question_is_used_not_the_history() -> None:
    history = (Message("user", "What is my health score?"), Message("assistant", "90"))
    [call] = _ask("Is breakfast size related to my sleep?", history=history).tool_calls
    assert call.name == "correlate"


def test_localize_resolves_nested_language_pairs_only() -> None:
    chart = charts.bar_chart(
        charts.tr("睡眠", "Sleep"),
        [(charts.tr("全体", "Overall"), 1.0), ("2026-11-07", 2.0)],
        y_label=charts.tr("分", "min"),
    )
    en = charts.localize(chart, "en")
    assert charts.localize(chart, "ja")["title"] == "睡眠" and en["title"] == "Sleep"
    assert [p["x"] for p in en["series"][0]["points"]] == ["Overall", "2026-11-07"]
    assert chart["title"] == {"ja": "睡眠", "en": "Sleep"}  # 元のデータは変更しない


def test_english_labels_units_and_disclaimer_contain_no_japanese() -> None:
    for name, metric in METRICS.items():
        assert metric.label_ja and metric.label_en.isascii()
        assert not JAPANESE.search(metric_display(name, "en")[1])
        assert not JAPANESE.search(mean_display(name, 1.0, "en")[1])
    assert not JAPANESE.search(DISCLAIMERS[Locale.EN])
