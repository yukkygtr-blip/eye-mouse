import itertools

import numpy as np
import pytest

import devices
import language
import main
from accuracy import Setup, summarize
from devices import Camera, CameraError
from gaze import GazeModel
from tests.test_gaze import POINTS, SCREEN, look_at
from tracker import FaceSample, ModelError


def make_model():
    return GazeModel.fit(POINTS, [look_at(*p) for p in POINTS], [np.full(30, 0.2)] * 9, SCREEN)


class World:
    """カメラ・マウス・画面の代わり。frames 枚を写したら、確認画面が閉じられたことにする。"""

    def __init__(self):
        self.frames = 60
        self.camera_dies_at = None
        self.calibrations = []       # 調整を求められるたびに返す値
        self.calibrated = self.measured = 0
        self.recorders = []
        self.pause_at = ()
        self.reset_at = ()
        self.window_at = ()
        self.allowed = True
        self.keys = {}
        self.looking_at = (1500, 800)
        self.position = (100, 100)
        self.moves, self.clicks, self.modes, self.speeds, self.hidden = [], 0, [], [], []
        self.count = 0


@pytest.fixture
def world(monkeypatch, tmp_path):
    w = World()
    clock = itertools.count()

    class FakeCamera:
        def __init__(self, index): pass
        def read(self):
            w.count += 1
            if w.count == w.camera_dies_at:
                raise CameraError("カメラの映像が途切れました。")
            return np.zeros((72, 128, 3), np.uint8)
        def close(self): pass

    class FakeTracker:
        def __init__(self, path): pass
        def process(self, frame, t):
            return FaceSample(look_at(*w.looking_at, n=1)[0], 0.0, 0.0, 0.2, np.zeros((10, 2)))
        def close(self): pass

    class FakePointer:
        def position(self): return w.position
        def move(self, p): w.position = p; w.moves.append(w.count)
        def click(self): w.clicks += 1

    class FakePreview:
        def __init__(self, screen): self.hidden = False
        def toggle(self): self.hidden = not self.hidden
        def show(self, frame, sample, mode, clicked, t, speed):
            w.modes.append(mode)
            w.speeds.append(speed)
            w.hidden.append(self.hidden)
            return "quit" if w.count >= w.frames else w.keys.get(w.count, "")
        def close(self): pass

    class FakeHotkeys:
        def __init__(self): pass
        def pause_pressed(self): return w.count in w.pause_at
        def reset_pressed(self): return w.count in w.reset_at
        def window_pressed(self): return w.count in w.window_at
        def close(self): pass

    def fake_calibrate(camera, tracker, screen, recorder=None):
        w.calibrated += 1
        w.recorders.append(recorder)
        return w.calibrations.pop(0)

    def fake_measure(camera, tracker, screen, model, done, recorder=None):
        w.measured += 1
        w.recorders.append(recorder)
        result = summarize([(p, [(p[0] + 100, p[1])] * 10, [False] * 10) for p in POINTS], Setup(SCREEN, 60.0, 34.0))
        done(result, Setup(SCREEN, 60.0, 34.0))

    for name, value in dict(measure_accuracy=fake_measure, Camera=FakeCamera, FaceTracker=FakeTracker, Pointer=FakePointer, Preview=FakePreview,
                            Hotkeys=FakeHotkeys, may_control=lambda: w.allowed, stay_awake=lambda: None, calibrate=fake_calibrate, ensure_model=lambda path: None,
                            screen_size=lambda: SCREEN, now=lambda: next(clock) / 30, DATA_DIR=tmp_path).items():
        monkeypatch.setattr(main, name, value)
    w.file = tmp_path / "calibration.json"
    return w


def test_first_run_calibrates_and_later_runs_reuse_it(world):
    world.calibrations = [make_model()]
    assert main.run([]) == 0
    assert world.calibrated == 1 and world.file.exists()
    world.count = 0
    assert main.run([]) == 0
    assert world.calibrated == 1


def test_calibration_can_be_requested_again(world):
    make_model().save(world.file)
    world.calibrations = [make_model()]
    assert main.run(["--calibrate"]) == 0
    assert world.calibrated == 1


def test_cancelling_the_first_calibration_saves_nothing_and_moves_nothing(world):
    world.calibrations = [None]
    assert main.run([]) == 0
    assert not world.file.exists() and world.moves == []


def test_cancelling_a_recalibration_keeps_the_old_one(world):
    make_model().save(world.file)
    before = world.file.read_bytes()
    world.calibrations, world.keys = [None], {10: "calibrate"}
    assert main.run([]) == 0
    assert world.file.read_bytes() == before
    assert np.abs(np.array(world.position) - world.looking_at).max() < 60


def test_cursor_follows_the_gaze(world):
    make_model().save(world.file)
    assert main.run([]) == 0
    assert np.abs(np.array(world.position) - world.looking_at).max() < 60


def test_pause_key_stops_the_cursor(world):
    make_model().save(world.file)
    world.pause_at = (5,)
    assert main.run([]) == 0
    assert max(world.moves) < 5 and world.modes[-1] == "paused"


