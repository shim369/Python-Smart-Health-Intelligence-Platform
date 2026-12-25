"""ログイン画面の背景(login_sky.py)のテスト。"""

from __future__ import annotations

import pytest
from components.login_sky import build_login_sky, hour_to_angle, sweep_delay


@pytest.mark.parametrize(
    ("hours", "angle"),
    [(0, 0), (6, 45), (12, 90), (24, 180), (-1, 0), (30, 180)],
)
def test_hour_to_angle_maps_a_day_onto_the_half_circle(hours: float, angle: float) -> None:
    assert hour_to_angle(hours) == pytest.approx(angle)


def test_sky_is_hidden_from_screen_readers_and_has_no_svg() -> None:
    html = build_login_sky()
    assert 'aria-hidden="true"' in html
    assert "<svg" not in html  # st.html()がSVGを取り除くため


def test_sleep_label_matches_the_drawn_arc() -> None:
    html = build_login_sky()
    assert "Sleep 7 h 20 min" in html
    assert f"--to:{(7 + 20 / 60) / 24 * 180:.2f}deg" in html


def test_marks_appear_in_time_order_when_the_light_passes() -> None:
    delays = [sweep_delay(hour_to_angle(h)) for h in (0, 5.5, 14, 24)]
    assert delays == sorted(delays)
    assert delays[0] == pytest.approx(0.3)
    assert delays[-1] == pytest.approx(4.3)
