"""頭の角度の変化から「うなずき」を見つける。"""
from collections import deque
from enum import Enum


class NodEvent(Enum):
    NONE = 0
    STARTED = 1      # うなずきかもしれない動きが始まった
    NOD = 2          # うなずきだった
    CANCELLED = 3    # うなずきではなかった


class NodDetector:
    LOOKBACK = 0.5    # 下を向き始めた時刻を、この範囲でさかのぼって探す
    SPEED_SPAN = 0.1  # 速さを測る間隔
    MAX_GAP = 0.25    # 計測がこれ以上途切れたら、続きの動きとはみなさない

    def __init__(self, settings):
        self.s = settings
        self.onset = 0.0
        self.reset()

    def reset(self):
        self.active = False
        self._samples = deque()
        self._rest_until = float("-inf")

    def update(self, t, pitch, yaw):
        if self._samples and t - self._samples[-1][0] > self.MAX_GAP:
            was_active, self.active = self.active, False
            self._samples.clear()
            self._samples.append((t, pitch, yaw))
            return NodEvent.CANCELLED if was_active else NodEvent.NONE
        self._samples.append((t, pitch, yaw))
        while t - self._samples[0][0] > self.LOOKBACK:
            self._samples.popleft()
        return self._follow(t, pitch, yaw) if self.active else self._look_for_start(t, pitch)

    def _look_for_start(self, t, pitch):
        if t < self._rest_until or self._speed(t, pitch) < self.s.nod_speed:
            return NodEvent.NONE
        lowest = min(p for _, p, _ in self._samples)
        if pitch - lowest < self.s.nod_start_depth:
            return NodEvent.NONE
        start = [x for x in self._samples if x[1] <= lowest + 0.7][-1]
        self.onset, self._base, self._yaw = start
        self._peak, self._peak_time = pitch, t
        self.active = True
        return NodEvent.STARTED

    def _speed(self, t, pitch):
        before = [x for x in self._samples if t - x[0] >= self.SPEED_SPAN * 0.8]
        if not before:
            return 0.0
        return (pitch - before[-1][1]) / (t - before[-1][0])

    def _follow(self, t, pitch, yaw):
        if pitch > self._peak:
            self._peak, self._peak_time = pitch, t
        depth = self._peak - self._base
        returned = pitch <= self._base + self.s.nod_return * depth
        sideways = abs(yaw - self._yaw) > 3 + 0.5 * depth
        too_long = t - self.onset > self.s.nod_max_time or t - self._peak_time > self.s.nod_hold
        if not (returned or sideways or too_long):
            return NodEvent.NONE
        self.active = False
        if returned and not sideways and not too_long and self.s.nod_depth <= depth <= self.s.nod_max_depth:
            self._rest_until = t + self.s.nod_rest
            return NodEvent.NOD
        self._samples.clear()
        return NodEvent.CANCELLED
