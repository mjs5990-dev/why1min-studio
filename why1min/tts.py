"""Edge TTS 로 줄마다 음성을 만들고, 단어 경계(WordBoundary) 시각을 함께 저장한다.

1·2편과 같은 목소리·속도 설정이 기본값이다.
  ko-KR-HyunsuMultilingualNeural · +22% · -3Hz
단어 경계 시각이 있으므로 자막이 음성에 정확히 붙는다.
"""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import ffmpeg_util


class TTSError(RuntimeError):
    """사용자에게 그대로 보여 줄 수 있는 한국어 오류."""


def _rate_str(rate: int) -> str:
    rate = int(rate)
    return f"+{rate}%" if rate >= 0 else f"{rate}%"


def _pitch_str(hz: int) -> str:
    hz = int(hz)
    return f"+{hz}Hz" if hz >= 0 else f"{hz}Hz"


async def _synth_async(text: str, voice: str, rate: int, pitch: int, out: Path,
                       volume: int = 0) -> List[Dict[str, Any]]:
    import edge_tts

    kw = dict(rate=_rate_str(rate), pitch=_pitch_str(pitch),
              volume=f"+{int(volume)}%" if volume >= 0 else f"{int(volume)}%")
    try:
        comm = edge_tts.Communicate(text, voice, boundary="WordBoundary",
                                    max_retries=6, **kw)
    except TypeError:
        # edge-tts 6.1.x 처럼 boundary/max_retries 인자가 없는 버전
        comm = edge_tts.Communicate(text, voice, **kw)
    words: List[Dict[str, Any]] = []
    buf = bytearray()
    async for ch in comm.stream():
        if ch["type"] == "audio":
            buf.extend(ch["data"])
        elif ch["type"] == "WordBoundary":
            words.append({"t": round(ch["offset"] / 1e7, 3),
                          "d": round(ch["duration"] / 1e7, 3),
                          "w": ch["text"]})
    if not buf:
        raise TTSError("음성 데이터를 받지 못했습니다. 인터넷 연결을 확인하세요.")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(bytes(buf))
    return words


def synthesize_line(text: str, out_path: str, voice: str, rate: int = 22, pitch: int = -3,
                    retries: int = 3, volume: int = 0) -> List[Dict[str, Any]]:
    out = Path(out_path)
    last: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        try:
            return asyncio.run(_synth_async(text, voice, rate, pitch, out, volume))
        except Exception as e:  # noqa: BLE001
            last = e
            msg = str(e) or e.__class__.__name__
            if "401" in msg or "Forbidden" in msg:
                break
            time.sleep(1.2 * attempt)
    raise TTSError(f"음성 합성에 실패했습니다. 인터넷 연결을 확인하세요.\n({last})")


def narrate(ep, cfg, workdir: Path, log=None, cancel_event=None) -> List[Dict[str, Any]]:
    """episode 의 모든 줄을 음성으로 만들고 목록을 돌려준다."""
    audio_dir = Path(workdir) / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    voice = getattr(cfg, "voice", "ko-KR-HyunsuMultilingualNeural")
    rate = int(getattr(cfg, "rate", 22))
    pitch = int(getattr(cfg, "pitch_hz", -3))
    out: List[Dict[str, Any]] = []
    total = len(ep.lines)
    for i, line in enumerate(ep.lines, 1):
        if cancel_event is not None and cancel_event.is_set():
            raise TTSError("사용자가 작업을 중지했습니다.")
        text = line.plain()
        dest = audio_dir / f"s{i}.mp3"
        if log:
            log(f"음성 {i}/{total} · {text[:26]}...")
        words = synthesize_line(text, str(dest), voice, rate, pitch,
                                volume=int(getattr(cfg, "voice_volume", 0)))
        dur = ffmpeg_util.media_duration(str(dest))
        if dur <= 0:
            raise TTSError(f"{i}번째 줄의 음성 길이를 읽지 못했습니다: {dest}")
        out.append({"n": i, "file": str(dest), "dur": round(dur, 3),
                    "text": line.text, "pad": line.pad, "words": words,
                    "voice": f"{voice}|{rate}|{pitch}"})
    if log:
        log(f"음성 완성 · 총 {sum(o['dur'] for o in out):.1f}초")
    return out
