"""ずれの原因を調べるための記録。調整と測定の間の計測値を、数字だけで残す（映像は含まない）。--record を付けたときだけ使う。"""
import csv
import time

COLUMNS = ("time", "kind", "target_x", "target_y", "elapsed", "right", "down", "opening", "yaw", "pitch", "blink",
           "head_right", "head_down", "head_distance", *(f"p{i}{axis}" for i in range(10) for axis in "xy"))


class Recorder:
    def __init__(self, file):
        self.file, self.rows = file, []

    def add(self, kind, target, elapsed, sample):
        eye_right, eye_down, opening, face_right, face_down = sample.features
        numbers = (eye_right + face_right, eye_down + face_down, opening, sample.yaw, sample.pitch, sample.blink, *sample.head, *sample.eye_points.ravel())
        self.rows.append((f"{time.time():.3f}", kind, round(target[0]), round(target[1]), f"{elapsed:.3f}",
                          *(f"{number:.5g}" for number in numbers)))

    def save(self):
        """たまった分をファイルへ書き足す。"""
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            new = not self.file.exists()
            with self.file.open("a", encoding="utf-8", newline="") as out:
                writer = csv.writer(out)
                if new:
                    writer.writerow(COLUMNS)
                writer.writerows(self.rows)
        except OSError:
            return
        self.rows = []
