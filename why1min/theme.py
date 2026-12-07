"""'왜 그런지 1분' 화면 도구 (1080x1920, 30fps).

1·2편에서 쓰던 theme.py 를 그대로 가져와 폰트 경로만 패키지 assets 로 바꿨다.
색, 스크림, 자막 그리기, 단어 경계 자막 묶기 규칙이 1·2편과 동일하다.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
BW, BH = int(W * 1.6), int(H * 1.6)   # Ken Burns 여유를 둔 기준 캔버스

INK = (6, 10, 18)
WHITE = (255, 255, 255)
BONE = (236, 232, 224)
DIM = (186, 190, 198)
RED = (232, 66, 58)
AMBER = (255, 203, 92)
CYAN = (128, 208, 255)
GOLD = (219, 178, 92)
STEEL = (150, 168, 190)

_HERE = Path(__file__).resolve().parent


def _font_dir() -> Path:
    """폰트 폴더. PyInstaller onefile 로 묶으면 sys._MEIPASS/assets 를 쓴다."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / "assets"
    return _HERE.parent / "assets"


_cache: dict = {}


def F(name: str, size: int) -> ImageFont.FreeTypeFont:
    key = (name, int(size))
    if key not in _cache:
        path = _font_dir() / name
        if not path.exists():
            raise FileNotFoundError(f"폰트 파일이 없습니다: {path}")
        _cache[key] = ImageFont.truetype(str(path), int(size))
    return _cache[key]


