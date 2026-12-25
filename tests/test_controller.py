from types import SimpleNamespace

import numpy as np
import pytest

from config import Settings
from controller import CursorController

SCREEN = (1920, 1080)
FPS = 30


class Desk:
    """利用者とマウスの代わり。視線・頭の角度を時刻の関数で与えて、カーソルの動きを記録する。"""

    def __init__(self, gaze, pitch=lambda t: 0, yaw=lambda t: 0, closed=lambda t: False,
                 face=lambda t: True, hand=lambda t: None, noise=0.0, seed=0):
        self.__dict__.update(gaze=gaze, pitch=pitch, yaw=yaw, closed=closed, face=face, hand=hand, noise=noise)
        self.rng = np.random.default_rng(seed)
        self.control = CursorController(Settings(), SCREEN)
        self.cursor = (100, 100)
        self.frame = 0
        self.log, self.clicks, self.moves = [], [], []

    def run(self, until):
        while self.frame / FPS < until:
            t = self.frame / FPS
            self.frame += 1
            self.cursor = self.hand(t) or self.cursor
            face = gaze = None
            if self.face(t):
                wobble = self.rng.normal(0, 0.1, 2) if self.noise else (0, 0)
                face = SimpleNamespace(pitch=self.pitch(t) + wobble[0], yaw=self.yaw(t) + wobble[1])
                gaze = tuple(np.array(self.gaze(t)) + self.rng.normal(0, self.noise or 1e-9, 2))
            action = self.control.update(t, face, gaze, self.closed(t), self.cursor)
            if action.move:
                self.cursor = action.move
                self.moves.append(t)
                self.control.note_position(self.cursor)
            if action.click:
                self.clicks.append((t, self.cursor))
            self.log.append((t, self.cursor, action.mode))
        return self

    def at(self, t):
        return np.array(min(self.log, key=lambda e: abs(e[0] - t))[1])

    def spread(self, start, end):
        points = np.array([p for t, p, _ in self.log if start <= t <= end])
        return np.ptp(points, axis=0).max()


def nod(start, depth=12, duration=0.5):
    return lambda t: depth * np.sin(np.pi * (t - start) / duration) ** 2 if start <= t <= start + duration else 0.0


def between(a, b):
    return lambda t: a <= t < b


def test_cursor_goes_to_where_the_user_looks():
    desk = Desk(lambda t: (400, 300) if t < 2 else (1500, 800)).run(4)
    assert np.abs(desk.at(1.9) - (400, 300)).max() < 25
    assert np.abs(desk.at(2.6) - (1500, 800)).max() < 60
    assert np.abs(desk.at(3.9) - (1500, 800)).max() < 40


@pytest.mark.parametrize("seed", range(5))
def test_cursor_rests_while_the_gaze_estimate_trembles(seed):
    desk = Desk(lambda t: (900, 500), noise=25, seed=seed).run(6)
    assert desk.spread(2, 6) <= 12


def test_turning_the_head_slowly_nudges_the_cursor():
    desk = Desk(lambda t: (900, 500), yaw=lambda t: np.interp(t, [2, 3], [0, 3]),
                pitch=lambda t: np.interp(t, [4, 5], [0, -2])).run(7)
    step = Settings().head_gain * SCREEN[0]
    assert desk.at(3.9) - desk.at(1.9) == pytest.approx([3 * step, 0], abs=5)
    assert desk.at(6.9) - desk.at(3.9) == pytest.approx([0, -2 * step], abs=5)


def test_turning_the_head_does_not_make_the_cursor_jump_even_if_the_estimate_drifts():
    # 顔だけを動かしても、視線の推定は 1 度あたり最大 95 px ほど引きずられる
    turn = lambda t: np.interp(t, [2, 3.5], [0, 4])
    desk = Desk(lambda t: (700 + 95 * turn(t), 500), yaw=turn, noise=8).run(6)
    assert desk.at(5.9)[0] - desk.at(1.9)[0] == pytest.approx(4 * Settings().head_gain * SCREEN[0], abs=12)


def test_a_glance_with_the_head_following_still_moves_the_cursor():
    desk = Desk(lambda t: (600, 500) if t < 3 else (1000, 500), yaw=lambda t: np.interp(t, [3.05, 3.4], [0, 3])).run(5)
    assert np.abs(desk.at(4.9) - (1000, 500)).max() < 60


@pytest.mark.parametrize("depth, duration", [(8, 0.6), (12, 0.5), (20, 0.4)])
def test_nod_clicks_once_where_the_cursor_was_before_the_nod(depth, duration):
    # うなずくと視線の推定も下へ流れる
    desk = Desk(lambda t: (900, 500 + 20 * nod(3, depth, duration)(t)), pitch=nod(3, depth, duration), noise=8).run(5)
    assert len(desk.clicks) == 1
    assert np.abs(np.array(desk.clicks[0][1]) - desk.at(2.9)).max() <= 5
    assert np.abs(desk.at(4.9) - desk.at(2.9)).max() <= 12


