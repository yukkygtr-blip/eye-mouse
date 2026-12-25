import json
import math

import numpy as np
import pytest

from gaze import GazeModel, steady
from tests.test_tracker import CALM, landmarks, rotation
from tracker import make_sample

SCREEN = (1920, 1080)
POINTS = [(x * SCREEN[0], y * SCREEN[1]) for y in (0.1, 0.5, 0.9) for x in (0.1, 0.5, 0.9)]


def look_at(x, y, n=30, noise=0.0, rng=None):
    """画面の (x, y) を見ている人の計測値をまねる。カメラは画面の上端中央、画面幅は 34 cm。"""
    a = (x / SCREEN[0] - 0.5) * 34 * 0.8 + 1.5
    b = y / SCREEN[1] * 19 * 0.6 + 4
    f = np.array([a + 0.004 * a * b, b + 0.01 * a * a, 0.34 - 0.006 * b, 0.5, 6.0])
    out = np.tile(f, (n, 1))
    if noise:
        out += rng.normal(0, noise, out.shape) * np.array([1, 1, 0.01, 0, 0])
    return out


def fit(noise=0.0, seed=0):
    rng = np.random.default_rng(seed)
    samples = [look_at(x, y, noise=noise, rng=rng) for x, y in POINTS]
    return GazeModel.fit(POINTS, samples, [np.full(30, 0.2) for _ in POINTS], SCREEN)


def mean_error(model):
    rng = np.random.default_rng(1)
    targets = rng.uniform([0.1, 0.1], [0.9, 0.9], (50, 2)) * SCREEN
    return np.mean([np.hypot(*(np.array(model.predict(look_at(*t, n=1)[0])) - t)) for t in targets])


def test_clean_calibration_is_accurate_between_the_points():
    assert mean_error(fit()) < 0.03 * SCREEN[0]


@pytest.mark.parametrize("seed", range(5))
def test_noisy_calibration_stays_usable(seed):
    assert mean_error(fit(noise=1.0, seed=seed)) < 0.06 * SCREEN[0]


def person(x, y, turn=(0.0, 0.0), rng=None):
    """画面の (x, y) を見ながら、顔を turn 度（右、下）だけ余分に向けた人の計測値。

    顔検出が測る目の角度は、実際より 3 割ほど小さい（CG の顔で測った値）。
    """
    right = math.atan((x / SCREEN[0] - 0.5) * 34.4 / 60)
    down = math.atan((1 + y / SCREEN[1] * 19.4) / 60)
    yaw = math.degrees(right) * 0.2 + turn[0] + rng.normal(0, 0.1)
    pitch = math.degrees(down) * 0.2 + turn[1] + rng.normal(0, 0.1)
    eye_right, eye_down = right - math.radians(yaw), down - math.radians(pitch)
    iris = 0.7 * 0.4 * np.sin([-eye_right, eye_down]) + rng.normal(0, 0.003, 2)
    return make_sample(landmarks(iris), rotation(pitch=pitch, yaw=yaw), CALM, 1280, 720).features


@pytest.mark.parametrize("seed", range(5))
def test_moving_only_the_head_hardly_moves_the_estimate(seed):
    rng = np.random.default_rng(seed)
    samples = [[person(x, y, rng=rng) for _ in range(20)] for x, y in POINTS]
    model = GazeModel.fit(POINTS, samples, [np.full(20, 0.2)] * 9, SCREEN)
    def estimate(turn):
        return np.mean([model.predict(person(960, 540, turn, rng)) for _ in range(20)], axis=0)
    for turn in ((3, 0), (-3, 0), (0, 3), (0, -3)):
        assert np.linalg.norm(estimate(turn) - estimate((0, 0))) < 0.08 * SCREEN[0]


def webcam(x, y, pitch=-3.0, slouch=0.0, n=40, rng=None):
    """本物のカメラでの記録に合わせた人。傾きも、点ごとのばらつきも、記録から求めた値。

    縦の目の動きは小さく検出される。下を見るとまぶたが下がり、左右の動きも小さく検出される。顔の上下の向き（pitch、度）と位置（slouch、cm）の値は
    座り方で変わるが、目の値はそれに合わせて変わらない。
    """
    rng = rng or np.random.default_rng(0)
    x, y = x / SCREEN[0] - 0.5, y / SCREEN[1] - 0.5
    opening = 0.325 - 0.07 * y
    f = [20 * x * opening / 0.325 - 1 + rng.normal(0, 0.5), 4.4 * y - 3 + rng.normal(0, 0.35), opening + rng.normal(0, 0.007),
         0.1, 6.4 + slouch + 36.5 * math.tan(math.radians(pitch))]
    return np.tile(f, (n, 1)) + rng.normal(0, 1, (n, 5)) * (0.15, 0.1, 0.002, 0.03, 0.05)


@pytest.mark.parametrize("pitch, slouch", [(-3, 0), (-1, 0.4), (-0.5, 1), (-5, -0.5)])
def test_sitting_differently_after_the_calibration_does_not_shift_the_estimate(pitch, slouch):
    """実際の記録では、調整のあとに顔の上下の値が 2 度変わっただけで、推定が約 14 cm ずれた。"""
    gaps = []
    for seed in range(20):
        rng = np.random.default_rng(seed)
        calibration = [webcam(*p, pitch=-3 + rng.normal(0, 0.35), rng=rng) for p in POINTS]
        model = GazeModel.fit(POINTS, calibration, [np.full(40, 0.2)] * 9, SCREEN)
        targets = rng.uniform([0.05, 0.05], [0.95, 0.95], (24, 2)) * SCREEN
        gaps.append(np.median([math.dist(np.mean([model.predict(f) for f in webcam(*t, pitch, slouch, 10, rng)], axis=0), t)
                               for t in targets]) / SCREEN[0] * 34)
    assert np.median(gaps) < 2.5 and max(gaps) < 5      # cm


