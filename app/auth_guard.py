"""各ページの先頭で認証状態をチェックするヘルパー。

architecture.md Section 9 Session State Architecture:
`AuthSessionState`(auth/session_state.py)をStreamlitの
`st.session_state`にバインドして使う。

`streamlit_app.py`のst.navigation()ルーターが未認証時はログイン
ページしか表示しないため、通常はここでの未認証到達は起きない想定
だが、直接URLアクセス等への防御としてここでもチェックする
(多層防御)。
"""

from __future__ import annotations

import streamlit as st
from i18n import LOCALE_LABELS, t
from services import get_user_service

from health_intelligence.auth import AuthSessionState


def require_login() -> AuthSessionState:
    """未認証の場合はログインを促して描画を止める。認証済みなら
    ページ右上の「設定」に言語切り替え・ログアウトボタンを表示する。"""
    auth_state = AuthSessionState(st.session_state)
    auth_state.initialize()

    if not auth_state.is_authenticated:
        st.warning(t("ログインしてください。"))
        st.stop()

    with (
        st.container(key="page-settings", horizontal=True, horizontal_alignment="right"),
        st.popover(t("設定"), icon=":material/settings:"),
    ):
        locales = list(LOCALE_LABELS)
        selected_locale = st.selectbox(
            t("言語"),
            options=locales,
            index=locales.index(auth_state.locale),
            format_func=lambda loc: LOCALE_LABELS[loc],
            key="locale_switcher",
        )
        if selected_locale != auth_state.locale:
            auth_state.set_locale(selected_locale)
            get_user_service().update_locale(auth_state.require_user_id(), selected_locale)
            st.rerun()

        if st.button(t("ログアウト")):
            auth_state.logout()
            st.logout()
            # st.logout()はブラウザへのリダイレクトを予約するだけで、
            # このスクリプト実行自体は続行してしまう。ここで止めないと
            # 未認証状態になったauth_stateのままページ本体の描画が進み、
            # require_user_id()等が例外を投げてエラー画面が一瞬表示される。
            st.stop()

    return auth_state
