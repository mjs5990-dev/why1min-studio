"""나레이션 + 효과음 + 앰비언트 BGM -> -14 LUFS AAC.

1·2편 mix.py 와 3·4편 mix.py 의 규칙을 합쳤다.
  - 장면 전환 whoosh, 반전 boom·riser·ding, 자막 톡(pop)
  - 미스터리 BGM 은 목소리에 맞춰 자동으로 줄어든다(ducking)
  - 마지막에 loudnorm(I=-14, TP=-1.5) 으로 유튜브 쇼츠 표준 음량에 맞춘다
"""
from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from . import ffmpeg_util
from .config import assets_dir

SR = 48000


class AudioError(RuntimeError):
    """사용자에게 그대로 보여 줄 수 있는 한국어 오류."""


def _load(path: str) -> np.ndarray:
    exe = ffmpeg_util.find_ffmpeg()
    raw = subprocess.check_output([exe, "-v", "error", "-i", str(path), "-f", "f32le",
                                   "-ac", "1", "-ar", str(SR), "-"], stderr=subprocess.DEVNULL)
    return np.frombuffer(raw, dtype=np.float32).copy()


def _db(x: float) -> float:
    return 10 ** (x / 20.0)


# --------------------------------------------------------------------------- 효과음
def whoosh(dur: float = 0.45) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    noise = np.random.default_rng(7).normal(0, 1, n)
    win = max(4, int(SR * 0.012))
    smooth = np.convolve(noise, np.ones(win) / win, mode="same")
    sweep = np.sin(2 * np.pi * (260 + 820 * t / dur) * t) * 0.28
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.6
    out = (smooth * 0.9 + noise * 0.18) * env + sweep * env ** 2
    return out / max(1e-9, np.max(np.abs(out))) * 0.8


def boom(dur: float = 1.2) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    out = np.sin(2 * np.pi * (58 - 16 * t / dur) * t) * np.exp(-t * 3.0)
    out += 0.22 * np.sin(2 * np.pi * 116 * t) * np.exp(-t * 5.5)
    out += np.random.default_rng(11).normal(0, 1, len(t)) * np.exp(-t * 38) * 0.12
    return out / max(1e-9, np.max(np.abs(out))) * 0.9


def pop(dur: float = 0.12) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    out = np.sin(2 * np.pi * 880 * t) * np.exp(-t * 60)
    out += np.random.default_rng(3).normal(0, 1, len(t)) * np.exp(-t * 320) * 0.35
    return out / max(1e-9, np.max(np.abs(out))) * 0.9


def ding(dur: float = 1.0) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    out = np.zeros(len(t))
    for f, a, d in [(880.0, 1.0, 5.0), (1760.0, 0.45, 8.0), (2640.0, 0.2, 11.0)]:
        out += a * np.sin(2 * np.pi * f * t) * np.exp(-t * d)
    return out / max(1e-9, np.max(np.abs(out))) * 0.8


def riser(dur: float = 0.9) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    sweep = np.sin(2 * np.pi * (180 * (6 ** (t / dur))) * t) * 0.5
    env = (t / dur) ** 2
    sig = sweep * env
    return sig / max(1e-9, np.max(np.abs(sig))) * 0.7


_SFX_CACHE: Dict[tuple, np.ndarray] = {}


def _sfx(name: str, dur: float) -> np.ndarray:
    """assets/sfx 에 번들된 효과음을 쓰고, 없으면 그 자리에서 합성한다."""
    key = (name, round(float(dur), 3))
    if key in _SFX_CACHE:
        return _SFX_CACHE[key]
    path = assets_dir() / "sfx" / f"{name}.wav"
    sig: Optional[np.ndarray] = None
    if path.exists():
        try:
            sig = _load(str(path)).astype(np.float64)
        except Exception:
            sig = None
    if sig is None:
        sig = {"whoosh": whoosh, "boom": boom, "pop": pop, "ding": ding,
               "riser": riser}[name](dur)
    n = int(SR * dur)
    if 0 < n < len(sig):
        sig = sig[:n]
    _SFX_CACHE[key] = sig
    return sig


