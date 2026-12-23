import numpy as np
import pytest

from config import Settings
from nod import NodDetector, NodEvent


def dip(depth, duration):
    """うなずき。下がって戻るまでが duration 秒の、なめらかな山形。"""
    return lambda s: depth * np.sin(np.pi * s / duration) ** 2 if 0 <= s <= duration else 0.0


def play(pitch, yaw=lambda t: 0.0, length=4.0, fps=30, noise=0.15, seed=0, skip=lambda t: False):
    rng = np.random.default_rng(seed)
    det, events = NodDetector(Settings()), []
    for i in range(int(length * fps)):
        t = i / fps
        if skip(t):
            continue
        e = det.update(t, pitch(t) + rng.normal(0, noise), yaw(t) + rng.normal(0, noise))
        if e is not NodEvent.NONE:
            events.append((t, e, det.onset))
    return events


def nods(events):
    return [e for e in events if e[1] is NodEvent.NOD]


@pytest.mark.parametrize("fps", [12, 30, 60])
@pytest.mark.parametrize("duration", [0.35, 0.5, 0.7])
@pytest.mark.parametrize("depth", [8, 12, 20])
def test_a_nod_is_reported_once(depth, duration, fps):
    if fps == 12 and duration == 0.35:
        pytest.skip("12 fps では 4 枚しか写らず、深さを測れない")
    for seed in range(5):
        found = nods(play(lambda t: dip(depth, duration)(t - 2), fps=fps, seed=seed))
        assert len(found) == 1
        t, _, onset = found[0]
        assert 2 < t < 2 + duration + 0.15
        assert abs(onset - 2) <= 0.12 + 1 / fps


@pytest.mark.parametrize("fps", [15, 30, 60])
@pytest.mark.parametrize("depth, duration", [(5, 0.5), (5, 0.8), (6, 1.0), (8, 1.2), (12, 1.2), (20, 1.2)])
def test_light_nods_and_gentle_slow_nods_count_too(depth, duration, fps):
    for seed in range(5):
        assert len(nods(play(lambda t: dip(depth, duration)(t - 2), fps=fps, seed=seed))) == 1


def test_a_nod_counts_even_when_the_head_already_points_down():
    assert len(nods(play(lambda t: 15 + dip(10, 0.5)(t - 2)))) == 1


@pytest.mark.parametrize("name, pitch, yaw", [
    ("手元を見て戻る", lambda t: np.interp(t, [1, 1.3, 2.5, 2.8], [0, 25, 25, 0]), lambda t: 0),
    ("ゆっくり下を向いて戻る", lambda t: dip(12, 2.0)(t - 1), lambda t: 0),
    ("キーボードをちらっと見る", lambda t: np.interp(t, [1, 1.3, 2.1, 2.4], [0, 20, 20, 0]), lambda t: 0),
    ("小さく下げて、少し戻す", lambda t: np.interp(t, [1, 1.5, 1.9], [0, 4, 2.5]), lambda t: 0),
    ("下を向いたまま", lambda t: np.interp(t, [1, 1.25], [0, 15]), lambda t: 0),
    ("上を向いて戻る", lambda t: -dip(12, 0.8)(t - 1), lambda t: 0),
    ("合計 4 度の揺れ", lambda t: 2 * np.sin(2 * np.pi * 1.5 * t), lambda t: 0),
    ("首を横に振る", lambda t: dip(8, 0.5)(t - 1), lambda t: 25 * np.sin(2 * np.pi * 2 * (t - 1)) if 1 < t < 1.5 else 0),
    ("微調整", lambda t: np.interp(t, [1, 1.5, 2.5, 3], [0, 5, 5, 0]), lambda t: 0),
])
def test_other_head_movements_are_not_nods(name, pitch, yaw):
    for seed in range(5):
        assert nods(play(pitch, yaw, seed=seed)) == [], name


def test_sitting_still_for_a_minute_gives_nothing():
    assert play(lambda t: 0, length=60, noise=0.3) == []


def test_every_start_is_followed_by_an_end():
    events = [e for _, e, _ in play(lambda t: np.interp(t, [1, 1.25], [0, 15]))]
    assert events == [NodEvent.STARTED, NodEvent.CANCELLED]


def test_losing_the_face_mid_nod_is_not_a_nod():
    assert nods(play(lambda t: dip(15, 0.7)(t - 2), skip=lambda t: 2.2 < t < 2.55)) == []


def test_two_quick_nods_are_one_click_and_two_separate_nods_are_two():
    quick = lambda t: dip(12, 0.4)(t - 1) + dip(12, 0.4)(t - 1.4)
    apart = lambda t: dip(12, 0.4)(t - 1) + dip(12, 0.4)(t - 2.5)
    assert len(nods(play(quick))) == 1
    assert len(nods(play(apart))) == 2
