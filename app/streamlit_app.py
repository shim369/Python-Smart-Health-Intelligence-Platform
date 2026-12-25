"""Streamlitアプリのエントリーポイント(ルーター)。

`st.navigation()` + `st.Page()`により、ファイル名(ASCII)と
メニューの表示名(日本語)を分離する。ページのファイルは`views/`に置く
(`pages/`という名前だと、起動直後に`/today`などを直接開いたとき、
Streamlitが旧方式の自動メニューで表示してしまうため)。未認証時はログインページのみを
ナビゲーションに含めることで、実質的な認証ガードとしても機能させる
(architecture.md Section 9.1 Session Lifecycle)。

認証はStreamlit標準の`st.login()`が発行する認証Cookieに一本化する。
ブラウザ更新で`st.session_state`(`AuthSessionState`)が失われても、
Cookie自体は残るため`st.user["is_logged_in"]`はTrueのままとなる。
その場合はここで許可リストチェック→User取得/作成をやり直し、
`AuthSessionState`へ再度ログイン状態を反映する。

各ページ内の`auth_guard.require_login()`は、直接URLアクセス等に
対する防御として残す(多層防御)。
"""

from __future__ import annotations

import streamlit as st
from components.theme import apply_theme
from i18n import detect_browser_locale, t
from services import get_user_service

from health_intelligence.auth import AuthSessionState, is_email_allowed, parse_allowed_emails
from health_intelligence.config import load_environment
from health_intelligence.logging_config import configure_logging

load_environment()
configure_logging()

# ブラウザのタブ情報
st.set_page_config(page_title="Smart Health Intelligence Platform", layout="wide")

apply_theme()

auth_state = AuthSessionState(st.session_state)
auth_state.initialize()

if st.user.get("is_logged_in", False) and not auth_state.is_authenticated:
    allowed_emails = parse_allowed_emails(st.secrets.get("auth", {}).get("allowed_emails", ""))
    if not is_email_allowed(st.user.email, allowed_emails):
        st.error(t("このアプリは招待制です。"))
        st.button(t("ログアウト"), on_click=st.logout)
        st.stop()

    # st.login()はOAuthプロバイダを経由するリダイレクトを伴い、戻ってきた時点で
    # st.session_stateはリセットされている(ログイン画面での言語切り替えは
    # 引き継げない)。そのため新規User作成時の初期表示言語は、ブラウザの
    # Accept-Language(st.context.locale)から判定する。既存Userの場合は
    # DBに保存済みの本人の選択が常に優先される(get_or_create_user参照)。
    user = get_user_service().get_or_create_user(
        email=st.user.email,
        display_name=st.user.name or st.user.email,
        default_locale=detect_browser_locale(),
    )
    auth_state.login(user.user_id, user.locale)

login_page = st.Page("views/login.py", title="Login", icon=":material/login:")

if not auth_state.is_authenticated:
    pg = st.navigation([login_page], position="top")
else:
    dashboard_page = st.Page(
        "views/dashboard.py",
        title=t("ダッシュボード"),
        icon=":material/dashboard:",
        default=True,
    )
    today_page = st.Page("views/today.py", title=t("今日"), icon=":material/today:")
    insight_page = st.Page("views/insight.py", title=t("AIに質問"), icon=":material/chat:")
    goals_page = st.Page("views/goals.py", title=t("長期目標"), icon=":material/track_changes:")
    csv_import_page = st.Page(
        "views/csv_import.py", title=t("CSVインポート"), icon=":material/upload_file:"
    )
    recipe_page = st.Page("views/recipe.py", title=t("AIレシピ"), icon=":material/restaurant_menu:")
    pg = st.navigation(
        [
            dashboard_page,
            today_page,
            insight_page,
            goals_page,
            recipe_page,
            csv_import_page,
        ],
        position="top",
    )

pg.run()
