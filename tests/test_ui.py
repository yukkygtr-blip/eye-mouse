"""窓を開かずに、キー操作の意味だけを確かめる。"""
import csv
import itertools
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import language
import ui
from tests.test_gaze import POINTS, SCREEN, look_at
from gaze import GazeModel
from recorder import Recorder
from tracker import FaceSample


@pytest.fixture
def keys(monkeypatch):
    """cv2 の窓の代わり。リストに入れた順にキーが押される。"""
    pressed = []
    for name in ("namedWindow", "moveWindow", "resizeWindow", "setWindowProperty", "setMouseCallback", "imshow", "destroyWindow"):
        monkeypatch.setattr(cv2, name, lambda *a: None)
    monkeypatch.setattr(cv2, "getWindowProperty", lambda *a: 1.0)
    monkeypatch.setattr(ui, "screen_width_cm", lambda: 34.0)

    def wait(ms):
        key = pressed.pop(0) if pressed else -1
        return ord(key) if isinstance(key, str) else key

    monkeypatch.setattr(cv2, "waitKey", lambda ms: wait(ms) & 0xFF)
    monkeypatch.setattr(cv2, "waitKeyEx", wait)
    return pressed


@pytest.mark.parametrize("key, meaning", [("l", "language"), ("L", "language"), ("c", "calibrate"), ("m", "accuracy"), ("M", "accuracy"), ("q", "quit"), ("x", ""),
                                          ("1", "1"), ("9", "9"), ("0", "")])
def test_keys_of_the_preview(keys, key, meaning):
    keys.append(key)
    assert ui.Preview((1920, 1080)).show(np.zeros((72, 128, 3), np.uint8), None, "gaze", False, 0.0, 5) == meaning


def test_language_can_be_switched_before_the_first_calibration(keys):
    class Camera:
        def read(self): return np.zeros((72, 128, 3), np.uint8)

    class Tracker:
        def process(self, frame, t): return None

    keys += ["l", "\x1b"]
    assert ui.calibrate(Camera(), Tracker(), (1280, 720)) is None
    assert language.text("clicked") == "Clicked"


def test_a_hidden_preview_opens_no_window_reacts_to_no_key_and_does_not_quit(keys, monkeypatch):
    windows = set()
    monkeypatch.setattr(cv2, "namedWindow", lambda name, *a: windows.add(name))
    monkeypatch.setattr(cv2, "destroyWindow", windows.discard)
    monkeypatch.setattr(cv2, "getWindowProperty", lambda name, *a: 1.0 if name in windows else -1.0)
    preview = ui.Preview((1920, 1080))
    show = lambda: preview.show(np.zeros((72, 128, 3), np.uint8), None, "gaze", False, 0.0, 5)
    assert show() == "" and windows
    preview.toggle()
    assert show() == "" and show() == "" and not windows
    preview.toggle()
    assert show() == "" and windows
    keys.append("q")
    assert show() == "quit"


@pytest.fixture
def windows(monkeypatch, keys):
    """Windows 版の cv2 と同じく、もうない窓を閉じようとするとエラーになる。"""
    opened = set()

    def destroy(name):
        if name not in opened:
            raise cv2.error(f"NULL window: '{name}'")
        opened.discard(name)

    monkeypatch.setattr(ui, "MAC", False)    # Mac で実行しても、× のある Windows の窓として確かめる
    monkeypatch.setattr(cv2, "namedWindow", lambda name, *a: opened.add(name))
    monkeypatch.setattr(cv2, "destroyWindow", destroy)
    monkeypatch.setattr(cv2, "getWindowProperty", lambda name, *a: 1.0 if name in opened else 0.0)
    return opened


def test_closing_the_preview_with_its_x_button_quits_without_an_error(windows):
    preview = ui.Preview((1920, 1080))
    show = lambda: preview.show(np.zeros((72, 128, 3), np.uint8), None, "gaze", False, 0.0, 5)
    assert show() == ""
    windows.clear()             # 利用者が × を押した
    assert show() == "quit"
    preview.close()


