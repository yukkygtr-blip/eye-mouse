import pytest

from shortcut import F9, CtrlAlt


def play(*events):
    """("+ctrl", 0.0) は押す、("-ctrl", 0.1) は離す。反応した回数を返す。"""
    keys = CtrlAlt()
    return sum(bool((keys.press if name[0] == "+" else keys.release)(name[1:], t)) for name, t in events)


@pytest.mark.parametrize("first, second", [("ctrl", "alt"), ("alt", "ctrl")])
@pytest.mark.parametrize("released_first", ["ctrl", "alt"])
def test_pressing_and_releasing_both_keys_counts_once(first, second, released_first):
    last = "alt" if released_first == "ctrl" else "ctrl"
    assert play((f"+{first}", 0), (f"+{second}", 0.1), (f"-{released_first}", 0.3), (f"-{last}", 0.35)) == 1


def test_it_can_be_used_again():
    once = [("+ctrl", 0), ("+alt", 0.1), ("-alt", 0.2), ("-ctrl", 0.3)]
    assert play(*once, *[(name, t + 1) for name, t in once]) == 2


def test_key_repeat_while_holding_counts_once():
    held = [("+alt", 0.1 + i / 30) for i in range(20)]
    assert play(("+ctrl", 0), *held, ("-alt", 0.8), ("-ctrl", 0.9)) == 1


@pytest.mark.parametrize("name, events", [
    ("Ctrl だけ", [("+ctrl", 0), ("-ctrl", 0.1)]),
    ("Alt だけ", [("+alt", 0), ("-alt", 0.1)]),
    ("順番に押しただけ", [("+ctrl", 0), ("-ctrl", 0.1), ("+alt", 0.2), ("-alt", 0.3)]),
    ("Ctrl+Alt+Delete", [("+ctrl", 0), ("+alt", 0.1), ("+other", 0.2), ("-other", 0.3), ("-alt", 0.4), ("-ctrl", 0.5)]),
    ("Ctrl+C のあと Alt", [("+ctrl", 0), ("+other", 0.1), ("-other", 0.2), ("+alt", 0.3), ("-alt", 0.4), ("-ctrl", 0.5)]),
])
def test_other_uses_of_the_keys_do_not_count(name, events):
    assert play(*events) == 0, name


def test_a_release_that_never_arrived_does_not_cause_a_reset_later():
    # Ctrl+Alt+Delete の画面に切り替わると、キーを離したことが伝わらない
    assert play(("+ctrl", 0), ("+alt", 0.1), ("+ctrl", 60), ("-ctrl", 60.1), ("+ctrl", 61), ("-ctrl", 61.1)) == 0


def test_works_again_after_a_shortcut():
    assert play(("+ctrl", 0), ("+alt", 0.1), ("+other", 0.2), ("-other", 0.3), ("-alt", 0.4), ("-ctrl", 0.5),
                ("+ctrl", 1), ("+alt", 1.1), ("-alt", 1.2), ("-ctrl", 1.3)) == 1


def f9(*events):
    """(時刻, "+" か "-" を付けたキー) を順に送り、起きたことを並べて返す。"""
    keys, done = F9(), []
    for t, key in events:
        done.append((keys.press if key[0] == "+" else keys.release)(key[1:], t))
    return [d for d in done if d]


def test_f9_alone_pauses():
    assert f9((0, "+f9"), (0.1, "-f9"), (1, "+f9"), (1.1, "-f9")) == ["pause", "pause"]


def test_shift_and_f9_toggle_the_window_and_do_not_pause():
    assert f9((0, "+shift"), (0.3, "+f9"), (0.4, "-f9"), (0.5, "-shift")) == ["window"]
    assert f9((0, "+shift"), (0.3, "+f9"), (0.4, "-shift"), (0.5, "-f9"), (1, "+f9")) == ["window", "pause"]


def test_holding_f9_counts_once():
    assert f9((0, "+f9"), (0.5, "+f9"), (0.55, "+f9"), (0.6, "-f9")) == ["pause"]
    assert f9((0, "+shift"), (0.2, "+f9"), (0.7, "+f9"), (0.75, "+f9"), (0.8, "-f9")) == ["window"]


def test_shift_whose_release_was_never_reported_is_forgotten():
    assert f9((0, "+shift"), (60, "+f9")) == ["pause"]


def test_f9_after_other_keys_still_pauses():
    assert f9((0, "+other"), (0.1, "-other"), (0.2, "+f9")) == ["pause"]
