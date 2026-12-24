"""本物の Mac で、カーソル・キー・窓・顔検出が動くことを確かめる。ほかの OS では飛ばす。"""
import subprocess
import sys
import threading
import time

import numpy as np
import pytest

if sys.platform != "darwin":
    pytest.skip("Mac でだけ動かす", allow_module_level=True)

import cv2
import Quartz

import mac
import main
import ui
from gaze import GazeModel
from tests.test_gaze import SCREEN, look_at
from tracker import FaceSample, FaceTracker, ensure_model

pytestmark = pytest.mark.skipif(not Quartz.CGPreflightPostEventAccess(), reason="カーソルを動かす許可がない")


def real_position():
    spot = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    return spot.x, spot.y


def test_the_cursor_really_moves_and_is_reported_at_once():
    pointer = mac.Pointer()
    for target in ((200, 300), (640, 400), (333, 222)):
        pointer.move(target)
        assert pointer.position() == target
        time.sleep(0.2)
        assert real_position() == pytest.approx(target, abs=1)
        assert pointer.position() == pytest.approx(target, abs=1)


def press(*steps):
    for code, down, flags in steps:
        event = Quartz.CGEventCreateKeyboardEvent(None, code, down)
        Quartz.CGEventSetFlags(event, flags)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
        time.sleep(0.06)


SHIFT, CONTROL, OPTION = Quartz.kCGEventFlagMaskShift, Quartz.kCGEventFlagMaskControl, Quartz.kCGEventFlagMaskAlternate


@pytest.mark.parametrize("name, steps", [
    ("pause", [(101, True, 0), (101, False, 0)]),
    ("window", [(56, True, SHIFT), (101, True, SHIFT), (101, False, SHIFT), (56, False, 0)]),
    ("reset", [(59, True, CONTROL), (58, True, CONTROL | OPTION), (58, False, CONTROL), (59, False, 0)]),
])
def test_the_keys_work_while_another_app_is_in_use(name, steps):
    keys = mac.Hotkeys()
    try:
        press(*steps)
        time.sleep(0.2)
        assert [n for n in ("pause", "window", "reset") if getattr(keys, n + "_pressed")()] == [name]
    finally:
        keys.close()


class Camera:
    """本物のカメラの代わりに、同じ絵を返す。"""

    def __init__(self, seconds):
        self.end = time.monotonic() + seconds

    def read(self):
        time.sleep(0.02)
        return np.full((720, 1280, 3), 90, np.uint8)


class Tracker:
    def process(self, frame, t): return None


def test_the_dots_appear_where_the_tool_thinks_they_are(tmp_path):
    """全画面の窓に印を描き、画面を撮って、印の実際の位置と比べる。"""
    screen = mac.screen_size()
    window = ui._CalibrationScreen(Camera(0), Tracker(), screen)
    try:
        for _ in range(150):    # 全画面へ切り替わるのを待つ
            window.fit()
            window.show(window.canvas())
        points = [window.points()[i] for i in (0, 4, 8)]
        image = window.canvas()
        for x, y in points:
            cv2.circle(image, (int(x), int(y)), 20, (0, 0, 255), -1)
        for _ in range(30):
            window.show(image)
        shot = tmp_path / "screen.png"
        subprocess.run(["screencapture", "-x", str(shot)], check=True)
        picture = cv2.imread(str(shot)).astype(int)
        scale = picture.shape[1] / screen[0]
        red = ((picture[:, :, 2] > 150) & (picture[:, :, 1] < 90) & (picture[:, :, 0] < 90)).astype(np.uint8)
        _, _, stats, centers = cv2.connectedComponentsWithStats(red)
        found = sorted(tuple(c / scale) for c, s in zip(centers[1:], stats[1:]) if s[4] > 400 * scale)
        expected = sorted(window.on_screen(p) for p in points)
        assert len(found) == 3, (found, expected)
        assert np.abs(np.array(found) - expected).max() < 4, (found, expected)
    finally:
        ui._close_window(window.WINDOW)


def test_the_preview_can_be_hidden_and_shown():
    preview = ui.Preview(mac.screen_size())
    show = lambda: preview.show(np.zeros((720, 1280, 3), np.uint8), None, "gaze", False, 0.0, 5)
    visible = lambda: ui.Preview.WINDOW in [w.title() for w in mac._app().windows() if w.isVisible()]
    for _ in range(20):
        assert show() == ""
    assert visible()
    preview.toggle()
    for _ in range(20):
        assert show() == ""
    assert not visible()
    preview.toggle()
    for _ in range(20):
        assert show() == ""
    assert visible()
    preview.close()


def test_the_system_can_be_asked_about_language_camera_and_power():
    assert mac.preferred_language()
    assert mac._camera_status() in (0, 1, 2, 3)
    mac.stay_awake()


def test_the_face_detector_starts_and_finds_no_face_in_an_empty_picture(tmp_path):
    ensure_model(tmp_path / "model.task")
    tracker = FaceTracker(tmp_path / "model.task")
    try:
        assert tracker.process(np.zeros((720, 1280, 3), np.uint8), 0.1) is None
    finally:
        tracker.close()


SPACE, Q = [(49, True, 0), (49, False, 0)], [(12, True, 0), (12, False, 0)]
SHIFT_F9 = [(56, True, SHIFT), (101, True, SHIFT), (101, False, SHIFT), (56, False, 0)]


