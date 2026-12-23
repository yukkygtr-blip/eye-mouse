"""One Euro フィルター。止まっているときは強く、速く動くときは弱くならす。"""
import math

import numpy as np


def _alpha(cutoff, dt):
    return 1.0 / (1.0 + 1.0 / (2 * math.pi * cutoff * dt))


class OneEuro:
    def __init__(self, min_cutoff, beta, speed_cutoff=1.0):
        self.min_cutoff, self.beta, self.speed_cutoff = min_cutoff, beta, speed_cutoff
        self.reset()

    def reset(self):
        self._t = self._value = self._speed = None

    def __call__(self, t, value):
        value = np.asarray(value, dtype=float)
        if self._t is None:
            self._t, self._value, self._speed = t, value, np.zeros_like(value)
            return value
        dt = t - self._t
        if dt <= 0:
            return self._value
        a = _alpha(self.speed_cutoff, dt)
        self._speed = a * (value - self._value) / dt + (1 - a) * self._speed
        a = _alpha(self.min_cutoff + self.beta * float(np.linalg.norm(self._speed)), dt)
        self._value = a * value + (1 - a) * self._value
        self._t = t
        return self._value