def _add(buf: np.ndarray, sig: np.ndarray, at: float, gain_db: float) -> None:
    i = int(at * SR)
    if i >= len(buf) or i < 0:
        return
    seg = sig[: len(buf) - i] * _db(gain_db)
    buf[i:i + len(seg)] += seg


# --------------------------------------------------------------------------- BGM
# 사용자가 고르는 BGM 크기. 값은 '내레이션이 없을 때 BGM 이 몇 dBFS 로 들리는지'와
# '말이 나올 때 몇 dB 줄일지'다. 폰 스피커에서 들리되 말소리를 덮지 않는 범위.
BGM_PRESETS: Dict[str, Dict[str, Any]] = {
    "soft": {"label": "약하게", "gap_db": -30.0, "duck_db": 8.0},
    "normal": {"label": "보통", "gap_db": -26.0, "duck_db": 9.0},
    "clear": {"label": "선명하게", "gap_db": -22.0, "duck_db": 9.0},
}
BGM_PRESET_ORDER = ["soft", "normal", "clear"]


def bgm_preset(name: str) -> Dict[str, Any]:
    return BGM_PRESETS.get((name or "normal").strip().lower(), BGM_PRESETS["normal"])


def _rms_db(x: np.ndarray) -> float:
    if x is None or len(x) == 0:
        return -120.0
    return float(20.0 * np.log10(np.sqrt(np.mean(np.square(x, dtype=np.float64))) + 1e-12))


