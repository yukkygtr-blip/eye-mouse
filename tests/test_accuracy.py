import csv
import math

import numpy as np
import pytest

import accuracy
from accuracy import Setup

SETUP = Setup(screen=(1920, 1080), distance=60.0, width=34.0)
CM = 1920 / 34.0      # 1 cm のピクセル数
CENTER = (960, 540)


def looks(target, dx=0.0, dy=0.0, spread=0.0, n=30, blinks=0):
    """target から (dx, dy) cm ずれた所を見ていると推定された、1 つの点の結果。"""
    wobble = np.tile([spread, -spread], n // 2) * CM
    guesses = [(target[0] + dx * CM + w, target[1] + dy * CM) for w in wobble]
    return target, guesses, [i < blinks for i in range(n)]


def test_a_gap_on_the_screen_becomes_an_angle_seen_from_the_eye():
    assert SETUP.angle(CENTER, (960 + 2 * CM, 540)) == pytest.approx(math.degrees(math.atan(2 / 60)))
    assert SETUP.angle(CENTER, CENTER) == pytest.approx(0, abs=1e-6)


def test_the_same_gap_is_a_smaller_angle_near_the_edge_of_the_screen():
    edge = math.degrees(math.atan(17 / 60) - math.atan(15 / 60))
    assert SETUP.angle((960 + 15 * CM, 540), (960 + 17 * CM, 540)) == pytest.approx(edge)
    assert edge < SETUP.angle(CENTER, (960 + 2 * CM, 540))


def test_median_and_p90_are_taken_over_the_dots():
    gaps = [1.0] * 12 + [2.0] * 9 + [6.0] * 3
    result = accuracy.summarize([looks(CENTER, dx=g) for g in gaps], SETUP)
    assert result.median_cm == pytest.approx(1.5)
    assert result.p90_cm == pytest.approx(np.percentile(gaps, 90))
    assert result.p90_deg == pytest.approx(math.degrees(math.atan(result.p90_cm / 60)), rel=0.02)
    assert (result.measured, result.shown) == (24, 24)


def test_shaking_counts_as_spread_and_not_as_error():
    result = accuracy.summarize([looks(CENTER, spread=1.0)] * 24, SETUP)
    assert result.median_deg == pytest.approx(0, abs=1e-6)
    assert result.spread_deg == pytest.approx(math.degrees(math.atan(1 / 60)), rel=0.01)


def test_moments_with_closed_eyes_are_left_out():
    target, guesses, closed = looks(CENTER, blinks=5)
    guesses[:5] = [(0, 0)] * 5
    result = accuracy.summarize([(target, guesses, closed)] * 24, SETUP)
    assert result.median_cm == pytest.approx(0, abs=0.2)


def test_a_dot_seen_only_with_closed_eyes_is_not_counted():
    result = accuracy.summarize([looks(CENTER, dx=1)] * 20 + [looks(CENTER, dx=9, blinks=30)] * 4, SETUP)
    assert (result.measured, result.shown) == (20, 24)
    assert result.p90_cm == pytest.approx(1)


def test_no_number_is_given_when_most_dots_were_missed():
    assert accuracy.summarize([looks(CENTER)] * 11 + [looks(CENTER, blinks=30)] * 13, SETUP) is None


def test_the_dots_cover_the_whole_screen_in_a_new_order_each_time():
    first, second = accuracy.spots(np.random.default_rng(1)), accuracy.spots(np.random.default_rng(2))
    assert len(first) == accuracy.COUNT == 24
    assert first != second
    xy = np.array(first)
    assert xy.min() >= 0.05 and xy.max() <= 0.95
    cells = {(int((x - 0.05) / 0.9 * 6), int((y - 0.05) / 0.9 * 4)) for x, y in first}
    assert len(cells) == 24


def test_every_result_is_added_to_the_file(tmp_path):
    file = tmp_path / "new" / "accuracy.csv"
    result = accuracy.summarize([looks(CENTER, dx=2)] * 24, SETUP)
    accuracy.save(file, result, SETUP, calibrated=1000.0, now=1000.0 + 3 * 3600)
    accuracy.save(file, result, SETUP, calibrated=1000.0, now=1000.0 + 27 * 3600)
    rows = list(csv.DictReader(file.open(encoding="utf-8", newline="")))
    assert [r["hours_since_calibration"] for r in rows] == ["3.0", "27.0"]
    assert rows[0]["median_deg"] == "1.91" and rows[0]["median_cm"] == "2.00"
    assert rows[0]["distance_cm"] == "60" and rows[0]["screen_width_cm"] == "34.0" and rows[0]["dots"] == "24"


def test_a_result_that_cannot_be_saved_is_reported_and_not_fatal(tmp_path):
    (tmp_path / "blocked").write_text("a file, not a folder")
    result = accuracy.summarize([looks(CENTER)] * 24, SETUP)
    assert accuracy.save(tmp_path / "blocked" / "accuracy.csv", result, SETUP, 0.0, 0.0) is False
    assert accuracy.save(tmp_path / "accuracy.csv", result, SETUP, 0.0, 0.0) is True
