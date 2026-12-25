"""「AIに質問」ページをStreamlitのAppTestで動かすテスト(DB・AI APIは使わない)。"""

from __future__ import annotations

import sys
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from streamlit.testing.v1 import AppTest

from health_intelligence.domain.enums import Locale
from health_intelligence.insight_agent.loop import AgentAnswer

_APP_DIR = Path(__file__).resolve().parents[2] / "app"
sys.path.insert(0, str(_APP_DIR))

import services  # noqa: E402


class StubAgent:
    def __init__(self) -> None:
        self.calls: list[tuple[UUID, str, Locale, list[tuple[str, str]]]] = []

    def ask(self, user_id, question, *, locale, history):
        self.calls.append((user_id, question, locale, history))
        return AgentAnswer(text=f"answer to {question}", status="ok")


@pytest.fixture
def agent(monkeypatch: pytest.MonkeyPatch) -> StubAgent:
    stub = StubAgent()
    monkeypatch.setattr(services, "get_insight_agent", lambda: stub)
    return stub


def _login(at: AppTest, user_id: UUID, locale: Locale = Locale.JA) -> AppTest:
    at.session_state["authenticated"] = True
    at.session_state["user_id"] = user_id
    at.session_state["locale"] = locale
    return at.run()


def _page() -> AppTest:
    return AppTest.from_file(str(_APP_DIR / "pages" / "insight.py"), default_timeout=30)


def test_example_and_follow_up_are_asked_once_for_the_logged_in_user(agent: StubAgent) -> None:
    user_id = uuid4()
    at = _login(_page(), user_id)
    assert len([b for b in at.button if (b.key or "").startswith("insight_example_")]) == 4
    example = at.button(key="insight_example_1").label
    at.button(key="insight_example_1").click().run()
    at.chat_input[0].set_value("次の質問").run()
    assert not at.exception
    assert [h.value for h in at.header] == [example, "次の質問"]
    assert any(m.value == "answer to 次の質問" for m in at.markdown)
    assert agent.calls == [
        (user_id, example, Locale.JA, []),
        (user_id, "次の質問", Locale.JA, [(example, f"answer to {example}")]),
    ]
    assert not at.chat_input[0].disabled


def test_page_is_translated_and_passes_the_locale(agent: StubAgent) -> None:
    at = _login(_page(), uuid4(), Locale.EN)
    assert "Ask AI" in at.title[0].value
    assert any("sent to Google's Gemini API" in m.value for m in at.markdown)
    at.button(key="insight_example_0").click().run()
    assert agent.calls[0][2] is Locale.EN and agent.calls[0][1].startswith("What do my")


def test_conversation_is_not_shown_to_another_user(agent: StubAgent) -> None:
    at = _login(_page(), uuid4())
    at.chat_input[0].set_value("ひみつの質問").run()
    assert len(at.header) == 1
    assert len(_login(at, uuid4()).header) == 0


def test_login_is_required(agent: StubAgent) -> None:
    at = _page().run()
    assert at.warning and not at.chat_input
