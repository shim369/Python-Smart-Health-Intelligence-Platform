"""AIに質問ページ(食事・運動・睡眠の記録についての質問に、根拠つきで答える)。"""

from __future__ import annotations

import sys
from pathlib import Path

# インポート前に app/ ディレクトリを sys.path へ追加
app_dir = Path(__file__).resolve().parents[1]
if str(app_dir) not in sys.path:
    sys.path.insert(0, str(app_dir))

import streamlit as st  # noqa: E402
from auth_guard import require_login  # noqa: E402
from components.insight_chat import (  # noqa: E402
    Conversation,
    Turn,
    build_history,
    conversation_key,
    render_answer,
)
from i18n import t  # noqa: E402
from services import get_insight_agent  # noqa: E402

auth_state = require_login()
user_id = auth_state.require_user_id()

st.title(":material/chat: " + t("AIに質問"))
st.caption(t("食事・運動・睡眠の記録をもとに、質問に答えます。"))

# 会話はSession Stateにだけ保存する(DBには保存しない。ログアウト時に削除される)。
conversation: Conversation = st.session_state.setdefault(conversation_key(user_id), Conversation())

# 送信直後に一度rerunし、入力欄とボタンを無効にした状態で回答を生成する(二重送信の防止)。
question = conversation.pending
conversation.pending = None
is_running = question is not None

for index, turn in enumerate(conversation.turns):
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(turn.question)
    with st.chat_message("assistant", avatar=":material/monitor_heart:"):
        if turn.answer is None:
            st.info(t("回答の生成が中断されました。もう一度質問してください。"))
        else:
            render_answer(turn.answer, key=str(index))

submitted: str | None = None
if not conversation.turns and not is_running:
    st.write(t("質問の例"))
    examples = [
        t("この3か月で、睡眠が短かった日の共通点は?"),
        t("夕食が遅い日は、睡眠が短くなっている?"),
        t("運動した日としなかった日で、睡眠時間に違いはある?"),
        t("今の健康スコアと、優先して直すべき点は?"),
    ]
    for i, example in enumerate(examples):
        if st.button(example, key=f"insight_example_{i}", width="stretch"):
            submitted = example

answer_area = st.container()
st.caption(t("質問と、回答に必要な記録データが Google の Gemini API に送信されます"))
typed = st.chat_input(t("記録について質問する"), key="insight_input", disabled=is_running)
submitted = submitted or (typed.strip() if typed else None)

if question is not None:
    history = build_history(conversation.turns)
    current = Turn(question)
    conversation.turns.append(current)
    with answer_area:
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(question)
        with (
            st.chat_message("assistant", avatar=":material/monitor_heart:"),
            st.spinner(t("記録を調べています...")),
        ):
            current.answer = get_insight_agent().ask(
                user_id, question, locale=auth_state.locale, history=history
            )
    st.rerun()

if submitted:
    conversation.pending = submitted
    st.rerun()