def clamp(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return max(a, min(b, x))


def ease_out(x: float) -> float:
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_io(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


def fade(t: float, t0: float, dur: float = 0.20) -> float:
    return clamp((t - t0) / dur)


def cover(img: Image.Image, w: int, h: int) -> Image.Image:
    r = max(w / img.width, h / img.height)
    return img.resize((max(1, int(img.width * r + 0.5)), max(1, int(img.height * r + 0.5))),
                      Image.LANCZOS)


def base_prep(path: str, sharpen: bool = True) -> Image.Image:
    im = cover(Image.open(path).convert("RGB"), BW, BH)
    if sharpen:
        im = im.filter(ImageFilter.UnsharpMask(radius=2.2, percent=68, threshold=2))
    return im


def kb(base: Image.Image, t: float, t0: float, t1: float, f0: float, f1: float,
       c0: tuple, c1: tuple) -> Image.Image:
    """f = 보이는 비율(작을수록 확대), c = 기준 캔버스 좌표의 중심."""
    p = ease_io(clamp((t - t0) / max(0.001, t1 - t0)))
    f = f0 + (f1 - f0) * p
    cx = c0[0] + (c1[0] - c0[0]) * p
    cy = c0[1] + (c1[1] - c0[1]) * p
    vw, vh = BW * f, BH * f
    x0 = min(max(cx - vw / 2, 0), BW - vw)
    y0 = min(max(cy - vh / 2, 0), BH - vh)
    return base.crop((int(x0), int(y0), int(x0 + vw), int(y0 + vh))).resize((W, H), Image.BILINEAR)


def _grad(top_a: float, bot_a: float, tint=(4, 8, 16)) -> Image.Image:
    a = np.zeros((H, W, 4), np.float32)
    yy = np.arange(H) / H
    val = np.where(yy < 0.26, top_a * (1 - yy / 0.26),
                   np.where(yy > 0.52, bot_a * np.clip((yy - 0.52) / 0.48, 0, 1) ** 1.25, 0))
    a[:, :, 0], a[:, :, 1], a[:, :, 2] = tint
    a[:, :, 3] = np.clip(val, 0, 255)[:, None]
    return Image.fromarray(a.astype(np.uint8))


SCRIM = _grad(150, 250)
SCRIM_SOFT = _grad(110, 220)


def rr(d: ImageDraw.ImageDraw, box, r: int, **kw) -> None:
    d.rounded_rectangle(box, radius=r, **kw)


def rich(d: ImageDraw.ImageDraw, y: float, segs, font: ImageFont.FreeTypeFont, stroke: int = 9,
         t: float | None = None, t0: float = 0.0, dur: float = 0.16, dist: int = 16,
         center: int = 540, shadow: bool = True, alpha: float = 1.0, spacing: int = 0) -> float:
    a = fade(t, t0, dur) * alpha if t is not None else alpha
    if a <= 0:
        return 0.0
    dy = int((1 - ease_out(clamp((t - t0) / (dur + 0.10)))) * dist) if t is not None else 0
    al = int(255 * a)
    widths = [(s[2] if len(s) > 2 else font).getlength(s[0]) for s in segs]
    total = sum(widths) + spacing * max(0, len(segs) - 1)
    x = center - total / 2
    for i, s in enumerate(segs):
        txt, rgb = s[0], s[1]
        f = s[2] if len(s) > 2 else font
        if txt:
            if shadow:
                d.text((x, y + dy + 7), txt, font=f, fill=(0, 0, 0, int(al * 0.55)),
                       stroke_width=stroke, stroke_fill=(0, 0, 0, int(al * 0.55)))
            d.text((x, y + dy), txt, font=f, fill=tuple(rgb) + (al,), stroke_width=stroke,
                   stroke_fill=(0, 0, 0, al))
        x += widths[i] + spacing
    return total


def fit_size(text: str, name: str, size: int, maxw: int = 900) -> int:
    while size > 24 and F(name, size).getlength(text) > maxw:
        size -= 2
    return size


# ---------------- 자막 묶기 (1·2편 build_cues 와 동일 규칙) ----------------
def build_cues(lines: dict, starts: dict, max_chars: int = 13, max_dur: float = 2.9,
               keep=()) -> list:
    """TTS 단어 경계를 짧은 자막 큐로 묶는다 (절대 시각).

    keep: 두 큐로 갈라지면 안 되는 문구.
    """
    cues: list = []
    for k, v in lines.items():
        st = starts[k]
        words = v.get("words") or []
        if not words:
            continue
        cur, cur_t0, cur_end, cur_txt = [], None, None, ""
        for wd in words:
            cand = (cur_txt + " " + wd["w"]).strip()
            wend = wd["t"] + wd["d"]
            too_long = len(re.sub(r"\s", "", cand)) > max_chars
            too_slow = cur_t0 is not None and (wend - cur_t0) > max_dur
            if cur and (too_long or too_slow):
                cues.append([st + cur_t0 - 0.05, st + cur_end + 0.10, cur_txt])
                cur, cur_txt, cur_t0 = [], "", None
                cand = wd["w"]
            if cur_t0 is None:
                cur_t0 = wd["t"]
            cur.append(wd["w"])
            cur_txt = cand
            cur_end = wend
        if cur_txt:
            cues.append([st + cur_t0 - 0.05, st + cur_end + 0.16, cur_txt])

    if keep:
        merged = True
        while merged:
            merged = False
            for i in range(len(cues) - 1):
                joined = cues[i][2] + " " + cues[i + 1][2]
                cut = len(cues[i][2])
                for ph in keep:
                    pos = joined.find(ph)
                    while pos != -1:
                        if pos < cut < pos + len(ph):
                            cues[i] = [cues[i][0], cues[i + 1][1], joined]
                            del cues[i + 1]
                            merged = True
                            break
                        pos = joined.find(ph, pos + 1)
                    if merged:
                        break
                if merged:
                    break
    return [tuple(c) for c in cues]


def seg_text(text: str, emph, emph_color=AMBER, base=WHITE) -> list:
    """큐 문장을 강조 키워드 기준으로 색이 다른 조각으로 나눈다.

    emph: 키워드 목록 또는 {키워드: rgb}
    """
    if not emph:
        return [(text, base)]
    cmap = emph if isinstance(emph, dict) else {k: emph_color for k in emph}
    pat = "(" + "|".join(re.escape(e) for e in sorted(cmap, key=len, reverse=True)) + ")"
    parts = re.split(pat, text)
    return [(p, cmap.get(p, base)) for p in parts if p]