def test_closing_the_calibration_with_its_x_button_cancels_without_an_error(windows):
    class Camera:
        count = 0
        def read(self):
            self.count += 1
            if self.count == 3:
                windows.clear()
            return np.zeros((72, 128, 3), np.uint8)

    class Tracker:
        def process(self, frame, t): return None

    assert ui.calibrate(Camera(), Tracker(), (1280, 720)) is None


def test_the_dots_are_measured_where_they_really_appear(keys, monkeypatch):
    """切り欠きのある Mac では、全画面の窓が画面の上端より少し下に出る。"""
    monkeypatch.setattr(ui, "window_area", lambda title, screen: (0, 37, 1512, 945))
    window = ui._CalibrationScreen(None, None, (1512, 982))
    window.fit()
    assert window.canvas().shape[:2] == (945, 1512)
    dots = window.points()
    assert dots[0] == pytest.approx((0.08 * 1512, 0.08 * 945))
    assert window.on_screen(dots[0]) == pytest.approx((0.08 * 1512, 37 + 0.08 * 945))


@pytest.mark.parametrize("area", [(400, 300, 200, 100), (0, 600, 1512, 945), (-900, 37, 1512, 945)])
def test_a_window_that_is_still_moving_into_place_is_not_used_for_the_layout(keys, monkeypatch, area):
    monkeypatch.setattr(ui, "window_area", lambda title, screen: area)
    window = ui._CalibrationScreen(None, None, (1512, 982))
    window.fit()
    assert (window.left, window.top, window.width, window.height) == (0, 0, 1512, 982)


def test_the_layout_is_checked_again_before_every_dot(keys, monkeypatch):
    """全画面へ切り替わっている途中で始めても、あとの点は正しい位置で計測する。"""
    areas = [(0, 600, 1512, 945)] * 2 + [(0, 37, 1512, 945)] * 50
    fitted = []
    monkeypatch.setattr(ui, "window_area", lambda title, screen: areas.pop(0))
    monkeypatch.setattr(ui.GazeModel, "fit", lambda points, *rest: fitted.extend(points))
    window = ui._CalibrationScreen(None, None, (1512, 982))
    monkeypatch.setattr(window, "introduce", lambda: window.fit() or True)
    monkeypatch.setattr(window, "watch", lambda point: ([], []))
    monkeypatch.setattr(window, "confirm", lambda model: None)
    window.run()
    assert len(fitted) == 9
    assert fitted[8] == pytest.approx((0.92 * 1512, 37 + 0.92 * 945))
    assert [p[1] for p in fitted[1:3]] == pytest.approx([37 + 0.08 * 945] * 2)


def test_a_minimized_window_does_not_quit_on_a_mac(windows, monkeypatch):
    """Mac の窓には × がなく、しまうと「見えない」状態になる。"""
    monkeypatch.setattr(ui, "MAC", True)
    monkeypatch.setattr(ui, "show_app", lambda visible: None)
    preview = ui.Preview((1512, 982))
    show = lambda: preview.show(np.zeros((72, 128, 3), np.uint8), None, "gaze", False, 0.0, 5)
    show()
    monkeypatch.setattr(cv2, "getWindowProperty", lambda name, *a: 0.0)
    assert show() == ""


def test_hiding_the_window_gives_the_keyboard_back_to_the_other_app(windows, monkeypatch):
    shown = []
    monkeypatch.setattr(ui, "show_app", shown.append)
    preview = ui.Preview((1512, 982))
    preview.show(np.zeros((72, 128, 3), np.uint8), None, "gaze", False, 0.0, 5)
    preview.toggle()
    preview.toggle()
    assert shown == [False, True]


REAL_TIMES = {name: getattr(ui._DotScreen, name) for name in ("MOVE_TIME", "LOOK_TIME", "ENOUGH")}


# --- 精度の測定 ---

