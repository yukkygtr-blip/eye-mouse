"""Mac 用の部分を、Quartz の代わりを使って確かめる。本物の Mac での確認は test_on_a_mac.py にある。"""
from types import SimpleNamespace as N

import pytest

import language
import mac


class Quartz:
    """マウスとキーボードの代わり。送った操作は、deliver() するまで反映されない。"""
    kCGEventSourceStateCombinedSessionState, kCGHIDEventTap, kCGMouseButtonLeft = 0, 0, 0
    kCGEventMouseMoved, kCGEventLeftMouseDown, kCGEventLeftMouseUp, kCGEventKeyDown = 5, 1, 2, 10
    kCGMouseEventClickState = 1
    kCGEventFlagMaskShift, kCGEventFlagMaskControl = 0x20000, 0x40000
    kCGEventFlagMaskAlternate, kCGEventFlagMaskCommand = 0x80000, 0x100000

    def __init__(self):
        self.spot, self.queue, self.done = (100.6, 200.2), [], []
        self.flags, self.f9, self.typed = 0, False, 0
        self.pause_after_moving = 0.25
        self.allowed, self.asked = True, 0

    def CGEventSourceCreate(self, state): return self
    def CGEventSourceSetLocalEventsSuppressionInterval(self, source, seconds): self.pause_after_moving = seconds
    def CGEventCreate(self, source): return None
    def CGEventGetLocation(self, event): return N(x=self.spot[0], y=self.spot[1])
    def CGEventCreateMouseEvent(self, source, kind, spot, button): return [kind, tuple(spot), 0]
    def CGEventSetIntegerValueField(self, event, field, value): event[2] = value
    def CGEventPost(self, tap, event): self.queue.append(event)
    def CGEventSourceFlagsState(self, state): return self.flags
    def CGEventSourceKeyState(self, state, key): return key == 101 and self.f9
    def CGEventSourceCounterForEventType(self, state, kind): return self.typed
    def CGMainDisplayID(self): return 1
    def CGDisplayBounds(self, display): return N(size=N(width=1512.0, height=982.0))
    def CGDisplayScreenSize(self, display): return N(width=302.0, height=196.0)      # mm
    def CGPreflightPostEventAccess(self): return self.allowed

    def CGRequestPostEventAccess(self):
        self.asked += 1
        return False

    def deliver(self):
        for kind, spot, _ in self.queue:
            self.spot = spot
        self.done += self.queue
        self.queue = []


@pytest.fixture
def quartz(monkeypatch):
    q = Quartz()
    q.now = 0.0
    monkeypatch.setattr(mac, "_quartz", lambda: q)
    monkeypatch.setattr(mac.time, "monotonic", lambda: q.now)
    return q


def test_the_position_is_the_new_one_even_before_the_mac_has_moved_the_cursor(quartz):
    pointer = mac.Pointer()
    assert pointer.position() == (100, 200)
    for x in (300, 320, 340):           # 届く前に、続けて動かす
        pointer.move((x, 400))
        assert pointer.position() == (x, 400)
    quartz.deliver()
    assert pointer.position() == (340, 400)


def test_moving_the_real_mouse_is_noticed_at_once(quartz):
    pointer = mac.Pointer()
    pointer.move((300, 400))
    quartz.deliver()
    quartz.spot = (350.0, 380.0)
    assert pointer.position() == (350, 380)


def test_a_move_that_never_happens_is_not_believed_for_long(quartz):
    pointer = mac.Pointer()
    pointer.move((300, 400))
    quartz.now = 0.5
    assert pointer.position() == (100, 200)


def test_a_click_right_after_a_move_lands_on_the_new_position(quartz):
    pointer = mac.Pointer()
    pointer.move((300, 400))
    pointer.click()
    quartz.deliver()
    assert quartz.done == [[5, (300, 400), 0], [1, (300, 400), 1], [2, (300, 400), 1]]


def test_the_real_mouse_is_not_blocked_after_the_tool_moves_the_cursor(quartz):
    mac.Pointer()
    assert quartz.pause_after_moving == 0


CONTROL, OPTION, SHIFT, COMMAND = 0x40000, 0x80000, 0x20000, 0x100000


def hold(quartz, keys, seconds=0.1, flags=0, f9=False, typed=0):
    """キーの状態を変えて、しばらく保つ。"""
    quartz.flags, quartz.f9 = flags, f9
    quartz.typed += typed
    for _ in range(round(seconds / 0.01)):
        quartz.now += 0.01
        keys.poll(quartz.now)


@pytest.fixture
def keys(quartz):
    return mac.Hotkeys(watch=False)


def asked(keys):
    return [name for name in ("pause", "window", "reset") if getattr(keys, name + "_pressed")()]


def test_f9_pauses_once_however_long_it_is_held(quartz, keys):
    hold(quartz, keys, 1.5, f9=True, typed=1)
    hold(quartz, keys)
    assert asked(keys) == ["pause"] and asked(keys) == []


@pytest.mark.parametrize("wait", [0.1, 3.0])
def test_shift_and_f9_toggle_the_window_even_after_holding_shift_for_long(quartz, keys, wait):
    hold(quartz, keys, wait, flags=SHIFT)
    hold(quartz, keys, flags=SHIFT, f9=True, typed=1)
    hold(quartz, keys)
    assert asked(keys) == ["window"]


def test_control_and_option_alone_reset_the_position(quartz, keys):
    hold(quartz, keys, flags=CONTROL)
    hold(quartz, keys, flags=CONTROL | OPTION)
    hold(quartz, keys)
    assert asked(keys) == ["reset"]


@pytest.mark.parametrize("extra", [dict(typed=1), dict(flags=CONTROL | OPTION | COMMAND)])
def test_other_shortcuts_with_control_and_option_do_nothing(quartz, keys, extra):
    hold(quartz, keys, flags=CONTROL | OPTION)
    hold(quartz, keys, **{"flags": CONTROL | OPTION, **extra})
    hold(quartz, keys, flags=CONTROL | OPTION)
    hold(quartz, keys)
    assert asked(keys) == []


def test_screen_size_and_permission(quartz):
    assert mac.screen_size() == (1512, 982)
    assert mac.screen_width_cm() == 30.2
    assert mac.may_control() and quartz.asked == 0
    quartz.allowed = False
    assert not mac.may_control() and quartz.asked == 1


@pytest.mark.parametrize("answers, allowed", [([3], True), ([0, 0, 0, 3], True), ([0, 0, 2], False), ([2], False), ([0], False)])
def test_waiting_for_the_answer_to_the_camera_question(quartz, monkeypatch, capsys, answers, allowed):
    asking = answers[0] == 0
    def status():
        return answers.pop(0) if len(answers) > 1 else answers[0]

    def sleep(seconds):
        quartz.now += seconds
    monkeypatch.setattr(language, "MAC", True)
    monkeypatch.setattr(mac, "_camera_status", status)
    monkeypatch.setattr(mac.time, "sleep", sleep)
    assert mac.wait_for_camera() == allowed
    assert quartz.now < 200
    assert ("許可" in capsys.readouterr().out) == asking
