"""このファイルがあることで、pytest が eye_mouse/ 直下のモジュールを読み込めるようになる。"""
import pytest

import language


@pytest.fixture(autouse=True)
def japanese_pc(monkeypatch):
    """テストの結果が、実行する PC の言語に左右されないようにする。"""
    monkeypatch.setattr(language, "system_language", lambda: "ja")
    monkeypatch.setattr(language, "_current", "ja")
    monkeypatch.setattr(language, "_file", None)