def clicks_so_far():
    return Quartz.CGEventSourceCounterForEventType(Quartz.kCGEventSourceStateCombinedSessionState,
                                                   Quartz.kCGEventLeftMouseDown)


def test_the_whole_tool_from_calibration_to_quitting(monkeypatch, tmp_path, capsys):
    """顔の計測値だけを代わりのものにして、窓、キー、カーソル、クリックは本物を使う。"""
    width, height = screen = mac.screen_size()
    gaze, nod_at = [(width / 2, height / 2)], [float("inf")]

    class FakeCamera(Camera):
        def __init__(self, index): pass
        def close(self): pass

    class Person:
        def __init__(self, path): pass
        def close(self): pass
        def process(self, frame, t):
            x, y = gaze[0]
            since = t - nod_at[0]
            pitch = 8 * np.sin(np.pi * since / 0.5) if 0 < since < 0.5 else 0.0
            features = look_at(x / width * SCREEN[0], y / height * SCREEN[1], n=1)[0]
            return FaceSample(features, yaw=0.0, pitch=pitch, blink=0.2, eye_points=np.zeros((10, 2)))

    areas = []

    class Dots(ui._CalibrationScreen):
        MOVE_TIME, LOOK_TIME = 0.1, 0.3
        def fit(self):
            super().fit()
            area = ui.window_area(self.WINDOW, self.screen), (self.left, self.top, self.width, self.height)
            if not areas or areas[-1] != area:
                areas.append(area)
        def watch(self, point):
            gaze[0] = self.on_screen(point)
            return super().watch(point)

    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "ensure_model", lambda path: None)
    monkeypatch.setattr(main, "Camera", FakeCamera)
    monkeypatch.setattr(main, "FaceTracker", Person)
    monkeypatch.setattr(ui, "_CalibrationScreen", Dots)
    seen, preview = {}, (width - 210, height - 220)    # 確認画面の上。クリックしても、ほかのアプリに影響しない

    def user():
        limit = time.monotonic() + 30
        while not (tmp_path / "calibration.json").exists() and time.monotonic() < limit:
            press(*SPACE)
            time.sleep(0.8)
        seen["calibrated"] = (tmp_path / "calibration.json").exists()
        gaze[0] = preview
        time.sleep(2.5)
        seen["cursor"], before = real_position(), clicks_so_far()
        nod_at[0] = time.monotonic()
        time.sleep(1.5)
        seen["clicks"] = clicks_so_far() - before
        press(*SHIFT_F9)
        time.sleep(1)
        gaze[0] = (width / 2, height / 2)
        time.sleep(2)
        seen["cursor while hidden"] = real_position()
        press(*SHIFT_F9)
        time.sleep(1)
        gaze[0] = preview
        time.sleep(2)
        nod_at[0] = time.monotonic()    # クリックして、確認画面をキー入力の相手にする
        time.sleep(1.5)
        for _ in range(5):
            press(*Q)
            time.sleep(0.3)

    helper = threading.Thread(target=user, daemon=True)
    helper.start()
    code = main.run([])
    print(seen, screen, *areas, sep="\n")
    assert seen["calibrated"]
    assert np.hypot(*np.subtract(seen["cursor"], preview)) < 0.1 * width, seen
    assert seen["clicks"] == 1
    assert np.hypot(*np.subtract(seen["cursor while hidden"], (width / 2, height / 2))) < 0.1 * width, seen
    assert code == 0


def test_the_accuracy_can_be_measured_with_real_windows_and_keys(monkeypatch):
    width, height = screen = mac.screen_size()
    gaze, finished = [(width / 2, height / 2)], threading.Event()

    class Person:
        def process(self, frame, t):
            features = look_at(gaze[0][0] / width * SCREEN[0], gaze[0][1] / height * SCREEN[1], n=1)[0]
            return FaceSample(features, yaw=0.0, pitch=0.0, blink=0.2, eye_points=np.zeros((10, 2)))

    class Dots(ui._AccuracyScreen):
        MOVE_TIME, LOOK_TIME, ENOUGH = 0.05, 0.1, 2

        def watch(self, point):
            gaze[0] = self.on_screen(point)
            return super().watch(point)

    def user():
        time.sleep(4)    # 全画面へ切り替わるのを待つ
        for code in (126, 126, 126, 123, 123):    # ↑ 3 回、← 2 回
            press((code, True, 0), (code, False, 0))
            time.sleep(0.2)
        press(*SPACE)
        finished.wait(40)
        time.sleep(1)
        press(*SPACE)

    monkeypatch.setattr(ui, "_AccuracyScreen", Dots)
    points = [(x * width, y * height) for y in (0.1, 0.5, 0.9) for x in (0.1, 0.5, 0.9)]
    model = GazeModel.fit(points, [look_at(x / width * SCREEN[0], y / height * SCREEN[1]) for x, y in points],
                          [np.full(30, 0.2)] * 9, screen)
    threading.Thread(target=user, daemon=True).start()
    result, setup = ui.measure_accuracy(Camera(0), Person(), screen, model, lambda *a: finished.set())
    print(result, setup, "screen width", mac.screen_width_cm())
    assert (setup.distance, setup.width) == (63, (mac.screen_width_cm() or 34.0) - 2)
    assert result.measured == 24 and result.median_deg < 2
