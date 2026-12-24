import ast
import ctypes
import re
import string
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import language
import ui

JAPANESE = re.compile(r"[ぁ-んァ-ヶ一-龠、。「」（）　]")
VALUES = dict(share=100, speed=9, error="", count=24, measured=24, distance=100, width=100, degrees=20.55, cm=20.55, file="accuracy.csv")
system_language = language.system_language      # conftest が差し替える前の、本物


def blanks(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


@pytest.fixture(params=["windows", "mac"])
def pc(request, monkeypatch):
    monkeypatch.setattr(language, "MAC", request.param == "mac")
    return request.param


@pytest.mark.parametrize("texts", [language.TEXTS, language.MAC_TEXTS])
def test_both_languages_have_every_text(texts):
    ja, en = texts["ja"], texts["en"]
    assert ja.keys() == en.keys()
    assert {k: blanks(v) for k, v in ja.items()} == {k: blanks(v) for k, v in en.items()}


def test_english_texts_contain_no_japanese_except_the_way_back():
    for key, text in [*language.TEXTS["en"].items(), *language.MAC_TEXTS["en"].items()]:
        assert not JAPANESE.search(text.replace("L: 日本語", "")), key


def test_no_japanese_text_is_left_in_the_program():
    for path in Path(language.__file__).parent.glob("*.py"):
        if path.name in ("language.py", "conftest.py"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        notes = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}      # 説明文（docstring）は対象外
        left = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                and id(n) not in notes and JAPANESE.search(n.value)]
        assert left == [], path.name


@pytest.mark.parametrize("pc", ["ja", "en"])
def test_first_run_uses_the_language_of_the_pc(monkeypatch, tmp_path, pc):
    monkeypatch.setattr(language, "system_language", lambda: pc)
    language.start(tmp_path / "language.txt")
    assert language.text("clicked") == language.TEXTS[pc]["clicked"]


def test_switching_is_remembered_next_time(tmp_path):
    file = tmp_path / "new folder" / "language.txt"
    language.start(file)
    language.switch()
    assert language.text("clicked") == "Clicked"
    language.start(file)
    assert language.text("clicked") == "Clicked"
    language.switch()
    language.start(file)
    assert language.text("clicked") == "クリックしました"


@pytest.mark.parametrize("content", [b"", b"fr", b"\xff\xfe\x00"])
def test_an_unusable_saved_language_is_ignored(tmp_path, content):
    file = tmp_path / "language.txt"
    file.write_bytes(content)
    language.start(file)
    assert language.text("clicked") == "クリックしました"


def test_switching_works_even_if_it_cannot_be_saved(tmp_path):
    (tmp_path / "blocked").write_text("a file, not a folder")
    language.start(tmp_path / "blocked" / "language.txt")
    language.switch()
    assert language.text("clicked") == "Clicked"


@pytest.mark.parametrize("code, expected", [(0x0411, "ja"), (0x0409, "en"), (0x0809, "en"), (0x0412, "en")])
def test_language_of_windows(monkeypatch, code, expected):
    kernel = SimpleNamespace(GetUserDefaultUILanguage=lambda: code)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=kernel), raising=False)
    assert system_language() == expected


@pytest.mark.parametrize("lang", ["ja", "en"])
def test_texts_fit_the_preview_window(monkeypatch, pc, lang):
    monkeypatch.setattr(language, "_current", lang)
    room = (ui.Preview.WIDTH - 20) * 0.95       # 文字の幅は Windows のフォントと少し違うため、余裕を見る
    for key in ui.Preview.COLORS:
        assert ui._text_mask(language.text(key), 18).shape[1] <= room, key
    for key in ("keys_1", "keys_2", "keys_3", "keys_4"):
        assert ui._text_mask(language.text(key, speed=9), 14).shape[1] <= room, key


@pytest.mark.parametrize("lang", ["ja", "en"])
@pytest.mark.parametrize("width, height", [(1920, 1080), (1366, 768), (1280, 1024), (1280, 720)])
def test_texts_fit_the_calibration_screen(monkeypatch, pc, lang, width, height):
    monkeypatch.setattr(language, "_current", lang)
    for key in language.TEXTS[lang]:
        if key.startswith(("cal_", "acc_")):
            assert ui._text_mask(language.text(key, **VALUES), max(18, height // 36)).shape[1] <= width * 0.95, key


@pytest.mark.parametrize("lang", ["ja", "en"])
def test_a_mac_user_is_not_told_about_windows(monkeypatch, lang):
    monkeypatch.setattr(language, "MAC", True)
    monkeypatch.setattr(language, "_current", lang)
    for key in language.TEXTS[lang]:
        words = language.text(key, **VALUES)
        assert not re.search(r"Windows|start\.bat|Ctrl|Alt", words), key


@pytest.mark.parametrize("preferred, expected", [("ja-JP", "ja"), ("en-US", "en"), ("fr-FR", "en")])
def test_language_of_a_mac(monkeypatch, preferred, expected):
    import mac
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(mac, "preferred_language", lambda: preferred)
    assert system_language() == expected
