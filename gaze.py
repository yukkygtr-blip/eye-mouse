"""顔の計測値から、画面のどこを見ているかを推定する。

横は「目の左右の動き」、縦は「目の上下の動き」と「目の開き」だけから、9 つの点での調整で決める。
下を見るとまぶたで目が隠れ、左右の動きが小さく検出されるので、「目の開き」で割って補う。
「顔の向く先」は別に扱い、決まった割合で足す。目の動き、特に縦は実際よりずっと小さく検出されるので、調整で大きく拡大する。
顔の分まで一緒に拡大すると、座り方が変わって顔が 2 度傾いただけで、推定が約 14 cm ずれた。
"""
import json
import math
import os
from pathlib import Path

import numpy as np

VERSION = 2
OPENING = 2                              # 計測値のうち、目の開きの位置
SIZE = 3                                 # 計測値のうち、調整で重みを決める数（残りの 2 つは顔の向く先）
USED = ((0,), (1, OPENING))              # 横と縦の推定に使う計測値
FACE = (1.0, 0.5)                        # 顔の向く先を足す割合（横、縦）。縦の値は座り方でずれやすいので、半分にする
SCREEN_CM = 34.0                         # 画面の横幅がわからないとき
GLANCE = (2.0, 1.0)                      # これより大きく目が動いたら、別の場所を見たとみなす（右・下、cm）
RIDGES = (0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0)


def _solve(x, y, ridge):
    x = np.column_stack([np.ones(len(x)), x])
    penalty = np.diag([0.0] + [ridge] * (x.shape[1] - 1))
    return np.linalg.solve(x.T @ x + penalty, x.T @ y)


def _apply(x, weights):
    return weights[0] + x @ weights[1:]


def _unhide(eyes, ahead):
    """まぶたで隠れて小さく検出された左右の動きを、目の開きに応じて広げる。ahead は画面の中ほどを見たときの計測値。"""
    eyes = np.array(eyes, float)
    eyes[..., 0] = (eyes[..., 0] - ahead[0]) * ahead[OPENING] / np.maximum(eyes[..., OPENING], 0.01)
    return eyes


def steady(features):
    """点を見つめていた区間を slice で返す。点に着く前と、計測が終わる前にほかの場所へ目を移したあとを除く。"""
    eyes = np.asarray(features, float)[:, :2]
    if len(eyes) < 3:
        return slice(0, len(eyes))
    limits = np.maximum(GLANCE, 6 * np.median(np.abs(np.diff(eyes, axis=0)), axis=0))    # 映像が粗いときは、その分を許す
    around = np.lib.stride_tricks.sliding_window_view(np.pad(eyes, ((2, 2), (0, 0)), mode="edge"), 5, axis=0)
    calm, start, best = np.median(around, axis=2), 0, slice(0, 0)
    for stop in range(1, len(calm) + 1):
        while (np.ptp(calm[start:stop], axis=0) > limits).any():
            start += 1
        if stop - start > best.stop - best.start:
            best = slice(start, stop)
    return best


