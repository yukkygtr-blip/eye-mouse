"""視線・頭の角度・実際のマウスの位置から、カーソルをどこへ動かし、いつクリックするかを決める。

カメラや画面には触れず、時刻もすべて引数で受け取る。
"""
import math
from collections import deque
from dataclasses import dataclass

import numpy as np

from nod import NodDetector, NodEvent
from smoothing import OneEuro


SPEEDS = range(1, 10)
NORMAL_SPEED = 5


@dataclass(frozen=True)
class Action:
    move: tuple[int, int] | None = None
    click: bool = False
    mode: str = "gaze"    # gaze / fine / nod / blink / manual / no_face / reset / paused


class CursorController:
    HISTORY = 2.0         # カーソル位置を覚えておく時間
    SETTLE_SPAN = 0.2     # 視線が落ち着いたかを見る間隔
    STICKY = 1.5          # これより小さい微調整は無視して、カーソルを止めておく（px）

    def __init__(self, settings, screen):
        self.s = settings
        self.limit = np.array(screen, float) - 1
        self.width = screen[0]
        self.paused = False
        self._reset_requested = False
        self.set_speed(NORMAL_SPEED)
        self._nod = NodDetector(settings)
        self._gaze_filter = OneEuro(settings.gaze_min_cutoff, settings.gaze_beta)
        self._head_filter = OneEuro(settings.head_min_cutoff, settings.head_beta)
        self._position = None          # なめらかにした、カーソルのあるべき位置
        self._known = None             # 最後に読み取った、実際のカーソル位置
        self._last_time = None
        self._last_face = None
        self._manual_until = float("-inf")
        self._after_manual = False
        self._trail = deque()         # 最近のカーソル位置。うなずく直前の位置を調べるのに使う
        self._acquire()

    def toggle_pause(self):
        self.paused = not self.paused
        self._known = self._position = None    # 休んでいる間に、カーソルは別の場所へ動いているかもしれない
        self._after_manual = False
        self._acquire()

    def reset_position(self):
        """次の update で、カーソルを画面の中央へ戻す。一時停止中でも、顔が見えなくても戻す。"""
        self._reset_requested = True

    def set_speed(self, level):
        """カーソルの速さを 1（遅い）〜 9（速い）で選ぶ。視線での移動と、顔での微調整の両方に効く。"""
        factor = self.s.speed_step ** (level - NORMAL_SPEED)
        self._head_gain = self.s.head_gain * factor
        self._glide_time = self.s.glide_time / factor
        self._held = True    # 今の位置を基準にし直して、変えた瞬間にカーソルが動かないようにする

    def note_position(self, position):
        self._known = tuple(position)

    def update(self, t, face, gaze, eyes_closed, actual):
        if self._reset_requested:
            return self._return_to_center(t)
        if self.paused:
            return Action(mode="paused")
        dt = 0.0 if self._last_time is None else max(0.0, t - self._last_time)
        self._last_time = t
        moved_by_hand = self._check_real_mouse(t, actual)

        if face is None:
            return Action(mode="manual" if moved_by_hand else "no_face")
        if self._last_face is not None and t - self._last_face > self.s.face_lost:
            self._acquire()
        self._last_face = t

        head = self._head_filter(t, (face.yaw, face.pitch))
        if not eyes_closed and not self._nod.active:
            self._gaze = self._gaze_filter(t, gaze)

        if moved_by_hand:
            self._nod.reset()
            self._trail.clear()
            return Action(mode="manual")
        if self._after_manual:
            self._after_manual = False
            if self._gaze is not None:
                self._enter_fine(self._position, head)

        action = self._handle_nod(t, face, head)
        if action is None and (eyes_closed or t < self._hold_until or self._gaze is None):
            if eyes_closed:
                self._hold_until = max(self._hold_until, t + self.s.after_blink)
            self._held = True
            action = Action(mode="reset" if self._stay else "blink")
        if action is None:
            action = self._steer(t, dt, head)
        self._remember(t)
        return action

    # --- 場面ごとの処理 ---

    def _acquire(self):
        """視線の位置へカーソルを移すところから始め直す。"""
        self._nod.reset()
        self._trail.clear()
        self._gaze_filter.reset()
        self._head_filter.reset()
        self._gaze = None
        self._mode = "gaze"
        self._mode_since = None
        self._far_since = None
        self._gaze_trail = deque()
        self._hold_until = float("-inf")
        self._held = False
        self._stay = False            # 視線へ向かわず、今の位置から微調整を始める

    def _return_to_center(self, t):
        self._reset_requested = False
        self._acquire()
        self._position = (self.limit + 1) / 2
        self._manual_until = float("-inf")
        self._after_manual = False
        self._last_time = t
        self._hold_until = t + self.s.reset_hold
        self._stay = True
        return Action(move=self._pixel(), mode="reset")

    def _check_real_mouse(self, t, actual):
        if actual is None:
            return False
        if self._known is not None and math.dist(actual, self._known) > self.s.manual_distance:
            self._manual_until = t + self.s.manual_hold
            self._after_manual = True
        self._known = tuple(actual)
        if self._position is None or t < self._manual_until or self._after_manual:
            self._position = np.array(actual, float)
        return t < self._manual_until

    def _handle_nod(self, t, face, head):
        event = self._nod.update(t, face.pitch, face.yaw)
        if event is NodEvent.STARTED:
            self._position = self._position_at(self._nod.onset - self.s.click_lookback)
            return Action(move=self._pixel(), mode="nod")
        if event is NodEvent.NOD:
            self._hold_until = t + self.s.after_nod
            self._held = True
            if self._mode == "gaze" and self._gaze is not None:
                self._enter_fine(self._position, head)
            return Action(move=self._pixel(), click=True, mode="nod")
        return Action(mode="nod") if self._nod.active else None

    def _steer(self, t, dt, head):
        if self._stay:
            self._stay = False
            self._enter_fine(self._position, head)
        if self._held:
            # 止めていた間の頭の動きは、カーソルに反映しない
            self._held = False
            self._base, self._head_ref = self._position.copy(), head
            self._last_head = head
            self._far_since = None
            self._mode_since = None    # 視線が落ち着いたかどうかは、動き出してから見直す
        if self._mode == "fine":
            self._forgive_drift(head)
            self._check_jump(t)
        if self._mode == "gaze":
            target = self._gaze
            self._check_settled(t, head)
        else:
            wanted = self._base + self._head_gain * self.width * (head - self._head_ref)
            target = np.clip(wanted, 0, self.limit)
            self._base = self._base + target - wanted    # 端で押し続けた分は、ためこまない
            at_edge = (target != wanted).any()
            if not at_edge and np.abs(target - self._position).max() < self.STICKY:
                target = self._position
        share = 1 - math.exp(-dt / self._glide_time)
        self._position = np.clip(self._position + share * (target - self._position), 0, self.limit)
        pixel = self._pixel()
        return Action(move=pixel if pixel != self._known else None, mode=self._mode)

    def _forgive_drift(self, head):
        """頭の動きに引きずられた推定のずれを、視線の移動とまちがえないようにする。"""
        allowed = self.s.jump_per_degree * self.width * np.linalg.norm(head - self._last_head)
        self._last_head = head
        drift = self._gaze - self._gaze_ref
        distance = np.linalg.norm(drift)
        if distance > 0:
            self._gaze_ref = self._gaze_ref + drift * min(1.0, allowed / distance)

    def _check_jump(self, t):
        if np.linalg.norm(self._gaze - self._gaze_ref) <= self.s.jump_radius * self.width:
            self._far_since = None
        elif self._far_since is None:
            self._far_since = t
        elif t - self._far_since >= self.s.jump_hold:
            self._mode, self._mode_since = "gaze", None

    def _check_settled(self, t, head):
        if self._mode_since is None:
            self._mode_since = t
            self._gaze_trail.clear()
        self._gaze_trail.append((t, self._gaze))
        while t - self._gaze_trail[0][0] > self.SETTLE_SPAN * 1.5:
            self._gaze_trail.popleft()
        elapsed = t - self._mode_since
        drift = np.linalg.norm(self._gaze - self._gaze_trail[0][1])
        calm = elapsed >= self.SETTLE_SPAN and drift < self.s.settle_radius * self.width
        if calm or elapsed >= self.s.settle_max:
            self._enter_fine(self._gaze, head)

    def _enter_fine(self, base, head):
        self._mode = "fine"
        self._base, self._head_ref, self._gaze_ref = np.array(base, float), head, self._gaze
        self._last_head = head
        self._far_since = None

    # --- 位置の記録 ---

    def _pixel(self):
        x, y = np.rint(self._position).astype(int)
        return int(x), int(y)

    def _remember(self, t):
        self._trail.append((t, self._position))
        while t - self._trail[0][0] > self.HISTORY:
            self._trail.popleft()

    def _position_at(self, t):
        earlier = [p for when, p in self._trail if when <= t]
        return (earlier[-1] if earlier else self._trail[0][1] if self._trail else self._position).copy()
