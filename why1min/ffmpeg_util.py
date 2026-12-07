"""ffmpeg / ffprobe 찾기와 실행.

사용자가 ffmpeg 를 따로 설치하지 않아도 되도록, `imageio-ffmpeg` 가 함께 설치하는
정적 바이너리를 자동으로 찾아 쓴다. 탐색 순서:
  환경변수(WHY1MIN_FFMPEG, FFMPEG_BINARY, FFMPEG_PATH) > 프로그램 tools 폴더
  > PATH > imageio-ffmpeg > 흔한 설치 경로
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Optional, Sequence


class FFmpegError(RuntimeError):
    """ffmpeg 실행 실패. 메시지는 사용자에게 그대로 보여 줄 수 있는 한국어."""


def _exe(name: str) -> str:
    return name + ".exe" if os.name == "nt" else name


def project_root() -> Path:
    """ffmpeg/tools 를 찾기 시작하는 폴더. exe 로 묶으면 임시 해제 폴더(sys._MEIPASS)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


def _creation_flags() -> int:
    return 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW


def _local(name: str) -> Optional[str]:
    base = project_root()
    for folder in ("tools", "ffmpeg", "bin"):
        p = base / folder / _exe(name)
        if p.exists():
            return str(p)
    # PyInstaller onefile: `--collect-all imageio_ffmpeg` 로 묶인 정적 바이너리
    # (imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.x.exe)를 직접 찾는다.
    for pattern in (f"imageio_ffmpeg/binaries/*{name}*.exe",
                    f"imageio_ffmpeg/binaries/*{name}*",
                    f"imageio_ffmpeg/*{name}*.exe"):
        for p in sorted(base.glob(pattern)):
            if p.is_file():
                return str(p)
    return None


def find_ffmpeg() -> str:
    for env in ("WHY1MIN_FFMPEG", "FFMPEG_BINARY", "FFMPEG_PATH"):
        v = os.environ.get(env)
        if v and Path(v).exists():
            return v
    found = _local("ffmpeg")
    if found:
        return found
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg  # type: ignore

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    for cand in (
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
        "/usr/local/bin/ffmpeg",
        "/opt/homebrew/bin/ffmpeg",
        "/usr/bin/ffmpeg",
    ):
        if Path(cand).exists():
            return cand
    raise FFmpegError(
        "ffmpeg를 찾지 못했습니다. `더블클릭_설치_및_실행.bat` 으로 실행하면 imageio-ffmpeg 가 "
        "ffmpeg 를 자동으로 준비합니다. 이미 실행 중이라면 명령 창에서 "
        "`.venv\\Scripts\\pip install imageio-ffmpeg` 를 실행해 주세요."
    )


def find_ffprobe() -> Optional[str]:
    for env in ("WHY1MIN_FFPROBE", "FFPROBE_PATH"):
        v = os.environ.get(env)
        if v and Path(v).exists():
            return v
    found = _local("ffprobe")
    if found:
        return found
    found = shutil.which("ffprobe")
    if found:
        return found
    try:
        cand = Path(find_ffmpeg()).parent / _exe("ffprobe")
        if cand.exists():
            return str(cand)
    except FFmpegError:
        pass
    return None


def run(cmd: Sequence[str], cwd: Optional[str] = None, cancel_event=None,
        timeout: Optional[float] = None, desc: str = "") -> str:
    """명령 실행 후 stderr 반환. 실패하면 FFmpegError."""
    err_file = tempfile.TemporaryFile()
    try:
        proc = subprocess.Popen(
            list(cmd), cwd=cwd, stdout=subprocess.DEVNULL, stderr=err_file,
            stdin=subprocess.DEVNULL, creationflags=_creation_flags(),
        )
    except FileNotFoundError as e:
        err_file.close()
        raise FFmpegError(f"실행 파일을 찾을 수 없습니다: {cmd[0]}") from e

    started = time.time()
    while True:
        rc = proc.poll()
        if rc is not None:
            break
        if cancel_event is not None and cancel_event.is_set():
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            err_file.close()
            raise FFmpegError("사용자가 작업을 중지했습니다.")
        if timeout is not None and time.time() - started > timeout:
            try:
                proc.kill()
            except Exception:
                pass
            err_file.close()
            raise FFmpegError(f"{desc or 'ffmpeg'} 작업이 시간 초과되었습니다.")
        time.sleep(0.1)

    err_file.seek(0)
    text = err_file.read().decode("utf-8", "replace").strip()
    err_file.close()
    if rc != 0:
        tail = "\n".join(text.splitlines()[-14:])
        raise FFmpegError(f"{desc or 'ffmpeg'} 실행에 실패했습니다.\n{tail}")
    return text


def ffmpeg(args: Sequence[str], cwd: Optional[str] = None, cancel_event=None,
           desc: str = "", timeout: Optional[float] = None) -> str:
    cmd = [find_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", *args]
    return run(cmd, cwd=cwd, cancel_event=cancel_event, desc=desc, timeout=timeout)


def probe(path: str) -> dict:
    info = {"path": str(path), "duration": 0.0, "width": 0, "height": 0,
            "vcodec": "", "acodec": "", "fps": 0.0,
            "size": os.path.getsize(path) if os.path.exists(path) else 0}
    exe = find_ffprobe()
    if exe:
        try:
            out = run([exe, "-v", "error", "-print_format", "json", "-show_format",
                       "-show_streams", str(path)], desc="ffprobe")
            data = json.loads(out)
            info["duration"] = float(data.get("format", {}).get("duration") or 0.0)
            for st in data.get("streams", []):
                if st.get("codec_type") == "video" and not info["width"]:
                    info["width"] = int(st.get("width") or 0)
                    info["height"] = int(st.get("height") or 0)
                    info["vcodec"] = st.get("codec_name", "")
                    fr = st.get("avg_frame_rate") or "0/1"
                    try:
                        num, den = fr.split("/")
                        info["fps"] = round(float(num) / float(den), 3) if float(den) else 0.0
                    except Exception:
                        pass
                elif st.get("codec_type") == "audio":
                    info["acodec"] = st.get("codec_name", "")
            return info
        except Exception:
            pass

    # ffprobe 가 없을 때 ffmpeg -i 출력에서 읽는다
    try:
        text = run([find_ffmpeg(), "-hide_banner", "-i", str(path)], desc="ffmpeg probe")
    except FFmpegError as e:
        text = str(e)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", text)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", text)
    if m:
        info["width"], info["height"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"udio:\s*([a-zA-Z0-9_]+)", text)
    if m:
        info["acodec"] = m.group(1)
    return info


_AUDIO_SECONDS_CACHE: dict = {}


def media_duration(path: str) -> float:
    """오디오/영상 길이(초). ffprobe 가 없으면 ffmpeg 로 디코딩해 계산한다."""
    dur = float(probe(path).get("duration") or 0.0)
    if dur > 0:
        return dur
    key = (str(path), os.path.getsize(path) if os.path.exists(path) else 0)
    if key in _AUDIO_SECONDS_CACHE:
        return _AUDIO_SECONDS_CACHE[key]
    try:
        raw = subprocess.check_output(
            [find_ffmpeg(), "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1",
             "-ar", "8000", "-"], stderr=subprocess.DEVNULL)
        dur = len(raw) / 4.0 / 8000.0
    except Exception:
        dur = 0.0
    _AUDIO_SECONDS_CACHE[key] = dur
    return dur
