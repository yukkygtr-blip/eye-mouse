"""視線でカーソルを動かし、うなずきでクリックする。"""
import argparse
import sys
import time
from pathlib import Path
from time import monotonic as now

import language
from accuracy import save as save_accuracy
from config import Settings
from controller import NORMAL_SPEED, SPEEDS, CursorController
from devices import (AccessError, Camera, CameraError, Hotkeys, Pointer, may_control, screen_size, stay_awake,
                     use_real_pixels)
from gaze import GazeModel
from language import text
from recorder import Recorder
from tracker import FaceTracker, ModelError, ensure_model
from ui import Preview, calibrate, measure_accuracy

DATA_DIR = Path.home() / ".eye_mouse"


def run(argv=None):
    language.start(DATA_DIR / "language.txt")
    parser = argparse.ArgumentParser(description=text("about"))
    parser.add_argument("--camera", type=int, default=0, help=text("help_camera"))
    parser.add_argument("--calibrate", action="store_true", help=text("help_calibrate"))
    parser.add_argument("--record", action="store_true", help=text("help_record"))
    options = parser.parse_args(argv)
    try:
        return _start(options)
    except (AccessError, CameraError, ModelError) as error:
        print(f"\n{error}")
        return 1
    except KeyboardInterrupt:
        return 0


def _start(options):
    use_real_pixels()
    print(text("preparing"))
    if not may_control():
        raise AccessError(text("no_access"))
    stay_awake()
    model_path, calibration_path = DATA_DIR / "face_landmarker.task", DATA_DIR / "calibration.json"
    ensure_model(model_path)
    screen = screen_size()
    recorder = Recorder(DATA_DIR / "details.csv") if options.record else None
    camera = Camera(options.camera)
    try:
        tracker = FaceTracker(model_path)
        try:
            gaze_model = None if options.calibrate else GazeModel.load(calibration_path, screen)
            if gaze_model is None:
                gaze_model = calibrate(camera, tracker, screen, recorder)
                if gaze_model is None:
                    print(text("cancelled"))
                    return 0
                gaze_model.save(calibration_path)
            print(text("started"))
            _follow(camera, tracker, gaze_model, calibration_path, screen, recorder)
            return 0
        finally:
            tracker.close()
    finally:
        camera.close()


def _load_speed(path):
    try:
        saved = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        saved = ""
    return int(saved) if saved in map(str, SPEEDS) else NORMAL_SPEED


def _save_speed(path, speed):
    try:
        path.write_text(str(speed), encoding="ascii")
    except OSError:
        pass    # 残せなくても、今回の速さは変わる


def _report(result, setup, calibration_path):
    print()
    print(text("acc_done", count=result.shown, measured=result.measured))
    print(text("acc_median", degrees=result.median_deg, cm=result.median_cm))
    print(text("acc_p90", degrees=result.p90_deg, cm=result.p90_cm))
    print(text("acc_spread", degrees=result.spread_deg))
    file = calibration_path.with_name("accuracy.csv")
    if save_accuracy(file, result, setup, calibration_path.stat().st_mtime, time.time()):
        print(text("saved_accuracy", file=file))


def _follow(camera, tracker, gaze_model, calibration_path, screen, recorder=None):
    pointer, hotkeys = Pointer(), Hotkeys()
    control, preview = CursorController(Settings(), screen), Preview(screen)
    speed_path = DATA_DIR / "speed.txt"
    speed = _load_speed(speed_path)
    control.set_speed(speed)
    try:
        while True:
            frame, t = camera.read(), now()
            if hotkeys.pause_pressed():
                control.toggle_pause()
            if hotkeys.reset_pressed():
                control.reset_position()
            if hotkeys.window_pressed():
                preview.toggle()
            sample = tracker.process(frame, t)
            gaze = gaze_model.predict(sample.features) if sample else None
            eyes_closed = sample is not None and gaze_model.eyes_closed(sample.features, sample.blink)
            action = control.update(t, sample, gaze, eyes_closed, pointer.position())
            if action.move is not None:
                pointer.move(action.move)
                control.note_position(pointer.position())
            if action.click:
                pointer.click()
            command = preview.show(frame, sample, action.mode, action.click, t, speed)
            if command == "quit":
                return
            if command == "language":
                language.switch()
            if command.isdigit():
                speed = int(command)
                control.set_speed(speed)
                _save_speed(speed_path, speed)
            if command == "calibrate":
                preview.close()
                adjusted = calibrate(camera, tracker, screen, recorder)
                if adjusted is not None:
                    gaze_model = adjusted
                    gaze_model.save(calibration_path)
            if command == "accuracy":
                preview.close()
                measure_accuracy(camera, tracker, screen, gaze_model,
                                 lambda result, setup: _report(result, setup, calibration_path), recorder)
            if command in ("calibrate", "accuracy"):
                control = CursorController(Settings(), screen)
                control.set_speed(speed)
    finally:
        preview.close()
        hotkeys.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    sys.exit(run())