class Person:
    """画面に出ている点を、いつも (dx, dy) px ずれて見ている人。"""

    def __init__(self, monkeypatch, dx=0.0, dy=0.0):
        self.spot, self.frames = (0, 0), 0
        self.gap = (dx, dy)
        watch = ui._DotScreen.watch
        monkeypatch.setattr(ui._DotScreen, "watch", lambda window, point: (self.look(window, point), watch(window, point))[1])
        monkeypatch.setattr(ui._DotScreen, "MOVE_TIME", 0.0)
        monkeypatch.setattr(ui._DotScreen, "ENOUGH", 1)
        monkeypatch.setattr(ui._DotScreen, "LOOK_TIME", 1e-9)
        monkeypatch.setattr(ui, "screen_width_cm", lambda: 34.0)

    def look(self, window, point):
        self.spot = window.on_screen(point)

    def read(self):
        self.frames += 1
        return np.zeros((72, 128, 3), np.uint8)

    def process(self, frame, t):
        features = look_at(self.spot[0] + self.gap[0], self.spot[1] + self.gap[1], n=1)[0]
        return FaceSample(features, 0.0, 0.0, 0.2, np.zeros((10, 2)))


@pytest.fixture
def model():
    return GazeModel.fit(POINTS, [look_at(*p) for p in POINTS], [np.full(30, 0.2)] * 9, SCREEN)


def test_the_measured_error_is_the_real_error(keys, monkeypatch, model):
    person = Person(monkeypatch, dx=113)       # 2 cm
    keys.append(" ")
    done = lambda *a: keys.append(" ")
    result, setup = ui.measure_accuracy(person, person, SCREEN, model, done)
    assert result.measured == 24
    assert result.median_cm == pytest.approx(2.0, abs=0.5)
    assert result.median_deg == pytest.approx(1.9, abs=0.5)
    assert (setup.distance, setup.width) == (60, 34.0)


@pytest.mark.parametrize("up, right", [(0x260000, 0x270000), (65362, 65363), (0x100000 + 65362, 0x100000 + 65363), (63232, 63235)])
def test_the_distance_and_the_screen_width_are_set_with_the_arrow_keys(keys, monkeypatch, model, up, right):
    """矢印キーの番号は、Windows、Linux、Mac で違う。"""
    person = Person(monkeypatch)
    keys += [up, up, right, " "]
    _, setup = ui.measure_accuracy(person, person, SCREEN, model, lambda *a: keys.append(" "))
    assert (setup.distance, setup.width) == (62, 35.0)


def test_the_distance_stays_within_reason(keys, monkeypatch, model):
    person = Person(monkeypatch)
    keys += [0x280000] * 45 + [0x250000] * 30 + [" "]
    _, setup = ui.measure_accuracy(person, person, SCREEN, model, lambda *a: keys.append(" "))
    assert setup.distance >= 20 and setup.width >= 10


def test_an_unknown_screen_size_starts_from_a_common_one(keys, monkeypatch, model):
    person = Person(monkeypatch)
    monkeypatch.setattr(ui, "screen_width_cm", lambda: 0.0)
    keys.append(" ")
    _, setup = ui.measure_accuracy(person, person, SCREEN, model, lambda *a: keys.append(" "))
    assert setup.width == 34.0


def test_measuring_can_be_cancelled(keys, monkeypatch, model):
    person = Person(monkeypatch)
    keys.append("\x1b")
    assert ui.measure_accuracy(person, person, SCREEN, model, lambda *a: pytest.fail("no result")) is None


def test_measuring_can_be_repeated(keys, monkeypatch, model):
    person, results = Person(monkeypatch), []

    def done(result, setup):
        results.append(result)
        keys.extend("r " if len(results) == 1 else " ")      # R でもう一度、最初の画面でスペース

    keys.append(" ")
    ui.measure_accuracy(person, person, SCREEN, model, done)
    assert len(results) == 2