class GazeModel:
    def __init__(self, low, high, ahead, mean, scale, weights, face, error, blink_limit, opening_limit, screen):
        self.low, self.high, self.ahead = low, high, ahead
        self.mean, self.scale, self.weights, self.face = mean, scale, weights, face
        self.error, self.blink_limit, self.opening_limit = error, blink_limit, opening_limit
        self.screen = tuple(screen)

    @classmethod
    def fit(cls, points, samples, blink, screen, width=None):
        """points[i] を見ていたときの計測値 samples[i]（n 行 5 列）とまばたきの値 blink[i] から作る。width は画面の横幅（cm）。"""
        rows, calm, openings = [], [], []
        for features, closed in zip(samples, blink):
            features, closed = np.asarray(features, float), np.asarray(closed, float)
            keep = closed <= np.median(closed) + 0.15
            rows.append(np.median(features[keep], axis=0))
            calm.append(closed[keep])
            openings.append(features[keep, OPENING])
        rows = np.array(rows)
        face = np.array(FACE) * screen[0] / (width or SCREEN_CM)
        raw, target = rows[:, :SIZE], np.array(points, float) - rows[:, SIZE:] * face
        ahead = raw.mean(axis=0)

        margin = 0.25 * np.ptp(raw, axis=0) + 1e-6
        low, high = raw.min(axis=0) - margin, raw.max(axis=0) + margin
        raw = _unhide(raw, ahead)
        mean, scale = raw.mean(axis=0), raw.std(axis=0) + 1e-6
        x = (raw - mean) / scale

        def solve(x, target, ridge):
            weights = np.zeros((1 + SIZE, 2))
            for axis, used in enumerate(USED):
                weights[[0, *(1 + i for i in used)], axis] = _solve(x[:, used], target[:, axis], ridge)
            return weights

        def left_out_error(ridge):
            errors = []
            for i in range(len(x)):
                rest = np.arange(len(x)) != i
                miss = _apply(x[i], solve(x[rest], target[rest], ridge)) - target[i]
                errors.append(math.hypot(*miss))
            return float(np.mean(errors))

        weights = solve(x, target, min(RIDGES, key=left_out_error))
        # 除いた点でのずれは画面の端への予測になり、使用中より悪く出る。利用者には、調整した点でのずれを示す。
        # 同じ点に合わせたぶん小さく出るので、決めた重みの数に応じて戻す
        free = 1 - np.array([1 + len(used) for used in USED]) / len(x)
        error = float(np.linalg.norm((_apply(x, weights) - target) / np.sqrt(free), axis=1).mean())
        # 画面の下のほうを見ると、目を閉じなくてもまぶたが下がる。その分の余裕を取る
        blink_limit = float(np.clip(np.percentile(np.concatenate(calm), 95) + 0.15, 0.45, 0.85))
        opening_limit = 0.65 * float(np.percentile(np.concatenate(openings), 5))
        return cls(low, high, ahead, mean, scale, weights, face, error, blink_limit, opening_limit, screen)

    def predict(self, features):
        features = np.asarray(features, float)
        eyes = _unhide(np.clip(features[:SIZE], self.low, self.high), self.ahead)
        x, y = _apply((eyes - self.mean) / self.scale, self.weights) + features[SIZE:] * self.face
        width, height = self.screen
        return float(np.clip(x, 0, width - 1)), float(np.clip(y, 0, height - 1))

    def eyes_closed(self, features, blink):
        return bool(blink > self.blink_limit or features[OPENING] < self.opening_limit)

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"version": VERSION, "screen": list(self.screen), "error": self.error,
                "blink_limit": self.blink_limit, "opening_limit": self.opening_limit}
        data.update({k: getattr(self, k).tolist() for k in ("low", "high", "ahead", "mean", "scale", "weights", "face")})
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data), encoding="utf-8")
        os.replace(temporary, path)

    @classmethod
    def load(cls, path, screen):
        """使えない内容（壊れている、別の解像度など）なら None を返す。"""
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if data["version"] != VERSION or tuple(data["screen"]) != tuple(screen):
                return None
            shapes = {**dict.fromkeys(("low", "high", "ahead", "mean", "scale"), (SIZE,)), "weights": (SIZE + 1, 2), "face": (2,)}
            arrays = {k: np.array(data[k], dtype=float) for k in shapes}
            numbers = {k: float(data[k]) for k in ("error", "blink_limit", "opening_limit")}
        except (OSError, ValueError, TypeError, KeyError):
            return None
        if any(arrays[k].shape != shape or not np.isfinite(arrays[k]).all() for k, shape in shapes.items()):
            return None
        if not np.isfinite(list(numbers.values())).all() or not (arrays["scale"] > 0).all():
            return None
        return cls(**arrays, **numbers, screen=screen)
