"""Windows だけで使う部分。同じ名前の関数とクラスが mac.py にもある。開発時は Linux でも動く。"""
import sys
import time

from shortcut import Shortcuts

WINDOWS = sys.platform == "win32"


class Pointer:
    def __init__(self):
        from pynput.mouse import Button, Controller
        self._mouse, self._left = Controller(), Button.left

    def position(self):
        x, y = self._mouse.position
        return int(x), int(y)

    def move(self, position):
        self._mouse.position = position

    def click(self):
        self._mouse.click(self._left)


class Hotkeys(Shortcuts):
    """どのアプリを使っていても、F9、Shift+F9、Ctrl+Alt を受け付ける。ほかのキーは、何が押されたかを見ずに捨てる。"""

    def __init__(self):
        from pynput.keyboard import Key, Listener
        super().__init__()
        self._names = {Key.f9: "f9", Key.alt_gr: "alt"}
        for name in ("ctrl", "alt", "shift"):
            self._names.update({getattr(Key, name + side): name for side in ("", "_l", "_r")})
        self._listener = Listener(on_press=lambda key: self.press(self._names.get(key, "other"), time.monotonic()),
                                  on_release=lambda key: self.release(self._names.get(key, "other"), time.monotonic()))
        self._listener.start()

    def close(self):
        self._listener.stop()


def use_real_pixels():
    """画面の拡大率（125% など）に関係なく、実際のピクセルで位置を扱う。窓を作る前に呼ぶ。"""
    if WINDOWS:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()


def screen_size():
    if WINDOWS:
        import ctypes
        metrics = ctypes.windll.user32.GetSystemMetrics
        return metrics(0), metrics(1)
    from Xlib import display    # 開発時の確認用（pynput と一緒に入る）
    screen = display.Display().screen()
    return screen.width_in_pixels, screen.height_in_pixels


def screen_width_cm():
    """画面の実際の横幅。わからなければ 0。"""
    if WINDOWS:
        import ctypes
        user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
        user32.GetDC.restype = ctypes.c_void_p
        context = ctypes.c_void_p(user32.GetDC(None))
        millimeters = gdi32.GetDeviceCaps(context, 4)    # HORZSIZE
        user32.ReleaseDC(None, context)
        return millimeters / 10
    from Xlib import display
    return display.Display().screen().width_in_mms / 10


def window_area(title, screen):
    return (0, 0, *screen)


# --- Mac でだけ必要になること ---

def may_control():
    return True


def wait_for_camera():
    return False


def stay_awake():
    pass


def show_app(visible):
    pass