def test_nod_with_closed_eyes_still_clicks():
    desk = Desk(lambda t: (900, 500), pitch=nod(3), closed=between(3.05, 3.4)).run(5)
    assert len(desk.clicks) == 1


def test_cursor_stops_during_a_blink():
    desk = Desk(lambda t: (900, 500) if not 3 <= t < 3.3 else (900, 1000), closed=between(3, 3.3)).run(5)
    assert desk.spread(2, 5) <= 5


@pytest.mark.parametrize("start", [3.15, 3.2, 3.25, 3.3])
def test_a_blink_on_the_way_to_a_new_spot_does_not_leave_the_cursor_short_of_it(start):
    # 目を開いた直後は、開ききるまで推定が大きくずれている
    def gaze(t):
        opened = t - start - 0.2
        return (400, 500) if t < 3 else (1400 - 300 * max(0, 1 - opened / 0.25), 500) if opened > 0 else (1400, 500)
    desk = Desk(gaze, closed=between(start, start + 0.2)).run(5)
    assert abs(desk.at(4.5)[0] - 1400) < 60


@pytest.mark.parametrize("fps", [12, 30])
def test_half_closed_eyes_around_a_blink_do_not_drag_the_cursor(fps, monkeypatch):
    # 閉じかけ・開きかけの間は、まばたきと判定されないまま視線の推定が大きく下へずれる
    monkeypatch.setattr("tests.test_controller.FPS", fps)
    desk = Desk(lambda t: (900, 1050) if 2.92 <= t < 3.3 else (900, 300), closed=between(3, 3.22)).run(5)
    assert desk.spread(2, 5) <= 5


def test_cursor_stops_while_the_face_is_missing_and_recovers():
    desk = Desk(lambda t: (400, 300) if t < 3 else (1500, 800), face=lambda t: not 3 <= t < 4).run(6)
    assert desk.spread(2.5, 3.95) <= 3
    assert np.abs(desk.at(5) - (1500, 800)).max() < 60


def test_losing_the_face_mid_nod_does_not_click():
    desk = Desk(lambda t: (900, 500), pitch=nod(3, 15, 0.7), face=lambda t: not 3.2 <= t < 3.6).run(5)
    assert desk.clicks == []


def test_the_real_mouse_wins():
    hand = lambda t: (300 + int(100 * (t - 3)), 900) if 3 <= t < 3.5 else None
    desk = Desk(lambda t: (900, 500), pitch=nod(3.8), hand=hand, noise=8).run(7)
    left_at = desk.at(3.49)
    assert not [t for t in desk.moves if 3 <= t < 4.4]
    assert desk.clicks == []
    assert np.abs(desk.at(6.9) - left_at).max() <= 12


def test_looking_elsewhere_after_using_the_real_mouse_takes_over_again():
    desk = Desk(lambda t: (900, 500) if t < 6 else (1600, 200), hand=lambda t: (300, 900) if 3 <= t < 3.1 else None).run(8)
    assert np.abs(desk.at(7.9) - (1600, 200)).max() < 40


def test_pause_stops_everything_until_resumed():
    desk = Desk(lambda t: (400, 300) if t < 2 else (1500, 800), pitch=nod(3)).run(1.9)
    desk.control.toggle_pause()
    assert desk.control.paused
    before = desk.cursor
    desk.run(5)
    assert desk.cursor == before and desk.clicks == []
    desk.control.toggle_pause()
    desk.run(6.5)
    assert np.abs(desk.at(6.4) - (1500, 800)).max() < 40


def test_cursor_stays_on_screen_and_comes_back_without_delay():
    desk = Desk(lambda t: (1900, 500), yaw=lambda t: np.interp(t, [2, 4, 5, 6], [0, 20, 20, 17])).run(7)
    xs = [p[0] for _, p, _ in desk.log]
    assert max(xs) == SCREEN[0] - 1
    assert desk.at(6.9)[0] == pytest.approx(SCREEN[0] - 1 - 3 * Settings().head_gain * SCREEN[0], abs=8)


def test_looking_down_at_the_keyboard_does_not_click():
    look = lambda t: np.interp(t, [3, 3.3, 5, 5.3], [0, 25, 25, 0])
    desk = Desk(lambda t: (900, 500), pitch=look).run(7)
    assert desk.clicks == []


def test_nodding_with_closed_eyes_before_any_gaze_was_seen_does_not_crash():
    desk = Desk(lambda t: (900, 500), pitch=nod(0.6), closed=lambda t: t < 1.5).run(4)
    assert [position for _, position in desk.clicks] == [(100, 100)]
    assert np.abs(desk.at(3.9) - (900, 500)).max() < 25


@pytest.mark.parametrize("start", [4.40, 4.44, 4.48, 4.52, 4.56])
def test_nodding_right_after_using_the_real_mouse_clicks_where_the_mouse_was_left(start):
    hand = lambda t: (300 + int(100 * (t - 3)), 900) if 3 <= t < 3.5 else None
    desk = Desk(lambda t: (900, 500), pitch=nod(start, 16), hand=hand).run(6)
    assert len(desk.clicks) == 1
    assert np.abs(np.array(desk.clicks[0][1]) - desk.at(3.5)).max() <= 5


