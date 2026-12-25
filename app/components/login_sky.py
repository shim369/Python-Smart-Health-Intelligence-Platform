"""ログイン画面の背景。「24時間の帯」を半円に曲げた空を描く。

左の地平線が18時、真上が翌6時、右の地平線が翌18時。`day_band.py`の帯と同じ
時間の並びで、食事・睡眠・運動を時刻の角度に置く。表示するのは見本の1日で、
ユーザーの記録ではない。背景は飾りなので`aria-hidden`にする。

`st.html()`はSVGを取り除くため、HTMLとCSSだけで描く。
"""

from __future__ import annotations

import math

import streamlit as st

_HOURS = 24.0


def hour_to_angle(hours_from_18: float) -> float:
    """18時からの経過時間を、左の地平線を0度とする角度(0〜180)に直す。"""
    return min(max(hours_from_18, 0.0), _HOURS) / _HOURS * 180


# (18時からの経過時間, 文言, CSSクラス)。時刻の早い順に現れる。
_MARKS = (
    (1 + 20 / 60, 'Dinner<span class="hide-narrow"> 19:20</span>', "meal large"),
    (14.0, "Breakfast", "meal"),
    (18 + 15 / 60, "Lunch", "meal"),
    (22.0, "Workout", "workout"),
)
_BEDTIME = 5.5  # 23:30
_WAKE_TIME = 12 + 50 / 60  # 6:50

# 開いたときに光が18時から翌18時まで進む時間(秒)。CSSの.nowと合わせる。
_SWEEP_START = 0.3
_SWEEP_SECONDS = 4.0

# 夜の側に置く星(左からの%, 上からの%, 大きさpx, 瞬きの周期, 開始のずれ)。
_STARS = (
    (5, 17, 2, 4.6, 0.0),
    (9, 31, 3, 6.2, 1.4),
    (14, 12, 2, 5.4, 2.6),
    (17, 25, 2, 7.0, 0.8),
    (22, 16, 3, 5.8, 3.1),
    (26, 9, 2, 4.9, 1.9),
    (31, 14, 2, 6.6, 0.4),
    (35, 6, 3, 5.2, 2.2),
    (39, 13, 2, 7.4, 3.6),
    (43, 8, 2, 6.0, 1.1),
)