def _compress_bed(x: np.ndarray, sr: int = SR, thr_db: float = -20.0,
                  ratio: float = 4.0, att: float = 0.010, rel: float = 0.220) -> np.ndarray:
    """BGM 원본의 들쭉날쭉한 음량을 고르게 만든다 (why1min_shared/bed_compress.py 와 같은 방식).

    원본 bed.mp3 는 피크 대비 RMS 가 낮아 볼륨만 올리면 구간별로 커졌다 작아졌다 한다.
    약한 구간을 들어 올리는 컴프레션을 거쳐야 내레이션 사이에서도 일정하게 들린다.
    제어 주기 1kHz 로 계산해 긴 곡도 몇 초 안에 끝난다.
    """
    n = len(x)
    if n == 0:
        return x
    ctrl = max(1, sr // 1000)
    m = n // ctrl
    if m < 2:
        return x / max(1e-9, float(np.max(np.abs(x)))) * 0.95
    peak = np.max(np.abs(x[: m * ctrl].reshape(m, ctrl)), axis=1)
    a_att = float(np.exp(-1.0 / (att * 1000.0)))
    a_rel = float(np.exp(-1.0 / (rel * 1000.0)))
    env = np.empty(m, np.float64)
    e = 0.0
    for i in range(m):
        v = float(peak[i])
        e = a_att * e + (1 - a_att) * v if v > e else a_rel * e + (1 - a_rel) * v
        env[i] = e if e > v else v
    thr = 10.0 ** (thr_db / 20.0)
    gain = np.ones(m, np.float64)
    mask = env > thr
    gain[mask] = (env[mask] / thr) ** (1.0 / ratio - 1.0)
    g = np.interp(np.arange(n), np.arange(m) * ctrl + ctrl // 2, gain,
                  left=gain[0], right=gain[-1])
    y = x * g
    return y / max(1e-9, float(np.max(np.abs(y)))) * 0.95


def _duck_envelope(voice: np.ndarray, sr: int = SR) -> np.ndarray:
    """내레이션이 나오는 구간을 0~1 로 표시 (빠르게 줄고 천천히 돌아온다)."""
    n = len(voice)
    if n == 0:
        return np.zeros(0)
    ctrl = max(1, int(sr * 0.005))          # 5ms 프레임
    m = n // ctrl
    if m < 2:
        return np.zeros(n)
    rms = np.sqrt(np.mean(np.square(voice[: m * ctrl].reshape(m, ctrl), dtype=np.float64), axis=1))
    ref = float(np.percentile(rms, 97)) + 1e-9
    level = np.clip(rms / ref, 0.0, 2.0)
    # 25ms 안에 따라 내려가고, 말이 끝나면 350ms 에 걸쳐 서서히 돌아온다
    a_att = float(np.exp(-1.0 / (0.025 / 0.005)))
    a_rel = float(np.exp(-1.0 / (0.350 / 0.005)))
    env = np.empty(m, np.float64)
    e = 0.0
    for i in range(m):
        v = float(level[i])
        e = a_att * e + (1 - a_att) * v if v > e else a_rel * e + (1 - a_rel) * v
        env[i] = e
    env = np.clip(env, 0.0, 1.0)
    return np.interp(np.arange(n), np.arange(m) * ctrl + ctrl // 2, env, left=0.0, right=0.0)


def _bed_path(cfg) -> Optional[Path]:
    """사용자가 고른 BGM 파일이 있으면 그 파일, 없으면 내장 미스터리 BGM."""
    user = str(getattr(cfg, "bgm_file", "") or "").strip() if cfg else ""
    if user:
        p = Path(user).expanduser()
        if p.exists() and p.is_file():
            return p
        raise AudioError(f"고른 BGM 파일을 찾지 못했습니다:\n{user}\n\n설정 탭에서 BGM 파일을 다시 골라 주세요.")
    return assets_dir() / "bed_mystery.mp3"


# --------------------------------------------------------------------------- 믹스
def mix(lines: Sequence[Dict[str, Any]], starts: Sequence[float], end: float,
        scenes: Sequence[Dict[str, Any]], workdir: Path, cfg=None,
        log=None) -> Dict[str, Any]:
    """lines: [{file,dur,...}] · scenes: 대본 장면 · cfg: 효과음/BGM 설정."""
    total = int(end * SR) + SR // 2
    voice = np.zeros(total, np.float64)
    for i, ln in enumerate(lines):
        x = _load(ln["file"]).astype(np.float64)
        x = x / max(1e-9, np.max(np.abs(x))) * 0.92
        st = int((starts[i] + 0.10) * SR)
        voice[st:st + len(x)] += x[: max(0, total - st)]

    sfx = np.zeros(total, np.float64)
    n = len(lines)
    enabled = bool(getattr(cfg, "sfx_enabled", True)) if cfg else True
    if enabled:
        _add(sfx, _sfx("whoosh", 0.34), 0.0, -16)
        _add(sfx, _sfx("boom", 1.2), starts[0] + 0.05, -14)
        for i in range(1, n):
            _add(sfx, _sfx("whoosh", 0.45), starts[i] - 0.08, -13)
        rev = next((i for i, sc in enumerate(scenes) if sc.get("reveal")), None)
        if rev is not None:
            _add(sfx, _sfx("riser", 0.75), starts[rev] - 0.66, -20)
            _add(sfx, _sfx("boom", 0.9), starts[rev] + 0.10, -17)
            _add(sfx, _sfx("ding", 1.0), starts[rev] + 0.32, -18)
        if scenes and scenes[-1].get("cta"):
            _add(sfx, _sfx("ding", 0.8), starts[-1] + 0.55, -18)
        # 자막 조각이 바뀔 때 아주 작은 톡
        import re
        for i, ln in enumerate(lines):
            t0 = starts[i]
            t1 = starts[i + 1] if i + 1 < n else end
            plain = re.sub(r"\*\*", "", ln.get("text") or "")
            parts = max(1, len(re.split(r"[,\\.\\?!]", plain)) - 1)
            for k in range(1, parts):
                _add(sfx, _sfx("pop", 0.09), t0 + (t1 - t0) * k / parts, -27)

    mix_sig = voice.copy()
    info: Dict[str, Any] = {"bed": "", "bed_label": "", "bed_gap_db": None,
                            "bed_speech_db": None, "voice_db": None, "duck": False}
    if getattr(cfg, "bgm_enabled", True) if cfg else True:
        bed_path = _bed_path(cfg)
        if not bed_path or not Path(bed_path).exists():
            raise AudioError(f"BGM 파일이 없습니다: {bed_path}")
        bed = _load(str(bed_path))
        if len(bed) < total:
            bed = np.tile(bed, int(np.ceil(total / len(bed))))
        bed = _compress_bed(bed[:total])
        fi, fo = int(0.5 * SR), int(1.1 * SR)
        env_d = _duck_envelope(voice)

        preset = bgm_preset(getattr(cfg, "bgm_gain", "normal") if cfg else "normal")
        # 컴프레션한 BGM 의 실제 음량을 재서, 말이 없을 때 목표 음량이 되도록 맞춘다
        gap_gain_db = float(preset["gap_db"]) - _rms_db(bed)
        gains = 10.0 ** ((gap_gain_db - float(preset["duck_db"]) * env_d) / 20.0)
        bed_sig = bed * gains
        bed_sig[:fi] *= np.linspace(0, 1, fi) ** 2
        bed_sig[-fo:] *= np.linspace(1, 0, fo) ** 1.5
        mix_sig = mix_sig + bed_sig

        ctrl = int(0.05 * SR)
        m = total // ctrl
        if m > 2:
            frames = bed_sig[: m * ctrl].reshape(m, ctrl)
            fr_db = np.array([_rms_db(f) for f in frames])
            ev = env_d[: m * ctrl].reshape(m, ctrl).mean(axis=1)
            # 앞·뒤 페이드 구간은 빼고 잰다 (페이드가 '말 사이' 값을 끌어내림)
            ok = np.ones(m, bool)
            ok[: max(1, int(0.8 / 0.05))] = False
            ok[max(0, m - int(1.6 / 0.05)):] = False
            speech = (ev > 0.55) & ok
            gaps = (ev < 0.05) & ok
            info["bed_speech_db"] = round(float(np.median(fr_db[speech])), 1) if speech.any() else None
            info["bed_gap_db"] = round(float(np.median(fr_db[gaps])), 1) if gaps.any() else None
        info["voice_db"] = round(_rms_db(voice), 1)
        info["bed"] = str(bed_path)
        info["bed_label"] = str(preset["label"])
        info["duck"] = True
        if log:
            gap = f"{info['bed_gap_db']:.0f}" if info["bed_gap_db"] is not None else "?"
            sp = f"{info['bed_speech_db']:.0f}" if info["bed_speech_db"] is not None else "?"
            log(f"BGM {info['bed_label']} · {Path(bed_path).name} · "
                f"말 사이 {gap} dB / 말할 때 {sp} dB (내레이션 {info['voice_db']:.0f} dB)")

    mix_sig = mix_sig + sfx

    peak = float(np.max(np.abs(mix_sig)))
    if peak > 0.98:
        mix_sig = mix_sig / peak * 0.97
    st = np.stack([mix_sig, mix_sig], axis=1).astype(np.float32)
    pcm = (np.clip(st, -1, 1) * 32767).astype(np.int16)
    workdir = Path(workdir)
    raw_path = workdir / "audio" / "mix_raw.wav"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(raw_path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    if log:
        log(f"오디오 믹스 완료 · {len(mix_sig) / SR:.1f}초 · peak {peak:.2f}")

    final_path = workdir / "audio" / "final.m4a"
    ffmpeg_util.ffmpeg(["-i", str(raw_path), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(final_path)],
                       desc="음량 정규화")
    return {"path": str(final_path), "duration": round(len(mix_sig) / SR, 3),
            "peak": round(peak, 3), **info}