def test_nodding_right_after_a_pause_clicks_where_the_mouse_was_left():
    desk = Desk(lambda t: (900, 500), pitch=nod(4.3), closed=lambda t: 4 <= t < 5,
                hand=lambda t: (300, 200) if 3 <= t < 3.1 else None).run(2)
    desk.control.toggle_pause()
    desk.run(4)
    desk.control.toggle_pause()
    desk.run(5.5)
    assert [position for _, position in desk.clicks] == [(300, 200)]


CENTER = (960, 540)


def test_reset_puts_the_cursor_in_the_center_and_it_stays_there():
    # カーソルを中央に戻すと、利用者の目も中央へ移る。推定には 3 cm ほどのずれがある
    desk = Desk(lambda t: (300, 200) if t < 3.3 else (1110, 600), noise=8).run(3)
    desk.control.reset_position()
    desk.run(6)
    assert tuple(desk.at(3)) == CENTER
    assert np.abs(desk.at(5.9) - CENTER).max() <= 12


def test_after_a_reset_gaze_head_and_nod_work_as_before():
    desk = Desk(lambda t: (300, 200) if t < 3.3 else (960, 540) if t < 8 else (1600, 300), pitch=nod(6.5),
                yaw=lambda t: np.interp(t, [5, 6], [0, 2])).run(3)
    desk.control.reset_position()
    desk.run(10)
    nudged = np.array(CENTER) + (2 * Settings().head_gain * SCREEN[0], 0)
    assert desk.at(6.4) == pytest.approx(nudged, abs=5)
    assert len(desk.clicks) == 1 and desk.clicks[0][1] == pytest.approx(nudged, abs=5)
    assert np.abs(desk.at(9.9) - (1600, 300)).max() < 40


def test_reset_works_while_paused_and_stays_paused():
    desk = Desk(lambda t: (300, 200)).run(3)
    desk.control.toggle_pause()
    desk.control.reset_position()
    desk.run(5)
    assert desk.cursor == CENTER and desk.control.paused


def test_reset_works_without_a_face():
    desk = Desk(lambda t: (300, 200), face=lambda t: t < 2.5).run(3)
    desk.control.reset_position()
    desk.run(5)
    assert desk.cursor == CENTER


def test_reset_works_right_after_using_the_real_mouse():
    desk = Desk(lambda t: (300, 200), hand=lambda t: (1500, 900) if 2.8 <= t < 2.95 else None).run(3)
    desk.control.reset_position()
    desk.run(5)
    assert tuple(desk.at(3)) == CENTER and np.abs(desk.at(4.9) - CENTER).max() <= 5


def test_reset_during_a_nod_does_not_click():
    desk = Desk(lambda t: (300, 200), pitch=nod(2.9)).run(3.1)
    desk.control.reset_position()
    desk.run(5)
    assert desk.clicks == [] and np.abs(desk.at(4.9) - CENTER).max() <= 5


def head_turn(level):
    desk = Desk(lambda t: (900, 500), yaw=lambda t: 4 * min(1.0, max(0.0, t - 2)))
    if level:
        desk.control.set_speed(level)
    return desk.run(5)


def test_speed_changes_how_far_a_head_turn_moves_the_cursor():
    moved = {level: head_turn(level).at(4.5)[0] - 900 for level in (None, 1, 3, 5, 7, 9)}
    assert moved[5] == moved[None]
    assert 0 < moved[1] < moved[3] < moved[5] < moved[7] < moved[9]
    assert moved[1] < moved[5] / 2.5 and moved[9] > moved[5] * 2.5


def test_speed_changes_how_quickly_the_cursor_reaches_the_gaze():
    def arrival(level):
        desk = Desk(lambda t: (400, 300) if t < 2 else (1500, 800))
        desk.control.set_speed(level)
        return min(t for t, p, _ in desk.run(6).log if t > 2 and np.abs(np.array(p) - (1500, 800)).max() < 40)
    assert arrival(1) > arrival(3) > arrival(5) >= arrival(9)
    assert arrival(1) - arrival(5) > 0.3


def test_changing_the_speed_does_not_move_the_cursor():
    desk = Desk(lambda t: (900, 500), yaw=lambda t: 4 * min(1.0, max(0.0, t - 2))).run(5)
    before = desk.at(5)
    desk.control.set_speed(9)
    desk.run(6)
    assert np.abs(desk.at(6) - before).max() <= 2


@pytest.mark.parametrize("level", [1, 9])
def test_a_light_nod_clicks_in_place_at_any_speed(level):
    desk = Desk(lambda t: (900, 500), pitch=nod(4, 5.5, 0.7), noise=8)
    desk.control.set_speed(level)
    desk.run(6)
    assert len(desk.clicks) == 1
    assert np.abs(np.array(desk.clicks[0][1]) - (900, 500)).max() < 45
