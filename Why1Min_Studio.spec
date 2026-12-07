# -*- mode: python ; coding: utf-8 -*-
"""Why1Min Studio onedir 빌드 스펙 (v1.2).

빌드: pyinstaller --noconfirm --clean Why1Min_Studio.spec
결과: dist/Why1Min_Studio/Why1Min_Studio.exe  (onedir, 창 모드)
      → installer.iss 가 이 폴더를 묶어 Why1Min_Studio_Setup.exe 를 만든다.

v1.1 까지는 onefile 이어서 실행할 때마다 %TEMP%\\_MEIxxxx 에 수천 개 파일을
풀었고, 그 과정이 보안 프로그램·경로 제한에 걸려
`Failed to extract _tcl_data\\tzdata\\... : failed to open archive file!`
오류가 났다. onedir 는 설치할 때 한 번만 파일을 쓰고 실행 시 압축 해제를 하지
않으므로 이 오류가 원천적으로 사라지고, 실행도 1초대로 빨라진다.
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
    [],
    exclude_binaries=True,
    name="Why1Min_Studio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # GUI 앱: 콘솔 창 없이 실행
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/app.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Why1Min_Studio",
)
