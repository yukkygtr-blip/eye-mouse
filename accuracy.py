"""視線の推定が実際の場所からどれだけずれているかを、目から見た角度で求める。窓やカメラには触れない。"""
import csv
import math
import time
from dataclasses import dataclass

import numpy as np

COLUMNS, ROWS, EDGE = 6, 4, 0.05
COUNT = COLUMNS * ROWS


@dataclass(frozen=True)
class Setup:
    screen: tuple[int, int]    # px
    distance: float            # 目から画面までの距離（cm）
    width: float               # 画面の横幅（cm）

    def cm(self, a, b):
        return math.dist(a, b) * self.width / self.screen[0]

    def angle(self, a, b):
        """画面の中央の正面にある目から見た、2 つの位置の間の角度（度）。"""
        scale, center = self.width / self.screen[0], np.array(self.screen) / 2
        a, b = (np.append((np.array(p, float) - center) * scale, self.distance) for p in (a, b))
        return math.degrees(math.atan2(np.linalg.norm(np.cross(a, b)), a @ b))


@dataclass(frozen=True)
class Result:
    median_deg: float
    p90_deg: float
    spread_deg: float    # 見つめている間のゆれ（中央値）
    median_cm: float
    p90_cm: float
    dots: tuple          # 測れた点の (見つめた場所, 推定された場所の平均)
    shown: int

    @property
    def measured(self):
        return len(self.dots)


def spots(rng):
    """点を出す位置（画面の幅と高さに対する割合）。画面を 24 に区切り、それぞれの中のどこかに 1 つずつ、ばらばらの順に出す。"""
    cells = [(column, row) for row in range(ROWS) for column in range(COLUMNS)]
    room = 1 - 2 * EDGE
    return [(EDGE + room * (cells[i][0] + rng.uniform()) / COLUMNS, EDGE + room * (cells[i][1] + rng.uniform()) / ROWS)
            for i in rng.permutation(COUNT)]


def summarize(seen, setup):
    """seen は点ごとの (見つめた場所, 推定された場所の並び, 目を閉じていたかの並び)。測れた点が半分に満たなければ None。"""
    dots, spreads = [], []
    for target, guesses, closed in seen:
        guesses = np.array(guesses, float)[~np.array(closed, bool)]
        if len(guesses) == 0:
            continue
        middle = guesses.mean(axis=0)
        dots.append((tuple(target), tuple(middle)))
        spreads.append(math.sqrt(np.mean([setup.angle(middle, g) ** 2 for g in guesses])))
    if len(dots) < len(seen) / 2:
        return None
    degrees, cm = [setup.angle(*d) for d in dots], [setup.cm(*d) for d in dots]
    return Result(float(np.median(degrees)), float(np.percentile(degrees, 90)), float(np.median(spreads)),
                  float(np.median(cm)), float(np.percentile(cm, 90)), tuple(dots), len(seen))


def save(file, result, setup, calibrated, now):
    """結果を 1 行書き足す。調整してからの時間も残すので、調整がどのくらい長持ちするかを比べられる。"""
    row = {"time": time.strftime("%Y-%m-%d %H:%M", time.localtime(now)),
           "hours_since_calibration": f"{(now - calibrated) / 3600:.1f}", "dots": result.measured,
           "median_deg": f"{result.median_deg:.2f}", "p90_deg": f"{result.p90_deg:.2f}", "spread_deg": f"{result.spread_deg:.2f}",
           "median_cm": f"{result.median_cm:.2f}", "p90_cm": f"{result.p90_cm:.2f}",
           "distance_cm": f"{setup.distance:.0f}", "screen_width_cm": f"{setup.width:.1f}"}
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        new = not file.exists()
        with file.open("a", encoding="utf-8", newline="") as out:
            writer = csv.DictWriter(out, row)
            if new:
                writer.writeheader()
            writer.writerow(row)
    except OSError:
        return False
    return True