_CSS = """
<style>
@property --sleep-end {
    syntax: "<angle>";
    inherits: false;
    initial-value: 0deg;
}
@property --sleep-color {
    syntax: "<color>";
    inherits: true;
    initial-value: #dfe5ff;
}
.login-sky {
    animation: login-breathe 7s ease-in-out 5s infinite;
    --r: min(38vw, 64vh);
    --cy: 86vh;
    --w: 26px;
    position: fixed;
    inset: 0;
    overflow: hidden;
    pointer-events: none;
    background: conic-gradient(
        from 270deg at 50% var(--cy),
        #6b4a7e 0deg, #33366e 36deg, #1d2756 60deg, #2b3b78 84deg,
        #a35d78 102deg, #456c9a 119deg, #3f6a97 160deg, #6d6c9c 180deg,
        #161d3a 180deg
    );
}
.login-sky .ground {
    position: absolute;
    inset: var(--cy) 0 0 0;
    background: #161d3a;
}
.login-sky .dome,
.login-sky .sleep {
    position: absolute;
    left: 50%;
    top: var(--cy);
    border-radius: 50%;
    transform: translate(-50%, -50%);
}
.login-sky .dome {
    width: calc(var(--r) * 2);
    height: calc(var(--r) * 2);
    background: #161d3a;
}
/* 睡眠の弧。帯の角丸の棒と同じ太さで、両端の丸は.capで描く。 */
.login-sky .sleep {
    --sleep-end: var(--to);
    width: calc((var(--r) + 31px) * 2 + var(--w));
    height: calc((var(--r) + 31px) * 2 + var(--w));
    background: conic-gradient(
        from calc(270deg + var(--from)),
        var(--sleep-color) 0deg var(--sleep-end), transparent var(--sleep-end)
    );
    --ring: radial-gradient(
        closest-side,
        transparent calc(100% - var(--w) - 0.5px),
        #000 calc(100% - var(--w))
    );
    -webkit-mask: var(--ring);
    mask: var(--ring);
}
/* .atは中心から見た角度の線。その先端に印や文字を置く。 */
.login-sky .at {
    position: absolute;
    left: 50%;
    top: var(--cy);
    width: 0;
    height: 0;
    transform: rotate(var(--a)) translateX(calc(-1 * (var(--r) + 31px)));
}
.login-sky .dot,
.login-sky .cap {
    position: absolute;
    border-radius: 50%;
    transform: translate(-50%, -50%);
}
.login-sky .cap { width: var(--w); height: var(--w); background: var(--sleep-color); }
.login-sky .meal .dot { width: 14px; height: 14px; background: #f6b45a; }
.login-sky .large .dot { width: 22px; height: 22px; }
.login-sky .workout .dot { width: 24px; height: 34px; border-radius: 5px; background: #ffb3c4; }
.login-sky .label {
    position: absolute;
    white-space: nowrap;
    color: #fff;
    font-size: 16px;
    line-height: 1;
    transform-origin: 0 0;
    transform:
        translateX(var(--out, -24px))
        rotate(calc(-1 * var(--a)))
        translate(var(--dx), var(--dy));
}
.login-sky .sleep-label { --out: -32px; }
/* 動きは3つ。1) 開いたとき、時刻の光が18時から翌18時まで一度だけ進み、通った所に
   記録が現れる。2) その後、睡眠の弧がゆっくり呼吸する。3) 夜の側の星が瞬く。 */
.login-sky .cap, .login-sky .label, .login-sky .dot {
    animation: login-appear 0.6s cubic-bezier(0.2, 0.8, 0.3, 1) both;
    animation-delay: var(--delay);
}
.login-sky .dot { animation-name: login-pop; }
.login-sky .sleep {
    animation: login-sleep var(--duration) linear both;
    animation-delay: var(--delay);
}
.login-sky .now { animation: login-now 4s linear 0.3s both; }
.login-sky .now .light {
    position: absolute;
    width: 12px;
    height: 12px;
    border-radius: 50%;
    background: #fff;
    box-shadow: 0 0 18px 7px rgb(255 226 176 / 65%);
    transform: translate(-50%, -50%);
}
.login-sky .star {
    position: absolute;
    width: var(--size);
    height: var(--size);
    border-radius: 50%;
    background: #fff;
    animation: login-twinkle var(--cycle) ease-in-out var(--delay) infinite;
    opacity: 0.75;
}
@keyframes login-appear { from { opacity: 0; } }
@keyframes login-pop { from { opacity: 0; scale: 0.2; } 60% { scale: 1.25; } }
@keyframes login-sleep { from { --sleep-end: 0deg; } }
@keyframes login-now {
    from { transform: rotate(0deg) translateX(calc(-1 * (var(--r) + 31px))); opacity: 0; }
    6%, 92% { opacity: 1; }
    to { transform: rotate(180deg) translateX(calc(-1 * (var(--r) + 31px))); opacity: 0; }
}
@keyframes login-breathe { 50% { --sleep-color: #aebcf5; } }
@keyframes login-twinkle { 50% { opacity: 0.2; } }

/* ---- 手前の文字 ---- */
[data-testid="stHeader"] { background: transparent; }
.st-key-login-brand { position: fixed; top: 22px; left: 40px; width: auto; z-index: 1; }
.st-key-login-brand p { font-weight: 700; font-size: 17px; }
.st-key-login-panel {
    position: fixed;
    left: 50%;
    bottom: 21vh;
    transform: translateX(-50%);
    width: min(620px, 62vw, 92vh);
    z-index: 1;
    gap: 14px;
}
.st-key-login-panel h1 {
    font-size: clamp(30px, min(3.7vw, 6vh), 54px) !important;
    line-height: 1.18;
    letter-spacing: -0.01em;
    text-wrap: balance;
    padding: 0 0 16px;
}
.st-key-login-panel [data-testid="stMarkdownContainer"] p { text-wrap: balance; font-size: 17px; }
.st-key-login-panel [data-testid="stCaptionContainer"] p { font-size: 14px; }
.st-key-login-panel [data-testid="stBaseButton-primary"] { padding: 12px 34px; margin-top: 8px; }

/* 縦長の画面では半円の内側に文字が入らないため、空を上、文字を地面に置く。 */
@media (max-width: 760px), (max-aspect-ratio: 1/1) {
    .login-sky { --r: min(24vw, 28vh); --cy: 45vh; --w: 16px; }
    .login-sky .label { font-size: 13px; }
    .login-sky .hide-narrow { display: none; }
    .login-sky .workout .dot { width: 18px; height: 26px; }
    .st-key-login-brand { left: 20px; top: 18px; }
    .st-key-login-brand p { font-size: 14px; }
    .st-key-login-panel {
        bottom: auto;
        top: 52vh;
        width: min(520px, calc(100vw - 40px));
        gap: 12px;
    }
    .st-key-login-panel h1 { font-size: clamp(28px, 8vw, 44px) !important; }
}
/* 横向きのスマホなど、高さが足りない画面では間隔を詰める。 */
@media (max-height: 520px) and (min-aspect-ratio: 1/1) {
    .login-sky { --r: min(38vw, 72vh); --cy: 94vh; }
    .login-sky .sleep-label { display: none; }
    .st-key-login-panel { bottom: 8vh; gap: 4px; }
    .st-key-login-panel [data-testid="stBaseButton-primary"] { padding: 8px 28px; margin-top: 0; }
    .st-key-login-panel h1 { font-size: 26px !important; }
}
@media (prefers-reduced-motion: reduce) {
    .login-sky, .login-sky * { animation: none !important; }
    .login-sky .now { display: none; }
}
</style>
"""


