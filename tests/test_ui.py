"""窓を開かずに、キー操作の意味だけを確かめる。"""
import cv2
import numpy as np
import pytest

import language
import ui


@pytest.fixture
def keys(monkeypatch):
    """cv2 の窓の代わり。リストに入れた順にキーが押される。"""
    pressed = []
    for name in ("namedWindow", "moveWindow", "resizeWindow", "setWindowProperty", "setMouseCallback", "imshow", "destroyWindow"):
        monkeypatch.setattr(cv2, name, lambda *a: None)
    monkeypatch.setattr(cv2, "getWindowProperty", lambda *a: 1.0)
    monkeypatch.setattr(cv2, "waitKey", lambda ms: ord(pressed.pop(0)) if pressed else -1)
    return pressed


@pytest.mark.parametrize("key, meaning", [("l", "language"), ("L", "language"), ("c", "calibrate"), ("q", "quit"), ("x", ""),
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
