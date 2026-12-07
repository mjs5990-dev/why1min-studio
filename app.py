#!/usr/bin/env python3
r"""Why1Min Studio 실행 진입점.

- 바로가기 더블클릭(설치본: `python\pythonw.exe app\app.py`): 화면 실행
- `python.exe app.py --smoke-test`: 빌드 검사용. 화면·에셋·ffmpeg 초기화를 확인하고
  모두 정상이면 0, 문제가 있으면 1 을 돌려준다(GitHub Actions 빌드에서 사용).

화면이 뜨지 않으면 `%APPDATA%\\Why1MinStudio\\error.log` 에 원인이 남는다.
명령 창에서는 `설치폴더\python\python.exe app\app.py --smoke-test` 로 점검할 수 있다.
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _error_log_path() -> Path:
    try:
        from why1min.config import error_log_path

        return error_log_path()
    except Exception:  # noqa: BLE001
        base = os.environ.get("APPDATA") or str(Path.home())
        return Path(base) / "Why1MinStudio" / "error.log"


def _write_log(text: str) -> None:
    try:
        path = _error_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            from datetime import datetime

            f.write(f"\n===== {datetime.now():%Y-%m-%d %H:%M:%S} =====\n{text}\n")
    except Exception:  # noqa: BLE001
        pass


def _fail(msg: str) -> None:
    try:
        print(msg)
    except Exception:  # noqa: BLE001  (windowed exe 는 stdout 이 없음)
        pass
    _write_log(msg)
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Why1Min Studio", msg + "\n\n자세한 내용: " + str(_error_log_path()))
        root.destroy()
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ 검사용
def _smoke_test() -> int:
    """빌드된 exe 안에서 import·에셋·ffmpeg·화면 초기화를 확인한다.

    windowed exe 는 콘솔이 없어 stdout 이 None 이므로, 결과를
    `%APPDATA%\\Why1MinStudio\\smoke_test.log` 에도 남긴다.
    """
    lines: list[str] = []
    ok = True

    def emit(text: str) -> None:
        lines.append(text)
        try:
            print(text)
        except Exception:  # noqa: BLE001
            pass

    def check(name: str, fn) -> None:
        nonlocal ok
        try:
            detail = fn()
            emit(f"[OK] {name}" + (f" · {detail}" if detail else ""))
        except Exception as e:  # noqa: BLE001
            ok = False
            emit(f"[FAIL] {name} · {type(e).__name__}: {e}")
            emit(traceback.format_exc()[-2000:])

    def _imports():
        import gui  # noqa: F401
        from why1min import audio, config, pipeline, render, script_engine, theme, timeline, tts, visuals  # noqa: F401
        import customtkinter  # noqa: F401
        import edge_tts  # noqa: F401
        import imageio_ffmpeg  # noqa: F401
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401

        return f"customtkinter {customtkinter.__version__}, edge_tts {getattr(edge_tts, '__version__', '?')}"

    def _assets():
        from why1min import assets_dir

        need = ["Pretendard-Black.otf", "Pretendard-Bold.otf", "Pretendard-ExtraBold.otf",
                "Pretendard-SemiBold.otf", "bed_mystery.mp3",
                "samples/sample_a.jpg", "samples/sample_b.jpg",
                "samples/sample_c.jpg", "samples/sample_d.jpg",
                "sfx/boom.wav", "sfx/ding.wav", "sfx/pop.wav", "sfx/riser.wav", "sfx/whoosh.wav"]
        missing = [n for n in need if not (assets_dir() / n).exists()]
        if missing:
            raise FileNotFoundError(f"빠진 에셋: {missing} (assets_dir={assets_dir()})")
        return f"{len(need)}개 · {assets_dir()}"

    def _font():
        from why1min import theme

        f = theme.F("Pretendard-Black.otf", 66)
        return getattr(f, "path", "로드됨")

    def _config_example():
        from pathlib import Path as P

        from why1min.config import app_dir

        p = app_dir() / "config.example.json"
        if not p.exists():
            raise FileNotFoundError(str(p))
        import json

        json.loads(P(p).read_text(encoding="utf-8"))
        return str(p)

    def _ffmpeg():
        import subprocess

        from why1min import ffmpeg_util

        exe = ffmpeg_util.find_ffmpeg()
        out = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=60,
                             creationflags=ffmpeg_util._creation_flags())
        if out.returncode != 0:
            raise RuntimeError(f"ffmpeg -version 실패: {out.stderr[-300:]}")
        return out.stdout.splitlines()[0][:80] if out.stdout else exe

    def _gui_init():
        from gui import StudioApp
        from why1min.config import AppConfig

        app = StudioApp(AppConfig.load())
        try:
            app.update_idletasks()
            app.update()
            return f"{app.winfo_width()}x{app.winfo_height()}"
        finally:
            app.destroy()

    emit(f"why1min {__import__('why1min').__version__} · frozen={getattr(sys, 'frozen', False)}")
    check("imports", _imports)
    check("assets", _assets)
    check("font", _font)
    check("config.example.json", _config_example)
    check("ffmpeg", _ffmpeg)
    check("StudioApp init", _gui_init)

    emit("RESULT: " + ("PASS" if ok else "FAIL"))
    try:
        path = _error_log_path().parent / "smoke_test.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return 0 if ok else 1


def main() -> int:
    if "--smoke-test" in sys.argv[1:]:
        return _smoke_test()
    try:
        from gui import main as gui_main
    except (Exception, SystemExit) as e:  # noqa: BLE001  (gui 가 SystemExit 로 안내하는 경우도 있음)
        _fail("화면을 준비하지 못했습니다.\n\n"
              f"{e}\n\n"
              "설치 폴더의 python\\python.exe 로 아래를 실행해 원인을 확인할 수 있습니다.\n"
              "  python.exe app\\app.py --smoke-test")
        return 1
    try:
        gui_main()
    except Exception as e:  # noqa: BLE001
        _fail("프로그램이 오류로 멈췄습니다.\n\n" + str(e) + "\n\n" + traceback.format_exc()[-1500:])
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
