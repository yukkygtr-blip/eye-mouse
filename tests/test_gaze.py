import json
import math

import numpy as np
import pytest

from gaze import GazeModel
from tests.test_tracker import CALM, landmarks, rotation
from tracker import make_sample

SCREEN = (1920, 1080)
POINTS = [(x * SCREEN[0], y * SCREEN[1]) for y in (0.1, 0.5, 0.9) for x in (0.1, 0.5, 0.9)]


def look_at(x, y, n=30, noise=0.0, rng=None):
    """画面の (x, y) を見ている人の計測値をまねる。カメラは画面の上端中央、画面幅は 34 cm。"""
    a = (x / SCREEN[0] - 0.5) * 34 * 0.8 + 1.5
    b = y / SCREEN[1] * 19 * 0.6 + 4
    f = np.array([a + 0.004 * a * b, b + 0.01 * a * a, 0.34 - 0.006 * b])
    out = np.tile(f, (n, 1))
    if noise:
        out += rng.normal(0, noise, out.shape) * np.array([1, 1, 0.01])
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


def test_reported_error_grows_when_the_user_did_not_look_at_the_points():
    rng = np.random.default_rng(0)
    order = rng.permutation(9)
    samples = [look_at(*POINTS[i]) for i in order]
    bad = GazeModel.fit(POINTS, samples, [np.full(30, 0.2)] * 9, SCREEN)
    assert bad.error > 0.2 * SCREEN[0] > 3 * fit().error


def test_reported_error_is_close_to_what_the_user_will_see():
    # 下を見るとまぶたで目が隠れ、左右の動きが小さく測られる（CG の顔で確認した傾向）
    rng = np.random.default_rng(1)
    def squinting(x, y, n):
        f = look_at(x, y, n=n, noise=1.0, rng=rng)
        f[:, 0] *= 1.3 - 0.7 * y / SCREEN[1]
        return f
    model = GazeModel.fit(POINTS, [squinting(*p, 30) for p in POINTS], [np.full(30, 0.2)] * 9, SCREEN)
    targets = rng.uniform([0.05, 0.05], [0.95, 0.95], (200, 2)) * SCREEN
    seen = np.mean([math.dist(model.predict(squinting(*t, 1)[0]), t) for t in targets])
    assert model.error == pytest.approx(seen, rel=0.3)


def test_prediction_never_leaves_the_screen():
    model = fit()
    for f in (np.full(3, 1e3), np.full(3, -1e3)):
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
