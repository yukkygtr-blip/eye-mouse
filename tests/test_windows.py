import ctypes

import pytest

import windows


@pytest.mark.parametrize("millimeters, centimeters", [(344, 34.4), (0, 0.0)])
def test_the_real_width_of_the_screen_on_windows(monkeypatch, millimeters, centimeters):
    released = []

    class User32:
        def __init__(self):
            self.GetDC = lambda window: 7
            self.ReleaseDC = lambda window, context: released.append(context.value)

    class Gdi32:
        def __init__(self):
            self.GetDeviceCaps = lambda context, item: {(7, 4): millimeters}[context.value, item]

    monkeypatch.setattr(windows, "WINDOWS", True)
    monkeypatch.setattr(ctypes, "WinDLL", {"user32": User32(), "gdi32": Gdi32()}.get, raising=False)
    # 本物と同じく、戻り値の型を指定できるようにする
    for name in ("user32", "gdi32"):
        library = ctypes.WinDLL(name)
        for key, value in list(vars(library).items()):
            setattr(library, key, SimpleFunction(value))
    assert windows.screen_width_cm() == centimeters
    assert released == [7]


class SimpleFunction:
    """ctypes の関数の代わり。restype を持てる。"""

    def __init__(self, call):
        self.call, self.restype = call, None

    def __call__(self, *values):
        return self.call(*values)