def test_half_hidden_eyes_do_not_pull_the_estimate_to_the_middle():
    """下を見るとまぶたで目が隠れ、左右の動きが 3 割ほど小さく検出される（実際の記録でも、CG の顔でも同じ）。"""
    def lowered(x, y):
        opening = 0.37 - 0.1 * y / SCREEN[1]
        return np.array([[-1 + 60 * (x / SCREEN[0] - 0.5) * opening, 4.4 * y / SCREEN[1] - 5, opening, 0.1, 4.5]] * 10)
    model = GazeModel.fit(POINTS, [lowered(*p) for p in POINTS], [np.full(10, 0.2)] * 9, SCREEN)
    for x in (150, 1770):
        for y in (100, 1000):
            assert abs(model.predict(lowered(x, y)[0])[0] - x) < 0.02 * SCREEN[0], (x, y)


@pytest.mark.parametrize("arrive, leave", [(0, 45), (4, 45), (0, 24), (3, 28), (12, 45)])
def test_only_the_time_spent_on_the_dot_is_used(arrive, leave):
    """点に着く前と、計測が終わる前に画面の中央へ目を戻したあとは使わない。"""
    rng = np.random.default_rng(0)
    dot, center = webcam(154, 86, n=45, rng=rng), webcam(960, 540, n=45, rng=rng)
    seen = center.copy()
    seen[arrive:leave] = dot[arrive:leave]
    part = steady(seen)
    assert arrive <= part.start + 2 and part.stop - 2 <= leave      # 境目の 2 コマまでは混ざってよい
    assert part.stop - part.start >= leave - arrive - 4


def test_leaving_up_and_down_is_noticed_too():
    rng = np.random.default_rng(0)
    seen = np.concatenate([webcam(960, 86, n=30, rng=rng), webcam(960, 540, n=15, rng=rng)])
    assert steady(seen).stop <= 32


@pytest.mark.parametrize("noise", [0.0, 0.3, 1.0])
def test_a_shaky_picture_is_not_mistaken_for_eye_movements(noise):
    part = steady(look_at(960, 540, n=45, noise=noise, rng=np.random.default_rng(0)))
    assert part.stop - part.start >= 30


def test_reported_error_grows_when_the_user_did_not_look_at_the_points():
    rng = np.random.default_rng(0)
    order = rng.permutation(9)
    samples = [look_at(*POINTS[i]) for i in order]
    bad = GazeModel.fit(POINTS, samples, [np.full(30, 0.2)] * 9, SCREEN)
    assert bad.error > 0.2 * SCREEN[0] > 3 * fit().error


def test_reported_error_is_close_to_what_the_user_will_see():
    told, seen = [], []
    for seed in range(20):
        rng = np.random.default_rng(seed)
        model = GazeModel.fit(POINTS, [webcam(*p, rng=rng) for p in POINTS], [np.full(40, 0.2)] * 9, SCREEN)
        targets = rng.uniform([0.05, 0.05], [0.95, 0.95], (24, 2)) * SCREEN
        told.append(model.error)
        seen += [math.dist(np.mean([model.predict(f) for f in webcam(*t, n=10, rng=rng)], axis=0), t) for t in targets]
    assert np.mean(told) == pytest.approx(np.mean(seen), rel=0.15)


def test_prediction_never_leaves_the_screen():
    model = fit()
    for f in (np.full(5, 1e3), np.full(5, -1e3)):
        x, y = model.predict(f)
        assert 0 <= x <= SCREEN[0] - 1 and 0 <= y <= SCREEN[1] - 1


def test_closed_eyes_are_told_apart_from_looking_down():
    samples = [look_at(x, y) for x, y in POINTS]
    blink = [np.full(30, 0.5 if y > 900 else 0.2) for _, y in POINTS]
    model = GazeModel.fit(POINTS, samples, blink, SCREEN)
    down = look_at(960, 1070, n=1)[0]
    assert not model.eyes_closed(down, 0.5)
    assert model.eyes_closed(down, 0.8)               # まばたきの値だけが高い
    shut = down.copy()
    shut[2] = 0.05
    assert model.eyes_closed(shut, 0.5)               # 目の開きだけが小さい


def test_save_and_load_give_the_same_prediction(tmp_path):
    model, path = fit(), tmp_path / "設定" / "calibration.json"
    model.save(path)
    loaded = GazeModel.load(path, SCREEN)
    f = look_at(700, 300, n=1)[0]
    assert loaded.predict(f) == pytest.approx(model.predict(f))
    assert (loaded.blink_limit, loaded.opening_limit) == pytest.approx((model.blink_limit, model.opening_limit))
    assert loaded.error == pytest.approx(model.error)


def test_load_returns_none_when_the_file_cannot_be_used(tmp_path):
    path = tmp_path / "calibration.json"
    assert GazeModel.load(path, SCREEN) is None
    fit().save(path)
    good = json.loads(path.read_text(encoding="utf-8"))
    assert GazeModel.load(path, (2560, 1440)) is None
    broken = [
        "{途中で切れた", "[]", "null", "{}",
        json.dumps({k: v for k, v in good.items() if k != "weights"}),
        json.dumps({**good, "weights": [[1, 2], [3, 4]]}),
        json.dumps({**good, "mean": "abc"}),
        json.dumps({**good, "scale": [float("nan")] * len(good["scale"])}),
        json.dumps({**good, "version": 0}),
    ]
    for text in broken:
        path.write_text(text, encoding="utf-8")
        assert GazeModel.load(path, SCREEN) is None, text[:60]
