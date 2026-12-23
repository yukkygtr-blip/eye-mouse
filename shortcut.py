"""どのアプリを使っていても効くキー操作を見分ける。"""
import threading


class CtrlAlt:
    """ほかのキーも押したとき（Ctrl+Alt+Delete など）は、別のショートカットなので反応しない。"""

    LIMIT = 2.0    # 押した記録がこれより古ければ捨てる。離したことが伝わらない場合があるため

    def __init__(self):
        self._seen = {}
        self._spoiled = False

    def press(self, name, t):
        """name は "ctrl" / "alt" / "other"。押しっぱなしの繰り返しもここへ届く。"""
        if all(t - seen > self.LIMIT for seen in self._seen.values()):
            self._seen.clear()
            self._spoiled = False
        if name == "other":
            self._spoiled = True
        else:
            self._seen[name] = t
        return False

    def release(self, name, t):
        """Ctrl と Alt だけを押して離した瞬間に、一度だけ True を返す。"""
        together = len(self._seen) == 2 and abs(self._seen["ctrl"] - self._seen["alt"]) <= self.LIMIT
        if self._seen.pop(name, None) is None:
            return False
        return together and not self._spoiled


class F9:
    """F9 だけなら一時停止、Shift と一緒なら確認画面を隠す・出す。押しっぱなしは 1 回と数える。"""

    LIMIT = 2.0    # Shift を押した記録がこれより古ければ捨てる。離したことが伝わらない場合があるため

    def __init__(self):
        self._down = False
        self._shift = float("-inf")

    def press(self, name, t):
        """F9 が押された瞬間に、一度だけ "pause" か "window" を返す。"""
        if name == "shift":
            self._shift = t
        if name != "f9" or self._down:
            return ""
        self._down = True
        return "window" if t - self._shift <= self.LIMIT else "pause"

    def release(self, name, t):
        if name == "shift":
            self._shift = float("-inf")
        if name == "f9":
            self._down = False
        return ""


class Shortcuts:
    """押した・離したキーの名前を受け取って、どの操作が求められたかを覚えておく。

    名前は "f9" / "ctrl" / "alt" / "shift" / "other"。キーの監視とは別のところから読み取れる。
    """

    def __init__(self):
        self._f9, self._ctrl_alt = F9(), CtrlAlt()
        self._pause, self._window, self._reset = threading.Event(), threading.Event(), threading.Event()

    def press(self, name, t):
        meaning = self._f9.press(name, t)
        if meaning:
            (self._window if meaning == "window" else self._pause).set()
        self._ctrl_alt.press(name if name in ("ctrl", "alt") else "other", t)

    def release(self, name, t):
        self._f9.release(name, t)
        if self._ctrl_alt.release(name, t):
            self._reset.set()

    @staticmethod
    def _take(event):
        pressed = event.is_set()
        event.clear()
        return pressed

    def pause_pressed(self):
        return self._take(self._pause)

    def window_pressed(self):
        return self._take(self._window)

    def reset_pressed(self):
        return self._take(self._reset)