def test_closed_eyes_give_an_explanation_instead_of_a_number(keys, monkeypatch, model):
    person = Person(monkeypatch)
    monkeypatch.setattr(model, "eyes_closed", lambda features, blink: True)
    shown = []
    draw = ui.draw_text
    monkeypatch.setattr(ui, "draw_text", lambda image, words, *a, **k: (shown.append(words), draw(image, words, *a, **k)))
    keys.append(" ")
    original = ui._AccuracyScreen.explain
    monkeypatch.setattr(ui._AccuracyScreen, "explain", lambda *a: (keys.append(" "), original(*a))[1])
    assert ui.measure_accuracy(person, person, SCREEN, model, lambda *a: pytest.fail("no result")) is None
    assert language.text("acc_failed") in shown


def test_every_moment_of_calibrating_and_measuring_can_be_recorded(keys, monkeypatch, model, tmp_path):
    person, file = Person(monkeypatch), tmp_path / "details.csv"
    clock = itertools.count()
    monkeypatch.setattr(ui, "time", SimpleNamespace(monotonic=lambda: next(clock) * 0.05))
    monkeypatch.setattr(ui._DotScreen, "MOVE_TIME", 0.12)
    keys.append(" ")
    confirm = ui._CalibrationScreen.confirm
    monkeypatch.setattr(ui._CalibrationScreen, "confirm", lambda *a: (keys.append(" "), confirm(*a))[1])
    assert ui.calibrate(person, person, SCREEN, Recorder(file)) is not None
    keys.append(" ")
    ui.measure_accuracy(person, person, SCREEN, model, lambda *a: keys.append(" "), Recorder(file))
    rows = list(csv.DictReader(file.open(encoding="utf-8", newline="")))
    spots = {(r["kind"], r["target_x"], r["target_y"]) for r in rows}
    assert sum(kind == "calibration" for kind, *_ in spots) == 9
    assert sum(kind == "accuracy" for kind, *_ in spots) == 24
    assert [r["elapsed"] for r in rows[:3]] == ["0.050", "0.100", "0.150"]      # 目が点へ移っている間の分も残す


def test_what_was_recorded_before_cancelling_is_kept(keys, monkeypatch, model, tmp_path):
    person, file = Person(monkeypatch), tmp_path / "details.csv"
    keys += [" ", 0, 0, "\x1b"]
    assert ui.measure_accuracy(person, person, SCREEN, model, lambda *a: None, Recorder(file)) is None
    assert len(file.read_text(encoding="utf-8").splitlines()) > 1


@pytest.mark.parametrize("leave", [40, 34])
def test_looking_back_to_the_center_too_early_does_not_spoil_the_calibration(leave, keys, monkeypatch):
    """実際の記録では、点を 1 秒ほど見たあと、計測が終わる前に目が中央へ戻り、点より中央を長く見ていたこともあった。"""
    class Glancing(Person):
        def look(self, window, point):
            super().look(window, point)
            self.started = self.frames

        def process(self, frame, t):
            since = self.frames - getattr(self, "started", 0)
            x, y = self.spot if 10 <= since < leave else (960, 540)
            return FaceSample(look_at(x, y, n=1)[0], 0.0, 0.0, 0.2, np.zeros((10, 2)))

    person, clock = Glancing(monkeypatch), itertools.count()
    monkeypatch.setattr(ui, "time", SimpleNamespace(monotonic=lambda: next(clock) / 30))
    for name, value in REAL_TIMES.items():
        monkeypatch.setattr(ui._DotScreen, name, value)
    keys.append(" ")
    confirm = ui._CalibrationScreen.confirm
    monkeypatch.setattr(ui._CalibrationScreen, "confirm", lambda *a: (keys.append(" "), confirm(*a))[1])
    made = ui.calibrate(person, person, SCREEN)
    assert person.frames < 9 * 35 + 30    # 十分に見つめたら、すぐ次の点へ進む（1 点あたり約 1 秒）
    for x, y in ((300, 200), (1700, 900), (960, 540)):
        assert np.hypot(*np.subtract(made.predict(look_at(x, y, n=1)[0]), (x, y))) < 100
