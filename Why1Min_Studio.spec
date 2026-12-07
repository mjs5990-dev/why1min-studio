# -*- mode: python ; coding: utf-8 -*-
"""Why1Min Studio 단일 exe 빌드 스펙.

빌드: pyinstaller --noconfirm --clean Why1Min_Studio.spec
결과: dist/Why1Min_Studio.exe (onefile, 창 모드)
"""
from PyInstaller.utils.hooks import collect_all

datas = [
    ("assets", "assets"),
    ("config.example.json", "."),
]
binaries = []
hiddenimports = ["gui", "cli"]

# customtkinter(테마·폰트 json), imageio_ffmpeg(ffmpeg.exe), edge_tts(의존 패키지)를 통째로 포함
for pkg in ("customtkinter", "imageio_ffmpeg", "edge_tts"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

hiddenimports += [
    "why1min",
    "why1min.config",
    "why1min.audio",
    "why1min.ffmpeg_util",
    "why1min.pipeline",
    "why1min.render",
    "why1min.script_engine",
    "why1min.theme",
    "why1min.timeline",
    "why1min.tts",
    "why1min.visuals",
]

a = Analysis(
    ["app.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 코드는 openai/google-genai SDK 대신 HTTP 로 직접 호출한다(설치돼 있어도 묶지 않음)
        "scipy", "openai", "google", "google.genai",
        "matplotlib", "pandas", "pytest", "IPython", "notebook",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Why1Min_Studio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # GUI 앱: 콘솔 창 없이 실행
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
