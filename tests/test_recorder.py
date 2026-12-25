import csv

import numpy as np

from recorder import Recorder
from tracker import FaceSample

SAMPLE = FaceSample(np.array([1.0, 1.25, 0.32, 0.5, 3.0]), 2.0, -1.0, 0.1, np.arange(20.0).reshape(10, 2), (0.5, 3.0, 45.0))


def test_the_numbers_of_every_moment_are_written_and_kept(tmp_path):
    file = tmp_path / "new" / "details.csv"
    for kind in ("calibration", "accuracy"):
        recorder = Recorder(file)
        recorder.add(kind, (960, 540), 0.95, SAMPLE)
        recorder.add(kind, (960, 540), 0.98, SAMPLE)
        recorder.save()
    rows = list(csv.DictReader(file.open(encoding="utf-8", newline="")))
    assert [r["kind"] for r in rows] == ["calibration"] * 2 + ["accuracy"] * 2
    first = rows[0]
    assert (first["target_x"], first["target_y"], first["elapsed"]) == ("960", "540", "0.950")
    assert [float(first[k]) for k in ("right", "down", "opening", "yaw", "pitch", "blink")] == [1.5, 4.25, 0.32, 2, -1, 0.1]
    assert [float(first[k]) for k in ("head_right", "head_down", "head_distance")] == [0.5, 3, 45]
    assert [float(first[f"p{i}{axis}"]) for i in range(10) for axis in "xy"] == list(range(20))


def test_nothing_is_written_twice(tmp_path):
    recorder = Recorder(tmp_path / "details.csv")
    recorder.add("accuracy", (1, 2), 0.0, SAMPLE)
    recorder.save()
    recorder.save()
    assert len((tmp_path / "details.csv").read_text(encoding="utf-8").splitlines()) == 2


def test_a_record_that_cannot_be_saved_is_not_fatal(tmp_path):
    (tmp_path / "blocked").write_text("a file, not a folder")
    recorder = Recorder(tmp_path / "blocked" / "details.csv")
    recorder.add("accuracy", (1, 2), 0.0, SAMPLE)
    recorder.save()
