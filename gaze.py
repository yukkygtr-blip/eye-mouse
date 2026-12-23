"""顔の計測値から、画面のどこを見ているかを推定する。

使う計測値は「視線の先（右・下）」と「目の開き」の 3 つだけにしている。顔検出が出す「目の左右・上下の向き」や
2 乗の項を加えると、調整した点の上では合うが、頭を少し動かしただけで推定が大きくずれた。
"""
import json
import math
import os
from pathlib import Path

import numpy as np

VERSION = 1
OPENING = 2                              # 計測値のうち、目の開きの位置
SIZE = 3                                 # 計測値の数
RIDGES = (0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0)


def _solve(x, y, ridge):
    x = np.column_stack([np.ones(len(x)), x])
    penalty = np.diag([0.0] + [ridge] * (x.shape[1] - 1))
    return np.linalg.solve(x.T @ x + penalty, x.T @ y)


def _apply(x, weights):
    return weights[0] + x @ weights[1:]


class GazeModel:
    def __init__(self, low, high, mean, scale, weights, error, blink_limit, opening_limit, screen):
        self.low, self.high, self.mean, self.scale, self.weights = low, high, mean, scale, weights
        self.error, self.blink_limit, self.opening_limit = error, blink_limit, opening_limit
        self.screen = tuple(screen)

    @classmethod
    def fit(cls, points, samples, blink, screen):
        """points[i] を見ていたときの計測値 samples[i]（n 行 3 列）とまばたきの値 blink[i] から作る。"""
        rows, calm, openings = [], [], []
        for features, closed in zip(samples, blink):
            features, closed = np.asarray(features, float), np.asarray(closed, float)
            keep = closed <= np.median(closed) + 0.15
            rows.append(np.median(features[keep], axis=0))
            calm.append(closed[keep])
            openings.append(features[keep, OPENING])
        raw, target = np.array(rows), np.array(points, float)

        margin = 0.25 * np.ptp(raw, axis=0) + 1e-6
        mean, scale = raw.mean(axis=0), raw.std(axis=0) + 1e-6
        x = (raw - mean) / scale

        def left_out_error(ridge):
            errors = []
            for i in range(len(x)):
                rest = np.arange(len(x)) != i
                miss = _apply(x[i], _solve(x[rest], target[rest], ridge)) - target[i]
                errors.append(math.hypot(*miss))
            return float(np.mean(errors))

        weights = _solve(x, target, min(RIDGES, key=left_out_error))
        # 除いた点でのずれは画面の端への予測になり、使用中より悪く出る。利用者には、調整した点でのずれを示す
        error = float(np.linalg.norm(_apply(x, weights) - target, axis=1).mean())
        # 画面の下のほうを見ると、目を閉じなくてもまぶたが下がる。その分の余裕を取る
        blink_limit = float(np.clip(np.percentile(np.concatenate(calm), 95) + 0.15, 0.45, 0.85))
        opening_limit = 0.65 * float(np.percentile(np.concatenate(openings), 5))
        return cls(raw.min(axis=0) - margin, raw.max(axis=0) + margin, mean, scale,
                   weights, error, blink_limit, opening_limit, screen)

    def predict(self, features):
        f = np.clip(np.asarray(features, float), self.low, self.high)
        x, y = _apply((f - self.mean) / self.scale, self.weights)
        width, height = self.screen
        return float(np.clip(x, 0, width - 1)), float(np.clip(y, 0, height - 1))

    def eyes_closed(self, features, blink):
        return bool(blink > self.blink_limit or features[OPENING] < self.opening_limit)

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"version": VERSION, "screen": list(self.screen), "error": self.error,
                "blink_limit": self.blink_limit, "opening_limit": self.opening_limit}
        data.update({k: getattr(self, k).tolist() for k in ("low", "high", "mean", "scale", "weights")})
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
            shapes = {**dict.fromkeys(("low", "high", "mean", "scale"), (SIZE,)), "weights": (SIZE + 1, 2)}
            arrays = {k: np.array(data[k], dtype=float) for k in shapes}
            numbers = {k: float(data[k]) for k in ("error", "blink_limit", "opening_limit")}
        except (OSError, ValueError, TypeError, KeyError):
            return None
        if any(arrays[k].shape != shape or not np.isfinite(arrays[k]).all() for k, shape in shapes.items()):
            return None
        if not np.isfinite(list(numbers.values())).all() or not (arrays["scale"] > 0).all():
            return None
        return cls(**arrays, **numbers, screen=screen)