def test_ctrl_alt_returns_the_cursor_to_the_center(world):
    make_model().save(world.file)
    world.reset_at = (40,)
    assert main.run([]) == 0
    assert world.position == (960, 540) and "reset" in world.modes


def test_camera_stopping_midway_is_explained(world, capsys):
    make_model().save(world.file)
    world.camera_dies_at = 20
    assert main.run([]) == 1
    assert "カメラの映像が途切れました" in capsys.readouterr().out


def test_missing_model_is_explained(world, monkeypatch, capsys):
    def fail(path):
        raise ModelError("顔検出モデルをダウンロードできませんでした。")
    monkeypatch.setattr(main, "ensure_model", fail)
    assert main.run([]) == 1
    assert "ダウンロードできませんでした" in capsys.readouterr().out


def test_a_camera_that_does_not_exist_is_explained(world, monkeypatch, capsys):
    monkeypatch.setattr(main, "Camera", Camera)
    monkeypatch.setattr(devices, "wait_for_camera", lambda: False)     # 許可を求める画面に答える人はいない
    assert main.run(["--camera", "99"]) == 1
    assert "カメラを開けません" in capsys.readouterr().out


def test_language_can_be_switched_while_running(world, capsys):
    make_model().save(world.file)
    world.keys = {10: "language"}
    assert main.run([]) == 0
    assert language.text("clicked") == "Clicked"
    world.count, world.keys = 0, {}
    capsys.readouterr()
    assert main.run([]) == 0
    assert "Started." in capsys.readouterr().out        # 次に起動したときも英語のまま


def test_problems_are_explained_in_english_on_an_english_pc(world, monkeypatch, capsys):
    monkeypatch.setattr(language, "system_language", lambda: "en")
    monkeypatch.setattr(main, "Camera", Camera)
    monkeypatch.setattr(devices, "wait_for_camera", lambda: False)     # 許可を求める画面に答える人はいない
    assert main.run(["--camera", "99"]) == 1
    assert "Cannot open the camera" in capsys.readouterr().out


def test_speed_is_changed_with_a_number_key_and_remembered(world):
    make_model().save(world.file)
    world.calibrations, world.keys = [make_model()], {10: "2", 20: "calibrate"}
    assert main.run([]) == 0
    assert world.speeds[0] == 5 and world.speeds[-1] == 2        # 調整し直しても、そのまま
    world.count, world.keys, world.speeds = 0, {}, []
    assert main.run([]) == 0
    assert set(world.speeds) == {2}


def test_a_remembered_speed_is_really_used(world):
    make_model().save(world.file)
    arrived = {}
    for level in (1, 5):
        (world.file.parent / "speed.txt").write_text(str(level))
        world.count, world.frames, world.position = 0, 12, (100, 100)
        assert main.run([]) == 0
        arrived[level] = world.position[0]
    assert arrived[1] < arrived[5] - 100


@pytest.mark.parametrize("saved", ["", "0", "10", "fast", "-3", "５"])
def test_a_broken_speed_file_means_the_normal_speed(world, saved):
    make_model().save(world.file)
    (world.file.parent / "speed.txt").write_text(saved, encoding="utf-8")
    assert main.run([]) == 0
    assert set(world.speeds) == {5}


def test_the_window_can_be_hidden_and_shown_while_the_tool_keeps_working(world):
    make_model().save(world.file)
    world.window_at = (5, 50)
    assert main.run([]) == 0
    assert (world.hidden[3], world.hidden[4], world.hidden[48], world.hidden[49]) == (False, True, True, False)
    assert np.abs(np.array(world.position) - world.looking_at).max() < 60
    assert "paused" not in world.modes


def test_a_missing_permission_is_explained_before_the_calibration(world, monkeypatch, capsys):
    monkeypatch.setattr(language, "MAC", True)
    world.allowed = False
    assert main.run([]) == 1
    assert world.calibrated == 0
    assert "アクセシビリティ" in capsys.readouterr().out


def test_the_accuracy_can_be_measured_while_running_and_is_kept(world, capsys):
    make_model().save(world.file)
    before = world.file.read_bytes()
    world.keys = {10: "accuracy", 20: "accuracy"}
    assert main.run([]) == 0
    assert world.measured == 2
    rows = (world.file.parent / "accuracy.csv").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 3
    out = capsys.readouterr().out
    assert "p90" in out and "accuracy.csv" in out
    assert world.file.read_bytes() == before
    assert np.abs(np.array(world.position) - world.looking_at).max() < 60      # 測ったあとも、カーソルは視線に付いていく


def test_a_result_that_cannot_be_saved_is_still_shown(world, monkeypatch, capsys):
    make_model().save(world.file)
    monkeypatch.setattr(main, "save_accuracy", lambda *a: False)
    world.keys = {10: "accuracy"}
    assert main.run([]) == 0
    out = capsys.readouterr().out
    assert "p90" in out and "accuracy.csv" not in out


def test_details_are_recorded_only_when_asked(world):
    for argv, expected in (([], [None, None]), (["--record"], [world.file.parent / "details.csv"] * 2)):
        world.count, world.recorders = 0, []
        world.calibrations, world.keys = [make_model()], {10: "accuracy"}
        assert main.run(["--calibrate", *argv]) == 0
        assert [r and r.file for r in world.recorders] == expected