def _label_shift(angle: float) -> str:
    """文字の箱が弧の外側に接するように、角度に応じてずらす量を返す。"""
    radians = math.radians(angle)
    x = -50 - 50 * math.cos(radians)
    y = -50 - 50 * math.sin(radians)
    return f"--dx:{x:.1f}%;--dy:{y:.1f}%"


def sweep_delay(angle: float) -> float:
    """光がその角度を通る時刻(秒)。記録はこの瞬間に現れる。"""
    return _SWEEP_START + angle / 180 * _SWEEP_SECONDS


def build_login_sky() -> str:
    """背景のHTMLを組み立てる。"""
    parts = ['<div class="login-sky" aria-hidden="true"><div class="ground"></div>']
    parts.extend(
        f'<div class="star" style="left:{left}%;top:{top}%;--size:{size}px;'
        f'--cycle:{cycle}s;--delay:{delay}s"></div>'
        for left, top, size, cycle, delay in _STARS
    )
    start, end = hour_to_angle(_BEDTIME), hour_to_angle(_WAKE_TIME)
    parts.append(
        f'<div class="sleep" style="--from:{start:.2f}deg;--to:{end - start:.2f}deg;'
        f"--delay:{sweep_delay(start):.2f}s;"
        f'--duration:{sweep_delay(end) - sweep_delay(start):.2f}s"></div>'
    )
    parts.extend(
        f'<div class="at" style="--a:{angle:.2f}deg;--delay:{sweep_delay(angle):.2f}s">'
        '<div class="cap"></div></div>'
        for angle in (start, end)
    )
    middle = (start + end) / 2
    parts.append(
        f'<div class="at" style="--a:{middle:.2f}deg;{_label_shift(middle)};'
        f'--delay:{sweep_delay(middle):.2f}s">'
        '<div class="label sleep-label">Sleep 7 h 20 min</div></div>'
    )
    for hours, text, css_class in _MARKS:
        angle = hour_to_angle(hours)
        parts.append(
            f'<div class="at {css_class}" style="--a:{angle:.2f}deg;'
            f'{_label_shift(angle)};--delay:{sweep_delay(angle):.2f}s">'
            f'<div class="dot"></div><div class="label">{text}</div></div>'
        )
    parts.append('<div class="at now"><div class="light"></div></div>')
    parts.append('<div class="dome"></div></div>')
    return "".join(parts)


def render_login_sky() -> None:
    """背景と、ログイン画面だけで使うCSSを出力する。"""
    st.markdown(_CSS, unsafe_allow_html=True)
    st.html(build_login_sky())
