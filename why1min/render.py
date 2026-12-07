"""에피소드 JSON -> 1080x1920 / 30fps 영상 (1·2편과 같은 화면).

3·4편에서 쓴 render.py 를 데이터 기반으로 다듬었다.
  - 좌상단 ● 왜 그런지 1분 배너
  - 위쪽 라벨(pill), 중앙 큰 글씨 2줄, 그 아래 작은 설명
  - 4번 장면 반전 키워드 카드(회전하는 원 + 밑줄 + 설명)
  - 마지막 장면 구독 CTA
  - 하단 Pretendard Black 굵은 자막, **강조**는 노란색
  - 장면 전환 흰 플래시, 켄번즈 줌/팬, 비네트, 스크림
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import ffmpeg_util, theme
from . import timeline as tl
from .theme import (AMBER, BONE, CYAN, F, H, RED, W, WHITE, clamp, ease_out, fade, fit_size,
                    kb, rr, rich)

COL = {"w": WHITE, "y": AMBER, "r": RED, "s": BONE}
PUNCT_END = ",.!?…'\"”’)]}"
PUNCT_OPEN = "([{\"'“‘"


class RenderError(RuntimeError):
    """사용자에게 그대로 보여 줄 수 있는 한국어 오류."""


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    r = max(w / img.width, h / img.height)
    return img.resize((max(1, int(img.width * r + 0.5)), max(1, int(img.height * r + 0.5))),
                      Image.LANCZOS)


def _vignette() -> Image.Image:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx - W / 2) / (W / 2)
    ny = (yy - H / 2) / (H / 2)
    r = np.sqrt(nx ** 2 * 0.82 + ny ** 2 * 0.62)
    a = np.clip((r - 0.52) / 0.85, 0, 1) ** 1.5 * 190
    out = np.zeros((H, W, 4), np.uint8)
    out[:, :, 3] = a.astype(np.uint8)
    return Image.fromarray(out)


def _scrim(top_a: int = 170, bot_a: int = 232) -> Image.Image:
    a = np.zeros((H, W, 4), np.float32)
    yy = np.arange(H) / H
    val = np.where(yy < 0.26, top_a * np.clip(1 - yy / 0.26, 0, 1) ** 1.2,
                   np.where(yy > 0.48, bot_a * np.clip((yy - 0.48) / 0.52, 0, 1) ** 1.25, 0))
    a[:, :, 0] = 3
    a[:, :, 1] = 5
    a[:, :, 2] = 10
    a[:, :, 3] = np.clip(val, 0, 255)[:, None]
    return Image.fromarray(a.astype(np.uint8))


VIG = _vignette()
SCRIM = _scrim()


class Renderer:
    def __init__(self, episode: Dict[str, Any], cfg=None,
                 tts_lines: Optional[Sequence[Dict[str, Any]]] = None) -> None:
        self.ep = episode
        self.cfg = cfg
        raw_lines: List[Dict[str, Any]] = list(episode.get("lines") or [])
        self.scenes: List[Dict[str, Any]] = list(episode.get("scenes") or [])
        if len(raw_lines) != len(self.scenes):
            raise RenderError("대사 줄 수와 장면 수가 다릅니다. 대본 JSON을 확인해 주세요.")
        self.start = float(episode.get("start") or 0.14)
        self.end = float(episode.get("end") or 0.0)
        self.starts: List[float] = list(episode.get("starts") or [])
        if not self.starts or not self.end:
            probe = self._with_timing(raw_lines, tts_lines, [], 0.0)
            meta = tl.build_timeline(probe, lead=self.start)
            self.starts, self.end = meta["starts"], meta["end"]
        # 대사마다 실제 음성 길이와 단어 경계를 붙인다 (episode.json 에는 저장하지 않는다)
        self.lines = self._with_timing(raw_lines, tts_lines, self.starts, self.end)
        self.n = len(self.lines)
        self.subt, self.cue = tl.build_subtitles(self.lines, self.starts, self.end)
        self.cta_t = self._find_cta_time()
        self.brand = getattr(cfg, "brand", "왜 그런지 1분") if cfg else "왜 그런지 1분"
        self.show_brand = bool(getattr(cfg, "show_brand", True)) if cfg else True
        self.sub_size = int(getattr(cfg, "subtitle_size", 66)) if cfg else 66
        self.sub_y = int(getattr(cfg, "subtitle_y", 1288)) if cfg else 1288
        self.bases: Dict[str, Image.Image] = {}
        self._fonts: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}
        # 긴 장면(6초 이상)은 4~5초 지점에서 한 번 더 컷을 넣어 리듬을 만든다 (1·2편 방식)
        self.cuts: List[float] = []
        for i, sc in enumerate(self.scenes):
            if sc.get("reveal") or sc.get("cta"):
                continue
            t0 = self.starts[i]
            t1 = self.starts[i + 1] if i + 1 < self.n else self.end
            if t1 - t0 > 6.0:
                self.cuts.append(t0 + (t1 - t0) * 0.52)

    # ------------------------------------------------------------ 준비
    @staticmethod
    def _with_timing(lines: Sequence[Dict[str, Any]],
                     tts_lines: Optional[Sequence[Dict[str, Any]]],
                     starts: Sequence[float], end: float) -> List[Dict[str, Any]]:
        """대사마다 dur(초)와 단어 경계를 붙인다.

        episode.json 은 사용자가 고칠 수 있도록 text·pad 만 담고, 음성의 실제 길이와
        단어 시각은 렌더할 때만 붙인다. 그래야 자막이 말소리에 맞춰 바뀐다.
        """
        out: List[Dict[str, Any]] = []
        for i, ln in enumerate(lines):
            d = dict(ln)
            src = tts_lines[i] if tts_lines and i < len(tts_lines) else None
            if src:
                if not d.get("dur") and src.get("dur"):
                    d["dur"] = float(src["dur"])
                if src.get("words"):
                    d["words"] = src["words"]
            if not d.get("dur"):
                pad = float(d.get("pad") or 0.0)
                if i + 1 < len(starts):
                    d["dur"] = max(0.3, float(starts[i + 1]) - float(starts[i]) - pad)
                elif end and i < len(starts):
                    d["dur"] = max(0.3, end - float(starts[i]) - pad)
                else:
                    d["dur"] = 0.0
            out.append(d)
        return out

    def _find_cta_time(self) -> Optional[float]:
        """마지막 대사에서 '구독'을 말하는 순간 (배지를 그때 띄운다)."""
        if not self.n:
            return None
        base = self.starts[-1]
        for w in (self.lines[-1].get("words") or []):
            if "구독" in str(w.get("w") or ""):
                return max(base, base + float(w.get("t") or 0.0) - 0.15)
        for ci, chunk in enumerate(self.subt[-1]):
            if "구독" in "".join(c for c, _ in chunk):
                return max(base, self.cue[-1][ci][0] - 0.12)
        return max(base, base + 0.10)

    def _f(self, name: str, size: int):
        key = (name, int(size))
        if key not in self._fonts:
            self._fonts[key] = F(name, int(size))
        return self._fonts[key]

    def prepare(self) -> None:
        images = self.ep.get("images") or {}
        for k in "abcd":
            path = images.get(k)
            if not path or not Path(path).exists():
                raise RenderError(f"{k} 이미지 파일이 없습니다: {path}")
            im = _cover(Image.open(path).convert("RGB"), W, H).filter(ImageFilter.GaussianBlur(0.4))
            x = (im.width - W) // 2
            y = (im.height - H) // 2
            self.bases[k] = im.crop((x, y, x + W, y + H))

    # ------------------------------------------------------------ 그리기 도구
    def pill(self, img: Image.Image, t: float, t0: float, text: str, y: int = 170,
             size: int = 34, accent=AMBER, alpha: int = 232) -> None:
        a = fade(t, t0, 0.22)
        if a <= 0 or not text:
            return
        f = self._f("Pretendard-ExtraBold.otf", size)
        w = f.getlength(text) + 86
        x0 = (W - w) / 2
        y0 = y - (1 - ease_out(fade(t, t0, 0.28))) * 26
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        d.rounded_rectangle((x0, y0, x0 + w, y0 + 62), radius=31,
                            fill=(8, 14, 24, int(alpha * a)),
                            outline=tuple(accent) + (int(190 * a),), width=2)
        d.ellipse((x0 + 24, y0 + 26, x0 + 36, y0 + 38), fill=tuple(accent) + (int(240 * a),))
        d.text((x0 + 48, y0 + 32), text, font=f, fill=(250, 248, 242, int(248 * a)), anchor="lm")
        img.alpha_composite(lay)

    def channel_mark(self, img: Image.Image, alpha: float = 0.95) -> None:
        if not self.show_brand or alpha <= 0:
            return
        f = self._f("Pretendard-ExtraBold.otf", 27)
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        d.ellipse((62, 60, 82, 80), fill=RED + (int(245 * alpha),))
        d.text((94, 72), self.brand, font=f, fill=(255, 255, 255, int(240 * alpha)), anchor="lm")
        img.alpha_composite(lay)

    def draw_top_big(self, img: Image.Image, t: float, i: int, sc: Dict[str, Any],
                     ybase: int = 700, small_dy: int = 44) -> None:
        t0 = self.starts[i]
        if sc.get("top"):
            self.pill(img, t, t0 + 0.02, sc["top"], y=158, size=33)
        d = ImageDraw.Draw(img)
        bigs = sc.get("big") or []
        if not bigs:
            return
        # 두 줄이 화면 폭(930px)을 넘지 않도록 글자 크기를 줄인다
        def _measured(line) -> str:
            segs = _pad_glued([(str(s[0]), WHITE) for s in line if str(s[0])])
            return "".join(s[0] for s in segs)
        size = 112
        while size > 64:
            f = self._f("Pretendard-Black.otf", size)
            if all(f.getlength(_measured(line)) <= 930 for line in bigs):
                break
            size -= 4
        f = self._f("Pretendard-Black.otf", size)
        starts = [t0 + 0.10 + k * 0.22 for k in range(len(bigs))]
        y = ybase - (len(bigs) - 1) * int(size * 1.02)
        lh = int(size * 1.34)
        for k, line in enumerate(bigs):
            segs = [(str(s[0]), COL.get(str(s[1]) if len(s) > 1 else "w", WHITE))
                    for s in line if str(s[0])]
            segs = _pad_glued(segs)
            rich(d, y + k * lh, segs, f, stroke=max(8, int(size * 0.105)), t=t, t0=starts[k],
                 dur=0.20, dist=26)
        if sc.get("small"):
            a = fade(t, starts[-1] + 0.30, 0.25)
            if a > 0:
                fs = 36
                txt = str(sc["small"])
                fs = fit_size(txt, "Pretendard-SemiBold.otf", fs, 900)
                f2 = self._f("Pretendard-SemiBold.otf", fs)
                w = f2.getlength(txt)
                y2 = y + len(bigs) * lh + small_dy + int(size * 0.06)
                lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                dl = ImageDraw.Draw(lay)
                dl.rounded_rectangle((W / 2 - w / 2 - 26, y2 - 30, W / 2 + w / 2 + 26, y2 + 30),
                                     radius=30, fill=(6, 10, 18, int(150 * a)))
                img.alpha_composite(lay)
                ImageDraw.Draw(img).text((W / 2, y2), txt, font=f2,
                                         fill=(228, 226, 218, int(235 * a)), anchor="mm")

    def draw_reveal(self, img: Image.Image, t: float, i: int, sc: Dict[str, Any]) -> None:
        t0 = self.starts[i]
        rv = sc.get("reveal") or {}
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dl = ImageDraw.Draw(lay)
        a0 = fade(t, t0 + 0.05, 0.5)
        if a0 > 0:
            for k, radius in enumerate((300, 380, 470)):
                dl.ellipse((W / 2 - radius, 760 - radius, W / 2 + radius, 760 + radius),
                           outline=tuple(AMBER) + (int((46 - k * 12) * a0),), width=2)
        img.alpha_composite(lay)
        if rv.get("kicker"):
            self.pill(img, t, t0 + 0.02, rv["kicker"], y=470, size=32, accent=(255, 224, 92))
        kw = str(rv.get("keyword") or "").strip()
        if not kw:
            return
        d = ImageDraw.Draw(img)
        size = 118
        while self._f("Pretendard-Black.otf", size).getlength(kw) > 900 and size > 56:
            size -= 4
        f = self._f("Pretendard-Black.otf", size)
        y = 690
        rich(d, y, [(kw, AMBER)], f, stroke=max(9, int(size * 0.11)), t=t, t0=t0 + 0.18,
             dur=0.24, dist=34)
        a = fade(t, t0 + 0.55, 0.35)
        if a > 0:
            tw = f.getlength(kw) * min(1, a)
            d.rectangle((W / 2 - tw / 2, y + size + 26, W / 2 + tw / 2, y + size + 36),
                        fill=AMBER + (235,))
        a2 = fade(t, t0 + 0.70, 0.3)
        if a2 > 0:
            f2 = self._f("Pretendard-SemiBold.otf", 40)
            for k, line in enumerate(str(rv.get("sub") or "").split("\n")):
                if not line.strip():
                    continue
                d.text((W / 2, y + size + 100 + k * 62), line.strip(), font=f2,
                       fill=(238, 235, 226, int(238 * a2)), anchor="mm",
                       stroke_width=6, stroke_fill=(0, 0, 0, int(200 * a2)))

    def draw_cta(self, img: Image.Image, t: float, i: int, sc: Dict[str, Any]) -> None:
        """엔딩 CTA: 채널 띠 + 빨간 '구독 · 좋아요' 배지 (CTA_ENDING.md 규칙)."""
        t0 = self.starts[i]
        cta_on = bool(getattr(self.cfg, "cta_enabled", True)) if self.cfg else True
        d = ImageDraw.Draw(img)
        a = fade(t, t0 + 0.10, 0.25)
        if a > 0:
            f = self._f("Pretendard-SemiBold.otf", 36)
            txt = f"{self.brand} · 매일 1분 과학"
            w = f.getlength(txt) + 60
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            dl = ImageDraw.Draw(lay)
            dl.rounded_rectangle((W / 2 - w / 2, 486, W / 2 + w / 2, 556), radius=35,
                                 fill=(10, 12, 20, int(190 * a)),
                                 outline=AMBER + (int(120 * a),), width=2)
            img.alpha_composite(lay)
            d.text((W / 2, 521), txt, font=f, fill=(250, 244, 226, int(240 * a)), anchor="mm")
        if not cta_on:
            return
        tc = self.cta_t if self.cta_t is not None else t0 + 0.10
        a2 = fade(t, tc, 0.26)
        if a2 <= 0:
            return
        p = ease_out(fade(t, tc, 0.40))
        sc2 = 1 + 0.06 * (1 - p)
        al = int(255 * a2)
        cx, cy = W / 2, 1046
        bw, bh = 624 * sc2, 126 * sc2
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dl = ImageDraw.Draw(lay)
        rr(dl, (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2, ), int(bh / 2),
           fill=(214, 46, 40, int(245 * a2)))
        img.alpha_composite(lay)
        d = ImageDraw.Draw(img)
        self._bell(d, cx - 214 * sc2, cy - 2, 30 * sc2, (255, 255, 255, al))
        d.text((cx + 26 * sc2, cy + 2), "구독 · 좋아요",
               font=self._f("Pretendard-Black.otf", int(54 * sc2)),
               fill=(255, 255, 255, al), anchor="mm")
        d.text((cx, cy + bh / 2 + 42), "부탁드립니다",
               font=self._f("Pretendard-ExtraBold.otf", 40),
               fill=(255, 238, 206, al), anchor="mm",
               stroke_width=6, stroke_fill=(0, 0, 0, al))

    @staticmethod
    def _bell(d: ImageDraw.ImageDraw, cx: float, cy: float, s: float, col) -> None:
        w = max(3, int(s * 0.17))
        d.pieslice((cx - s, cy - s * 1.15, cx + s, cy + s * 0.55), 180, 360, outline=col, width=w)
        d.line((cx - s, cy - s * 0.30, cx - s, cy + s * 0.40), fill=col, width=w)
        d.line((cx + s, cy - s * 0.30, cx + s, cy + s * 0.40), fill=col, width=w)
        d.line((cx - s * 1.18, cy + s * 0.40, cx + s * 1.18, cy + s * 0.40), fill=col, width=w)
        d.arc((cx - s * 0.32, cy + s * 0.36, cx + s * 0.32, cy + s * 0.92), 0, 180, fill=col, width=w)
        d.line((cx, cy - s * 1.34, cx, cy - s * 1.14), fill=col, width=w)

    def subtitles(self, img: Image.Image, t: float, i: int, y: Optional[int] = None) -> None:
        chunks = self.subt[i]
        spans = self.cue[i]
        # 자막이 바뀌는 순간에 두 조각이 겹쳐 보이지 않도록, 지금 시각의 조각 하나만 그린다
        live = [k for k in range(len(chunks))
                if spans[k][0] - 0.02 <= t <= spans[k][1] + 0.06]
        if not live:
            return
        for ci in (live[-1],):
            ch = chunks[ci]
            ca, cb = spans[ci]
            segs = self._segs_of(ch)
            base = self.sub_size
            f = None
            wrapped = None
            for fs in (base, base - 6, base - 12, max(44, base - 18)):
                f = self._f("Pretendard-Black.otf", fs)
                wrapped = tl_wrap(segs, f, 930)
                if len(wrapped) <= 2:
                    break
            wrapped = (wrapped or [])[-2:]
            if len(wrapped) == 2 and len("".join(x for x, _ in wrapped[1]).strip()) <= 6:
                tot = sum(f.getlength("".join(x for x, _ in ln)) for ln in wrapped)
                w2 = tl_wrap(segs, f, tot * 0.60)
                if len(w2) == 2:
                    wrapped = w2
            if fade(t, ca, 0.14) <= 0:
                continue
            lh = int(f.size * 1.30)
            base_y = self.sub_y if y is None else y
            yy = base_y - (len(wrapped) - 1) * lh
            dy = int((1 - ease_out(fade(t, ca, 0.24))) * 16)
            for li, wsegs in enumerate(wrapped):
                d = ImageDraw.Draw(img)
                rich(d, yy + li * lh + dy, wsegs, f, stroke=max(7, int(f.size * 0.14)),
                     t=t, t0=ca, dur=0.12, dist=0)

    @staticmethod
    def _segs_of(chunk) -> List[Tuple[str, tuple]]:
        segs: List[Tuple[str, tuple]] = []
        cur, curhl = "", None
        for ch, hl in chunk:
            if hl != curhl and cur:
                segs.append((cur, AMBER if curhl else WHITE))
                cur = ""
            curhl = hl
            cur += ch
        if cur:
            segs.append((cur, AMBER if curhl else WHITE))
        if segs:
            segs[0] = (segs[0][0].lstrip(), segs[0][1])
            segs[-1] = (segs[-1][0].rstrip(), segs[-1][1])
        return [s for s in segs if s[0]]

    # ------------------------------------------------------------ 한 프레임
    def scene_index(self, t: float) -> int:
        idx = 0
        for i, s in enumerate(self.starts):
            if t >= s - 1e-9:
                idx = i
        return idx

    def frame(self, t: float) -> Image.Image:
        if not self.bases:
            self.prepare()
        i = self.scene_index(t)
        sc = self.scenes[i]
        t0 = self.starts[i]
        t1 = self.starts[i + 1] if i + 1 < self.n else self.end
        pan = sc.get("pan") or [[540, 1000], [540, 1000]]
        z0, z1 = float(sc["z"][0]), float(sc["z"][1])
        cut = next((c for c in self.cuts if t0 < c < t1), None)
        if cut is None:
            p = clamp((t - t0) / max(1e-6, t1 - t0))
            z = z0 + (z1 - z0) * p
            cx = float(pan[0][0]) + (float(pan[1][0]) - float(pan[0][0])) * p
            cy = float(pan[0][1]) + (float(pan[1][1]) - float(pan[0][1])) * p
        elif t < cut:
            p = ease_out(clamp((t - t0) / max(1e-6, cut - t0)))
            z = z0 + (z1 - z0) * 0.62 * p
            cx = float(pan[0][0]) + (float(pan[1][0]) - float(pan[0][0])) * 0.62 * p
            cy = float(pan[0][1]) + (float(pan[1][1]) - float(pan[0][1])) * 0.62 * p
        else:
            zm2 = min(1.45, z0 + (z1 - z0) * 0.62 + 0.09)
            sx = float(pan[0][0]) + (float(pan[1][0]) - float(pan[0][0])) * 0.70
            sy = float(pan[0][1]) + (float(pan[1][1]) - float(pan[0][1])) * 0.70
            p = clamp((t - cut) / max(1e-6, t1 - cut))
            z = zm2 + (z1 - zm2) * p
            cx = sx + (float(pan[1][0]) - sx) * p
            cy = sy + (float(pan[1][1]) - sy) * p
        img = kb2(self.bases.get(str(sc.get("img") or "a")), z, cx, cy).convert("RGBA")
        if sc.get("dim"):
            img = Image.blend(img, Image.new("RGBA", (W, H), (2, 4, 9, 255)), float(sc["dim"]))
        img.alpha_composite(SCRIM)
        img.alpha_composite(VIG)
        for s in list(self.starts[1:]) + self.cuts:
            if 0 <= t - s < 0.06:
                img = Image.blend(img, Image.new("RGBA", (W, H), (255, 255, 255, 255)),
                                  0.12 * (1 - (t - s) / 0.06))
        if sc.get("reveal"):
            self.draw_reveal(img, t, i, sc)
        elif sc.get("cta"):
            self.draw_cta(img, t, i, sc)
            # 배지가 '구독 · 좋아요 / 부탁드립니다'를 이미 보여 주므로 작은 설명은 빼고 그린다
            self.draw_top_big(img, t, i, {"big": sc.get("big") or [],
                                          "small": ""}, ybase=740, small_dy=40)
        else:
            self.draw_top_big(img, t, i, sc)
        self.subtitles(img, t, i, y=(1476 if sc.get("cta") else None))
        if not sc.get("cta"):
            self.channel_mark(img, 0.95)
        if t < 0.18:
            img = Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 255)), img, t / 0.18)
        if t > self.end - 0.45:
            img = Image.blend(img, Image.new("RGBA", (W, H), (0, 0, 0, 255)),
                              clamp((t - (self.end - 0.45)) / 0.45))
        return img

    # ------------------------------------------------------------ 출력
    def render_video(self, out_path: str, progress: Optional[Callable[[float, str], None]] = None,
                     cancel_event=None, preset: str = "medium", crf: int = 19) -> str:
        self.prepare()
        frames = int(round(self.end * theme.FPS))
        exe = ffmpeg_util.find_ffmpeg()
        cmd = [exe, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", str(theme.FPS), "-i", "-",
               "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path]
        err_file = tempfile.TemporaryFile()
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err_file,
                             creationflags=(0x08000000 if os.name == "nt" else 0))
        try:
            for fr in range(frames):
                if cancel_event is not None and cancel_event.is_set():
                    try:
                        p.stdin.close()
                    except Exception:
                        pass
                    p.terminate()
                    raise RenderError("사용자가 작업을 중지했습니다.")
                img = self.frame(fr / theme.FPS).convert("RGB")
                try:
                    p.stdin.write(img.tobytes())
                except (BrokenPipeError, OSError):
                    break
                if fr % 10 == 0 and progress:
                    progress(fr / max(1, frames), f"영상 렌더 {fr}/{frames} 프레임")
            try:
                p.stdin.close()
            except Exception:
                pass
        finally:
            try:
                if p.poll() is None:
                    p.wait(timeout=180)
            except Exception:
                p.kill()
        err = b""
        try:
            err_file.seek(0)
            err = err_file.read() or b""
            err_file.close()
        except Exception:
            pass
        if p.returncode not in (0, None):
            raise RenderError("영상 인코딩에 실패했습니다.\n"
                              + err.decode("utf-8", "replace")[-600:])
        if progress:
            progress(1.0, "영상 렌더 완료")
        return out_path

    def save_still(self, t: float, path: str) -> str:
        if not self.bases:
            self.prepare()
        self.frame(t).convert("RGB").save(path)
        return path


def _pad_glued(segs: List[Tuple[str, tuple]]) -> List[Tuple[str, tuple]]:
    """직접 고친 JSON 에서 조각 사이 띄어쓰기가 빠져도 '정말기분'처럼 붙지 않게."""
    out: List[Tuple[str, tuple]] = []
    for text, col in segs:
        if not text:
            continue
        if out and out[-1][0] and not out[-1][0].endswith(" ") and not text.startswith(" "):
            if text[0] not in PUNCT_END and out[-1][0][-1] not in PUNCT_OPEN:
                out[-1] = (out[-1][0] + " ", out[-1][1])
        out.append((text, col))
    return out


def kb2(base: Image.Image, z: float, cx: float, cy: float) -> Image.Image:
    """1080 기준 좌표로 확대/이동 (3·4편과 같은 방식)."""
    if base is None:
        raise RenderError("배경 이미지가 준비되지 않았습니다.")
    w, h = W / max(1.0, z), H / max(1.0, z)
    x0 = min(max(cx - w / 2, 0), W - w)
    y0 = min(max(cy - h / 2, 0), H - h)
    return base.crop((int(x0), int(y0), int(x0 + w), int(y0 + h))).resize((W, H), Image.BILINEAR)


def tl_wrap(segs: Sequence[Tuple[str, tuple]], font: ImageFont.FreeTypeFont,
            maxw: float) -> List[List[Tuple[str, tuple]]]:
    """색 조각을 유지하면서 폭에 맞춰 줄바꿈한다.

    띄어쓰기에서만 끊고, 색이 다른 조각이 붙어 있는 단어('1분 지식으로')는
    한 단어로 보고 통째로 넘긴다.
    """
    # 1) 글자 단위 (글자, 색) 로 펼치기
    chars: List[Tuple[str, tuple]] = []
    for txt, col in segs:
        for ch in txt:
            chars.append((ch, col))
    # 2) 공백 기준 단어 묶음
    words: List[List[Tuple[str, tuple]]] = []
    cur: List[Tuple[str, tuple]] = []
    spaces: List[bool] = []
    pending_space = False
    for ch, col in chars:
        if ch == " ":
            if cur:
                words.append(cur)
                spaces.append(pending_space)
                cur = []
                pending_space = True
            else:
                pending_space = True
            continue
        cur.append((ch, col))
    if cur:
        words.append(cur)
        spaces.append(pending_space)
    if not words:
        return []

    def wlen(word: List[Tuple[str, tuple]]) -> float:
        total = 0.0
        for txt, _ in _runs(word):
            total += font.getlength(txt)
        return total

    lines: List[List[Tuple[str, tuple]]] = []
    line: List[Tuple[str, tuple]] = []
    linew = 0.0
    spw = font.getlength(" ")
    for wi, word in enumerate(words):
        ww = wlen(word)
        add = (spw if line else 0) + ww
        if line and linew + add > maxw:
            lines.append(line)
            line = list(word)
            linew = ww
        else:
            if line:
                line.append((" ", line[-1][1] if line else (255, 255, 255)))
            line.extend(word)
            linew += add
    if line:
        lines.append(line)
    out: List[List[Tuple[str, tuple]]] = []
    for ln in lines:
        runs = _runs(ln)
        if runs:
            out.append(runs)
    return out


def _runs(chars: Sequence[Tuple[str, tuple]]) -> List[Tuple[str, tuple]]:
    """글자 목록에서 같은 색끼리 묶은 조각으로."""
    out: List[Tuple[str, tuple]] = []
    for ch, col in chars:
        if out and out[-1][1] == col:
            out[-1] = (out[-1][0] + ch, col)
        else:
            out.append((ch, col))
    return out
