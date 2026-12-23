"""説明動画のカーソルの動きを、実際の CursorController で計算して timeline.<言語>.json に書き出す。

使い方: python timeline.py [ja|en]

利用者役の視線・頭の動き・キー操作だけを台本で与える。場面の時刻は scenes.<言語>.json で決める。視線の推定には、実際と同じくらいのずれを加える。
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from config import Settings              # noqa: E402
from controller import CursorController  # noqa: E402

LANG = sys.argv[1] if len(sys.argv) > 1 else "ja"
SCENES = json.loads((HERE / f"scenes.{LANG}.json").read_text(encoding="utf-8"))
TIMES = SCENES["times"]
FPS, START, END = 30, TIMES["live"] - 0.5, TIMES["end"]
SCREEN = (1920, 1080)
HEART = (1610, 485)

# 時刻, 見る場所, 視線の推定に加えるずれ（px）
LOOKS = [
    (0.0, (960, 540), (20, 10)),
    (TIMES["live"] + 0.9, (460, 360), (60, -40)),
    (TIMES["live"] + 3.6, (945, 745), (-50, 45)),
    (TIMES["head"] + 0.4, HEART, (-140, 70)),           # 約 3 cm のずれ。このあと顔で合わせる
    (TIMES["lost"] + 0.5, (1880, 40), (0, 0)),
    (TIMES["reset"] + 0.4, (960, 540), (70, 40)),
    (TIMES["rest"] + 0.6, (460, 745), (40, -30)),
    (TIMES["pause"] + 1.2, (1430, 360), (40, 40)),
    (TIMES["pause"] + 3.0, (945, 760), (30, 20)),
]
NOD_AT, NOD_DEPTH, NOD_TIME = TIMES["nod"], 14.0, 0.55
RESET_AT, PAUSE_AT, RESUME_AT = TIMES["reset"], TIMES["pause"], TIMES["resume"]

TURN = TIMES["turn"] + 1.9            # 顔を動かし始める時刻


def nod(t):
    s = (t - NOD_AT) / NOD_TIME
    return NOD_DEPTH * np.sin(np.pi * s) ** 2 if 0 <= s <= 1 else 0.0


def nudge(t):
    """微調整。ずれ (-140, +70) を打ち消す角度まで、ゆっくり右上へ向ける。"""
    per_degree = Settings().head_gain * SCREEN[0]
    share = np.interp(t, [TURN, TURN + 2.4], [0, 1]) * np.interp(t, [TIMES["lost"] + 0.3, TIMES["lost"] + 0.7], [1, 0])
    return 140 / per_degree * share, -70 / per_degree * share


def main():
    rng = np.random.default_rng(4)
    control, cursor, frames = CursorController(Settings(), SCREEN), (960, 540), []
    pressed = set()
    for i in range(int((END - START + 2) * FPS)):
        t = START - 2 + i / FPS          # 画面に出る前に 2 秒動かして、落ち着かせておく
        _, look, bias = [x for x in LOOKS if x[0] <= t][-1]
        yaw, pitch = nudge(t)
        pitch += nod(t)
        closed = any(0 <= t - b < 0.16 for b in SCENES["blinks"])
        for name, at, action in (("reset", RESET_AT, control.reset_position), ("pause", PAUSE_AT, control.toggle_pause),
                                 ("resume", RESUME_AT, control.toggle_pause)):
            if t >= at and name not in pressed:
                pressed.add(name)
                action()
        face = SimpleNamespace(yaw=yaw + rng.normal(0, 0.05), pitch=pitch + rng.normal(0, 0.05))
        gaze = np.clip(np.add(look, bias) + rng.normal(0, 8, 2) + (0, 15 * nod(t)), 0, np.array(SCREEN) - 1)
        action = control.update(t, face, tuple(gaze), closed, cursor)
        if action.move:
            cursor = action.move
            control.note_position(cursor)
        if t >= START - 1e-6:
            frames.append({"look": look, "yaw": round(yaw, 2), "pitch": round(pitch, 2), "closed": closed,
                           "cursor": cursor, "mode": action.mode, "click": action.click})
    marks = {"start": START, "fps": FPS, "heart": HEART, "turn": TURN}
    (HERE / f"timeline.{LANG}.json").write_text(json.dumps({"marks": marks, "frames": frames}), encoding="utf-8")

    at = lambda t: frames[int((t - START) * FPS)]
    clicks = [(round(START + i / FPS, 2), f["cursor"]) for i, f in enumerate(frames) if f["click"]]
    for name in ("head", "turn", "nodding", "reset", "rest", "pause", "resume", "end"):
        t = TIMES[name] - 0.1
        print(name, at(t)["cursor"], at(t)["mode"], "looking at", at(t)["look"])
    print("clicks", clicks, "heart", HEART)


if __name__ == "__main__":
    main()
