"""ログインページ。

未認証時に`streamlit_app.py`のルーターから唯一表示されるページ。
ダッシュボードの「24時間の帯」を半円に曲げた空を画面いっぱいに描き、その内側に
見出しとGoogleアカウントでのログイン(`st.login()`)ボタンを置く。ログイン成功後の
User取得/作成・許可リストチェックは`streamlit_app.py`側で行う。

ログイン画面には言語切り替えを置かない。`st.login()`はOAuthプロバイダを
経由するリダイレクトを伴い、戻ってきた時点でst.session_stateがリセット
されるため、ここでの切り替えをログイン後まで引き継ぐことができない
(streamlit_app.pyのdetect_browser_locale()参照)。そのためログイン画面の
文言は常に固定で英語表示にする。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402
from components.login_sky import render_login_sky  # noqa: E402

render_login_sky()

with st.container(key="login-brand"):
    st.markdown(":material/monitor_heart: Smart Health Intelligence Platform")

with st.container(key="login-panel", horizontal_alignment="center"):
    st.title("See how your evening shapes your sleep", anchor=False, text_alignment="center")
    st.markdown(
        "Log meals, sleep and workouts, then ask what your days have in common.",
        text_alignment="center",
    )
    if not st.user.get("is_logged_in", False):
        st.button("Continue with Google", on_click=st.login, type="primary")
    st.caption("Invite only. Use an approved Google account.", text_alignment="center")

if not st.user.get("is_logged_in", False):
    st.stop()
