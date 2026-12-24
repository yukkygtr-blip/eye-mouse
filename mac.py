"""Mac だけで使う部分。同じ名前の関数とクラスが windows.py にもある。

位置と大きさの単位は、どれもポイント（Retina 画面では 1 ポイントが 2 ピクセル）。
"""
import threading
import time
from collections import deque

from language import text
from shortcut import Shortcuts

F9_KEY = 101
ASKING, ALLOWED = 0, 3    # カメラの許可の状態。0 は、まだ答えていない


def _quartz():
    import Quartz
    return Quartz


def _app():
    from AppKit import NSApplication
    return NSApplication.sharedApplication()


class Pointer:
    SETTLE = 0.1    # 送った移動が実際のカーソルに反映されるまで、これだけは待つ

    def __init__(self):
        self._q = q = _quartz()
        self._source = q.CGEventSourceCreate(q.kCGEventSourceStateCombinedSessionState)
        # 何もしないと、カーソルを動かすたびに、普通のマウスが 0.25 秒ずつ効かなくなる
        q.CGEventSourceSetLocalEventsSuppressionInterval(self._source, 0.0)
        self._recent = deque()    # 最近の (時刻, 位置)。最後が、送った移動先

    def position(self):
        spot = self._q.CGEventGetLocation(self._q.CGEventCreate(None))
        actual = int(spot.x), int(spot.y)
        while self._recent and time.monotonic() - self._recent[0][0] > self.SETTLE:
            self._recent.popleft()
        if any(max(abs(actual[0] - x), abs(actual[1] - y)) <= 1 for _, (x, y) in self._recent):
            return self._recent[-1][1]    # まだ反映の途中
        return actual

    def move(self, position):
        now = time.monotonic()
        self._recent += [(now, self.position()), (now, tuple(position))]
        self._post(self._q.kCGEventMouseMoved, position)

    def click(self):
        position = self.position()
        self._post(self._q.kCGEventLeftMouseDown, position, clicks=1)
        self._post(self._q.kCGEventLeftMouseUp, position, clicks=1)

    def _post(self, kind, position, clicks=0):
        event = self._q.CGEventCreateMouseEvent(self._source, kind, position, self._q.kCGMouseButtonLeft)
        if clicks:
            self._q.CGEventSetIntegerValueField(event, self._q.kCGMouseEventClickState, clicks)
        self._q.CGEventPost(self._q.kCGHIDEventTap, event)


class Hotkeys(Shortcuts):
    """どのアプリを使っていても、F9、Shift+F9、control+option を受け付ける。

    決まったキーの状態だけを、くり返し確かめる。ほかのキーは、押された回数だけを見て、何が押されたかは見ない。
    """

    INTERVAL = 0.01

    def __init__(self, watch=True):
        super().__init__()
        self._q = q = _quartz()
        self._masks = {"ctrl": q.kCGEventFlagMaskControl, "alt": q.kCGEventFlagMaskAlternate,
                       "shift": q.kCGEventFlagMaskShift, "other": q.kCGEventFlagMaskCommand}
        self._down, self._typed = set(), self._count()
        self._stop = threading.Event()
        if watch:
            threading.Thread(target=self._watch, daemon=True).start()

    def _count(self):
        return self._q.CGEventSourceCounterForEventType(self._q.kCGEventSourceStateCombinedSessionState,
                                                        self._q.kCGEventKeyDown)

    def _watch(self):
        while not self._stop.wait(self.INTERVAL):
            self.poll(time.monotonic())

    def poll(self, t):
        state = self._q.kCGEventSourceStateCombinedSessionState
        flags = self._q.CGEventSourceFlagsState(state)
        down = {name for name, mask in self._masks.items() if flags & mask}
        if self._q.CGEventSourceKeyState(state, F9_KEY):
            down.add("f9")
        typed = self._count()
        for name in sorted(self._down - down):
            self.release(name, t)
        for name in sorted(down, reverse=True):    # Shift を F9 より先に伝える
            self.press(name, t)
        if typed != self._typed:
            self.press("other", t)
        self._down, self._typed = down, typed

    def close(self):
        self._stop.set()


def use_real_pixels():
    pass    # Mac では、どの機能も同じポイント単位で位置を扱う


def screen_size():
    q = _quartz()
    size = q.CGDisplayBounds(q.CGMainDisplayID()).size
    return int(size.width), int(size.height)


def screen_width_cm():
    """画面の実際の横幅。わからなければ 0。"""
    q = _quartz()
    return q.CGDisplayScreenSize(q.CGMainDisplayID()).width / 10


def window_area(title, screen):
    """窓の中身が、画面のどこに表示されているか（左、上、幅、高さ）。"""
    for window in _app().windows():
        if window.title() == title:
            frame = window.convertRectToScreen_(window.contentView().frame())    # 画面の左下が原点
            top = screen[1] - frame.origin.y - frame.size.height
            return tuple(round(v) for v in (frame.origin.x, top, frame.size.width, frame.size.height))
    return (0, 0, *screen)


def preferred_language():
    from Foundation import NSLocale
    return (NSLocale.preferredLanguages() or [""])[0]


def may_control():
    """カーソルを動かす許可があるか。なければ、許可を求める画面を出す。"""
    q = _quartz()
    return bool(q.CGPreflightPostEventAccess() or q.CGRequestPostEventAccess())


def _camera_status():
    import objc
    objc.loadBundle("AVFoundation", {}, "/System/Library/Frameworks/AVFoundation.framework",
                    scan_classes=False)
    return objc.lookUpClass("AVCaptureDevice").authorizationStatusForMediaType_("vide")


def wait_for_camera(patience=120):
    """カメラの許可を求める画面に答えるのを待つ。使えるようになったら True。"""
    if _camera_status() == ASKING:
        print(text("ask_camera"))
    limit = time.monotonic() + patience
    while _camera_status() == ASKING and time.monotonic() < limit:
        time.sleep(0.3)
    return _camera_status() == ALLOWED


def stay_awake():
    """確認画面を隠している間も、省エネ機能で遅くならないようにする。"""
    from Foundation import NSActivityUserInitiatedAllowingIdleSystemSleep, NSProcessInfo
    global _activity
    _activity = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
        NSActivityUserInitiatedAllowingIdleSystemSleep, "Eye tracking")


def show_app(visible):
    """隠すときは、キー入力の相手を、直前まで使っていたアプリに戻す。"""
    if visible:
        _app().unhide_(None)
    else:
        _app().hide_(None)
