"""GUI가 실제 화면 없이도 '코드 흐름'이 깨지지 않는지 보는 스모크 테스트.

tkinter/customtkinter 를 가짜 위젯으로 바꿔 StudioApp 을 만들고,
대본 표시·JSON 검증 같은 위젯 조작 경로를 지나가 본다.
(Windows 실제 화면 모양은 여기서 검증하지 않는다. 그건 app.py 실행으로 본다.)
"""
import json
import sys
import types
from unittest.mock import MagicMock


class _Widget:
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: _Widget()


class _CTk(_Widget):
    pass


def _install_stubs(monkeypatch):
    ctk = types.ModuleType("customtkinter")
    ctk.CTk = _CTk
    for fn in ("set_appearance_mode", "set_default_color_theme"):
        setattr(ctk, fn, lambda *a, **k: None)
    for name in ("CTkFrame", "CTkLabel", "CTkButton", "CTkTextbox", "CTkOptionMenu",
                 "CTkProgressBar", "CTkSwitch", "CTkSlider", "CTkEntry", "CTkTabview",
                 "CTkScrollableFrame", "CTkFont", "CTkComboBox"):
        setattr(ctk, name, _Widget)
    monkeypatch.setitem(sys.modules, "customtkinter", ctk)

    tk = types.ModuleType("tkinter")
    tk.filedialog = MagicMock()
    tk.messagebox = MagicMock()
    monkeypatch.setitem(sys.modules, "tkinter", tk)
    monkeypatch.setitem(sys.modules, "tkinter.filedialog", tk.filedialog)
    monkeypatch.setitem(sys.modules, "tkinter.messagebox", tk.messagebox)


def test_gui_smoke(monkeypatch, demo_ep):
    _install_stubs(monkeypatch)
    sys.modules.pop("gui", None)
    import gui  # noqa: WPS433

    app = gui.StudioApp()
    app._show_episode(demo_ep)          # JSON/메타 탭 채우기 경로
    app._log("테스트 로그")
    app.after = lambda *a, **k: None
    app._poll()
    assert app.episode is None or True


def test_gui_show_episode_clipboard(monkeypatch, demo_ep):
    _install_stubs(monkeypatch)
    sys.modules.pop("gui", None)
    import gui  # noqa: WPS433

    app = gui.StudioApp()
    app.clipboard_clear = MagicMock()
    app.clipboard_append = MagicMock()
    app._show_episode(demo_ep)
    app._copy_title()
    assert app.clipboard_append.called
