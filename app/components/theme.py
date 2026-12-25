"""全ページ共通の見た目(「夜から朝へ」の配色)。

配色とフォントの基本は`.streamlit/config.toml`で決め、テーマでは表せない部分
(夜色のページ背景、明るい面、上部メニューなど)だけをここのCSSで補う。

CSSはStreamlitが出力するHTMLの`data-testid`と、`key`から作られる`st-key-*`
クラスに依存する。どちらもStreamlitの更新で変わりうるため、更新したときは
全ページの表示を確認すること(Streamlit 1.69.0で確認)。依存先は次のとおり。

- ページの枠: stApp / stHeader / stMainBlockContainer / stBottom
- 上部メニュー: stTopNavLink(スマホ幅ではstSidebarに切り替わる)
- 明るい面: stExpander / stForm / stAlert / stDialog / stPopoverBody / st-key-*
- 部品: stBaseButton-* / stTab / stMultiSelect など

見た目だけを変えるため、CSSが効かなくなっても機能には影響しない。
"""

from __future__ import annotations

import streamlit as st

_CSS = """
<style>
:root {
    --night: #161d3a;
    --moon: #eef1fb;
    --lamp: #f6b45a;
}

/* 文字色は「今いる面」の変数から取る。夜の背景では明るい文字、明るい面では
   濃い文字になる。入れ子になっても、いちばん内側の面の値が使われる。 */
[data-testid="stApp"] {
    --fg: #e9ecf7;
    --fg-muted: #aeb6d6;
    --line: #7f89b3;
    --mark: #f6b45a;
    background: var(--night);
}
[data-testid="stExpander"],
[data-testid="stForm"],
[data-testid="stAlert"],
[data-testid="stDialog"] [role="dialog"],
[data-testid="stPopoverBody"],
[data-testid="stSidebar"],
[class*="st-key-panel-"],
[class*="st-key-workout-entry-"],
[class*="st-key-recipe-card-"],
[class*="st-key-dashboard-chart-"],
[class*="st-key-insight-card-"] {
    --fg: #161d3a;
    --fg-muted: #4d5678;
    --line: #7f89b3;
    /* 灯りの色は明るい面では薄すぎるため、選択中の印は濃紺にする。 */
    --mark: #161d3a;
    color: var(--fg);
}

/* ---- ページの枠 ---- */
[data-testid="stMainBlockContainer"] {
    max-width: calc(1312px + 128px);
    padding: 5rem 64px 4rem;
}
[data-testid="stHeader"] {
    background: var(--night);
}
[data-testid="stBottom"] > div {
    background: var(--night);
}
[data-testid="stBottomBlockContainer"] {
    max-width: calc(1312px + 128px);
    padding-left: 64px;
    padding-right: 64px;
}
@media (max-width: 640px) {
    [data-testid="stMainBlockContainer"] {
        padding: 4.5rem 16px 3rem;
    }
    [data-testid="stBottomBlockContainer"] {
        padding-left: 16px;
        padding-right: 16px;
    }
}

/* ---- 文字 ---- */
h1, h2, h3, h4,
[data-testid="stMarkdownContainer"],
[data-testid="stText"] span,
[data-testid="stWidgetLabel"],
[data-testid="stSpinner"] {
    color: var(--fg) !important;
}
h1 {
    font-size: clamp(22px, 4vw, 32px) !important;
}
h2 {
    font-size: clamp(20px, 3.5vw, 28px) !important;
}
.st-key-dashboard-summary h3 {
    font-size: 20px !important;
}
[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] [data-testid="stMarkdownContainer"] {
    color: var(--fg-muted) !important;
    opacity: 1;
}
[data-testid="stMarkdownContainer"] a {
    color: var(--fg) !important;
    text-decoration: underline;
}
[data-testid="stPageLink-NavLink"] {
    padding: 0;
}
[data-testid="stPageLink-NavLink"] p {
    text-decoration: underline;
}
hr {
    border-color: var(--line) !important;
    opacity: 0.5;
}

/* ---- 明るい面 ---- */
[class*="st-key-panel-"],
[class*="st-key-workout-entry-"],
[class*="st-key-recipe-card-"],
[class*="st-key-dashboard-chart-"],
[class*="st-key-insight-card-"],
[data-testid="stForm"],
[data-testid="stExpander"] details {
    background: var(--moon);
    border-radius: 16px;
}
[class*="st-key-panel-"] {
    padding: 24px;
}
[data-testid="stExpander"] details {
    overflow: hidden;
}
[data-testid="stDialog"],
[data-testid="stDialog"] div:has([role="dialog"]),
[data-testid="stDialog"] [role="dialog"],
[data-testid="stPopoverBody"] {
    box-shadow: none !important;
}
[data-testid="stPopoverBody"] {
    border: 1px solid var(--line) !important;
}
[data-testid="stAlert"] {
    background: var(--moon);
    border-radius: 12px;
}
@media (max-width: 640px) {
    [class*="st-key-panel-"] {
        padding: 16px;
    }
}

/* ---- 上部メニュー ---- */
[data-testid="stTopNavLink"],
[data-testid="stTopNavLink"]:hover {
    background: transparent !important;
    border-radius: 0;
    border-bottom: 2px solid transparent;
}
[data-testid="stTopNavLink"] * {
    color: #aeb6d6 !important;
}
[data-testid="stTopNavLink"]:hover * {
    color: #ffffff !important;
}
[data-testid="stTopNavLink"][aria-current="page"] {
    border-bottom-color: var(--lamp);
}
[data-testid="stTopNavLink"][aria-current="page"] * {
    color: #ffffff !important;
    font-weight: 700;
}
[data-testid="stHeader"] button,
[data-testid="stHeader"] [data-testid="stIconMaterial"] {
    color: #e9ecf7;
}

/* ---- ボタン ----
   文字の色は種類ごとに指定する。`button p`へ一括で色を付けると、
   選択していないタブの文字まで変わってしまう。 */
[data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-primaryFormSubmit"] {
    background: var(--lamp) !important;
    border: 1px solid var(--lamp) !important;
    border-radius: 999px;
}
[data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-primary"] [data-testid="stMarkdownContainer"],
[data-testid="stBaseButton-primaryFormSubmit"],
[data-testid="stBaseButton-primaryFormSubmit"] [data-testid="stMarkdownContainer"] {
    color: #161d3a !important;
    font-weight: 700;
}
[data-testid="stBaseButton-primary"] p,
[data-testid="stBaseButton-primaryFormSubmit"] p {
    font-weight: 700;
}
[data-testid="stBaseButton-primary"]:hover,
[data-testid="stBaseButton-primaryFormSubmit"]:hover {
    background: #ffc676 !important;
}
[data-testid="stBaseButton-secondary"],
[data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stPopoverButton"] {
    background: transparent !important;
    border: 1px solid var(--line) !important;
    border-radius: 999px;
    color: var(--fg) !important;
}
[data-testid="stBaseButton-secondary"]:hover,
[data-testid="stBaseButton-secondaryFormSubmit"]:hover,
[data-testid="stPopoverButton"]:hover {
    border-color: var(--mark) !important;
}

/* ---- タブ ---- */
[data-testid="stTab"] [data-testid="stMarkdownContainer"] {
    color: var(--fg-muted) !important;
}
[data-testid="stTab"][aria-selected="true"] [data-testid="stMarkdownContainer"] {
    color: var(--fg) !important;
    font-weight: 700;
}
[data-testid="stTab"] .react-aria-SelectionIndicator {
    background: var(--mark) !important;
}

/* ---- 選択中の印 ----
   Streamlitは主要色(灯り)の上に白い文字や印を置くため、読める色に直す。 */
[data-testid="stMultiSelect"] [data-tag] {
    color: #161d3a !important;
}
[data-testid="stMultiSelect"] [data-tag] * {
    color: #161d3a !important;
}
[data-testid="stCheckbox"] label[data-selected="true"] > div:has(> svg),
[data-testid="stRadioOption"][data-selected="true"] > div > div:not([data-testid]) {
    background-color: var(--mark) !important;
    border-color: var(--mark) !important;
}

/* ---- 今日: 左にフォーム、右に一覧 ---- 幅が狭いときは縦に並べる。 */
@media (max-width: 1023px) {
    [class*="st-key-record-"] > [data-testid="stLayoutWrapper"]
        > [data-testid="stHorizontalBlock"] {
        flex-direction: column;
    }
    [class*="st-key-record-"] > [data-testid="stLayoutWrapper"]
        > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        flex: 1 1 auto;
        min-width: 100%;
        width: 100%;
    }
}

/* ログイン画面の飾り画像。全画面表示のボタンが上にはみ出し、すぐ上の
   Loginボタンのクリックを奪うため出さない。 */
.st-key-login-hero [data-testid="stElementToolbar"] { display: none; }

/* ---- キーボード操作の枠 ---- */
[data-testid="stTextInputRootElement"]:focus-within,
[data-testid="stNumberInputContainer"]:focus-within,
[data-testid="stTextAreaRootElement"]:focus-within,
[data-testid="stDateInputField"]:focus-within,
[data-testid="stTimeInputTimeDisplay"]:focus-within,
[data-testid="stSelectbox"] [role="group"]:focus-within,
[data-testid="stMultiSelect"] [role="group"]:focus-within {
    border-color: var(--mark) !important;
}
button:focus-visible,
a:focus-visible,
summary:focus-visible,
[role="tab"]:focus-visible {
    outline: 2px solid var(--mark) !important;
    outline-offset: 2px;
}

/* ---- 文章や日付の見出し ---- 右上の「設定」と重ならないようにする。 */
.st-key-page-headline {
    padding-right: 140px;
}
@media (max-width: 640px) {
    .st-key-page-headline {
        padding-right: 0;
        padding-top: 3rem;
    }
}

/* ---- 各ページの右上の「設定」 ----
   見出しと同じ高さに重ねる。帯状の余白が見出しの操作を妨げないようにする。 */
.st-key-page-settings {
    margin-bottom: -4rem;
    position: relative;
    top: 1.25rem;
    z-index: 1;
    pointer-events: none;
}
.st-key-page-settings button {
    pointer-events: auto;
}
.st-key-page-settings [data-testid="stMarkdownContainer"] {
    flex-shrink: 0;
    min-width: max-content;
}
.st-key-page-settings [data-testid="stMarkdownContainer"] p {
    overflow: visible;
}
</style>
"""


def apply_theme() -> None:
    """共通のCSSを適用する。ルーターが全ページの描画前に1回だけ呼ぶ。"""
    st.markdown(_CSS, unsafe_allow_html=True)
