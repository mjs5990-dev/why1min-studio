"""주제 1줄 -> '왜 그런지 1분' 대본·연출·메타데이터(JSON).

구조는 1·2편에서 쓴 것과 같다.
  후킹(1장면) -> 몰입·사례(2~3장면) -> 반전 키워드 카드(4장면) -> 정리(5장면) -> CTA(6장면)
LLM 은 OpenAI(gpt-4o-mini 등) · Google Gemini(무료 한도) · 데모(키 불필요) 중에서 고른다.
어떤 제공자를 쓰든 결과는 항상 같은 Episode 로 정리되어, 렌더·자막·효과음이 같은 코드로 이어진다.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from . import theme
from .config import LLM_MODELS

OPENAI_URL = "https://api.openai.com/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"

DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

# Gemini 가 모델을 은퇴시키면 404 + "no longer available to new users" 가 온다.
# (2026-12: gemini-2.5-flash) 그럴 때 차례대로 다시 시도한다.
GEMINI_UNAVAILABLE_HINTS = ("no longer available", "not found", "is not supported",
                            "does not exist")

COLOR_MAP = {"w": theme.WHITE, "y": theme.AMBER, "r": theme.RED, "s": (226, 222, 214)}
PUNCT_END = ",.!?…'\"”’)]}"
PUNCT_OPEN = "([{\"'“‘"

COLOR_NAMES = {"white": "w", "amber": "y", "yellow": "y", "red": "r", "soft": "s",
               "w": "w", "y": "y", "r": "r", "s": "s"}

MAX_LINES = 7
MIN_LINES = 4

# 영상 말미 '구독 · 좋아요' 부탁 (사용자 요청 2026-12-07, CTA_ENDING.md 규칙)
CTA_LINE = "구독과 좋아요, 부탁드립니다!"


class ScriptError(RuntimeError):
    """사용자에게 그대로 보여 줄 수 있는 한국어 오류."""


def apply_cta(ep: "Episode", enabled: bool = True, log=None) -> "Episode":
    """마지막 대사·장면에 '구독 · 좋아요' 부탁을 넣는다 (기본 켜짐, 여러 번 불러도 같다).

    마지막 나레이션이 '구독'과 '좋아요'를 모두 말하게 만든다. 화면의 빨간 배지는
    render 쪽에서 이 마지막 대사의 '구독'이 나오는 순간에 띄운다.
    """
    if not ep or not ep.lines:
        return ep
    if not enabled:
        if ep.scenes:
            ep.scenes[-1].cta = False
        return ep
    last = ep.lines[-1]
    plain = last.plain()
    before = last.text
    if "구독" in plain and "좋아요" in plain:
        pass
    elif "구독" in plain:
        last.text = last.text.rstrip() + " 좋아요도 부탁드립니다!"
    else:
        last.text = last.text.rstrip() + " " + CTA_LINE
    if ep.scenes:
        ep.scenes[-1].cta = True
        ep.scenes[-1].dim = max(ep.scenes[-1].dim, 0.30)
    if log and last.text != before:
        log("마지막 멘트에 '구독 · 좋아요' 부탁을 넣었습니다.")
    return ep


# --------------------------------------------------------------------------- 모델
@dataclass
class Line:
    text: str = ""
    pad: float = 0.20

    def plain(self) -> str:
        return self.text.replace("**", "")

    def emph(self) -> List[str]:
        return [m for m in re.findall(r"\*\*(.+?)\*\*", self.text) if m.strip()]

    def to_dict(self) -> Dict[str, Any]:
        return {"text": self.text, "pad": round(float(self.pad), 3)}


@dataclass
class Scene:
    img: str = "a"
    z: Tuple[float, float] = (1.04, 1.13)
    pan: Tuple[Tuple[int, int], Tuple[int, int]] = ((540, 1080), (540, 1000))
    top: str = ""
    big: List[List[List[str]]] = field(default_factory=list)   # [[["문장","w"],["키워드","y"]]]
    small: str = ""
    dim: float = 0.0
    reveal: Optional[Dict[str, str]] = None
    cta: bool = False

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "img": self.img,
            "z": [round(float(self.z[0]), 3), round(float(self.z[1]), 3)],
            "pan": [[int(self.pan[0][0]), int(self.pan[0][1])],
                    [int(self.pan[1][0]), int(self.pan[1][1])]],
        }
        if self.top:
            d["top"] = self.top
        if self.big:
            d["big"] = self.big
        if self.small:
            d["small"] = self.small
        if self.dim:
            d["dim"] = round(float(self.dim), 3)
        if self.reveal:
            d["reveal"] = dict(self.reveal)
        if self.cta:
            d["cta"] = True
        return d


@dataclass
class Episode:
    topic: str = ""
    title: str = ""
    lines: List[Line] = field(default_factory=list)
    scenes: List[Scene] = field(default_factory=list)
    image_prompts: Dict[str, str] = field(default_factory=dict)
    images: Dict[str, str] = field(default_factory=dict)
    youtube: Dict[str, Any] = field(default_factory=dict)
    provider: str = "demo"
    model: str = ""
    created_at: str = ""

    # ------------------------------------------------------------ 직렬화
    def to_dict(self) -> Dict[str, Any]:
        return {
            "topic": self.topic,
            "title": self.title,
            "provider": self.provider,
            "model": self.model,
            "created_at": self.created_at,
            "lines": [ln.to_dict() for ln in self.lines],
            "scenes": [sc.to_dict() for sc in self.scenes],
            "image_prompts": dict(self.image_prompts),
            "images": dict(self.images),
            "youtube": dict(self.youtube),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Episode":
        topic = str(data.get("topic") or data.get("주제") or "").strip()
        ep = normalize_episode(data, topic=topic,
                               provider=str(data.get("provider") or "import"),
                               model=str(data.get("model") or ""))
        images = data.get("images") or {}
        if isinstance(images, dict):
            ep.images = {str(k): str(v) for k, v in images.items() if v}
        return ep

    def save(self, path: str) -> str:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return str(p)

    @classmethod
    def load(cls, path: str) -> "Episode":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8-sig")))

    # ------------------------------------------------------------ 편의
    def seconds_estimate(self, rate: int = 22) -> float:
        chars = sum(len(re.sub(r"\s", "", ln.plain())) for ln in self.lines)
        cps = 6.2 * (1.0 + rate / 100.0)
        return round(chars / cps + sum(ln.pad for ln in self.lines), 1)

    def plain_lines(self) -> List[str]:
        return [ln.plain() for ln in self.lines]

    def metadata_text(self) -> str:
        yt = self.youtube or {}
        title = yt.get("title") or self.title
        desc = (yt.get("description") or "").strip()
        hashtags = yt.get("hashtags") or []
        tags = yt.get("tags") or []
        hs = " ".join(h if str(h).startswith("#") else "#" + str(h) for h in hashtags)
        out = ["[유튜브 제목]", title, "", "[설명란]"]
        out.append(desc)
        if hs:
            out += ["", hs]
        out += ["", "[태그(쉼표로 구분)]", ", ".join(str(t).lstrip("#") for t in tags)]
        out += ["", "[쇼츠 고정 댓글 예시]",
                "영상에서 궁금한 점, 댓글로 남겨 주세요. 다음 편 주제로 다뤄봅니다."]
        return "\n".join(out)


# --------------------------------------------------------------------------- JSON
_JSON_FENCE = re.compile(r"```(?:json)?\s*(.+?)```", re.S | re.I)


def extract_json(text: str) -> Dict[str, Any]:
    if not text or not text.strip():
        raise ScriptError("AI가 빈 응답을 보냈습니다. 다시 시도해 주세요.")
    raw = text.strip()
    m = _JSON_FENCE.search(raw)
    if m:
        raw = m.group(1).strip()
    for candidate in (raw,):
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    start, end = raw.find("{"), raw.rfind("}")
    if start >= 0 and end > start:
        candidate = raw[start:end + 1]
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except Exception:
            fixed = re.sub(r",\s*([}\]])", r"\1", candidate)
            try:
                data = json.loads(fixed)
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
    raise ScriptError("AI 응답에서 JSON을 찾지 못했습니다. [대본 다시 만들기]를 눌러 주세요.\n"
                      + raw[:300])


# --------------------------------------------------------------------------- 정리
def _clean_text(s: Any, limit: int = 200) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s[:limit]


def _fix_markers(text: str) -> str:
    """** 짝이 맞지 않으면 마지막 표시를 지운다."""
    if text.count("**") % 2 == 0:
        return text
    idx = text.rfind("**")
    return text[:idx] + text[idx + 2:]


def _plain(text: Any) -> str:
    """화면에 그대로 보이는 문구에서 마크다운 강조 표시를 지운다."""
    return str(text or "").replace("**", "").strip()


def _to_newlines(raw: Any) -> str:
    """AI가 준 줄바꿈 표기를 실제 줄바꿈으로 (\n, \\n, <br> 모두)."""
    s = str(raw or "").strip()
    s = s.replace("\\\\n", "\n").replace("\\n", "\n")
    s = s.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    return s


def _color(code: Any) -> str:
    return COLOR_NAMES.get(str(code or "w").strip().lower(), "w")


def _space_segments(segs: List[List[str]]) -> List[List[str]]:
    """조각 사이에 띄어쓰기가 빠졌으면 넣는다 (화면에서 '정말기분'처럼 붙지 않게)."""
    out: List[List[str]] = []
    for text, col in segs:
        if not text:
            continue
        if out and out[-1][0] and not out[-1][0].endswith(" ") and not text.startswith(" "):
            if text[0] not in PUNCT_END and out[-1][0][-1] not in PUNCT_OPEN:
                out[-1][0] = out[-1][0] + " "
        out.append([text, col])
    return out


def _parse_big(raw: Any, line_text: str) -> List[List[List[str]]]:
    """여러 형태의 big 값을 [[[문장, 색], ...], ...] 로 맞춘다."""
    if not raw:
        return auto_big(line_text)
    if isinstance(raw, str):
        return auto_big(raw)
    lines: List[List[List[str]]] = []
    for item in raw:
        if isinstance(item, str):
            lines.append([[item, "w"]])
            continue
        if isinstance(item, list):
            segs: List[List[str]] = []
            for seg in item:
                if isinstance(seg, (list, tuple)) and len(seg) >= 1:
                    txt = _clean_text(_plain(seg[0]), 40)
                    if txt:
                        segs.append([txt, _color(seg[1] if len(seg) > 1 else "w")])
                elif isinstance(seg, str) and seg.strip():
                    segs.append([seg.strip(), "w"])
            if segs:
                lines.append(_space_segments(segs))
    lines = [ln for ln in lines if "".join(s[0] for s in ln).strip()]
    if not lines:
        return auto_big(line_text)
    return lines[:2]


def _split_korean(text: str, max_chars: int = 12) -> List[str]:
    words = [w for w in re.sub(r"\*\*", "", text).split() if w]
    out: List[str] = []
    cur = ""
    for w in words:
        cand = (cur + " " + w).strip()
        if cur and len(cand) > max_chars:
            out.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        out.append(cur)
    return out


def auto_big(line_text: str) -> List[List[List[str]]]:
    """대사에서 화면용 큰 글씨 1~2줄을 만든다. **강조**는 노란색으로.

    강조어가 있으면 그 말이 잘리지 않도록 그 앞뒤에서 끊는다.
    """
    plain = re.sub(r"\*\*", "", line_text).strip().rstrip(".,?!")
    if not plain:
        return []
    emph = [m.strip() for m in re.findall(r"\*\*(.+?)\*\*", line_text) if m.strip()]

    def color_line(text: str) -> List[List[str]]:
        segs: List[List[str]] = []
        rest = text
        for kw in sorted(emph, key=len, reverse=True):
            if not kw or kw not in rest:
                continue
            a, b = rest.split(kw, 1)
            if a:
                segs.append([a, "w"])
            segs.append([kw, "y"])
            rest = b
        if rest:
            segs.append([rest, "w"])
        if not segs:
            segs = [[text, "w"]]
        return _space_segments(segs)

    pieces: List[str]
    hit = None
    for kw in emph:
        pos = plain.find(kw)
        if pos >= 0:
            hit = (pos, kw)
            break
    if hit:
        pos, kw = hit
        before = plain[:pos].strip()
        after = plain[pos + len(kw):].strip()
        line1 = ""
        if before:
            line1 = _pack_tokens(before.split(), 12)[-1]
        tail_words = after.split()
        line2 = kw
        for w in tail_words:
            if len(line2) + 1 + len(w) > 14:
                break
            line2 += " " + w
        pieces = [p for p in (line1, line2) if p]
    else:
        target = min(14, max(8, (len(plain) + 1) // 2))
        pieces = _pack_tokens(plain.split(), target)[:2]
    return [color_line(p) for p in pieces if p]


def _pack_tokens(words: List[str], max_chars: int) -> List[str]:
    lines: List[str] = []
    cur = ""
    for w in words:
        cand = (cur + " " + w).strip()
        if cur and len(cand) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def _default_scene(i: int, line: Line, total: int) -> Scene:
    imgs = "abcd"
    zs = [(1.04, 1.13), (1.03, 1.11), (1.1, 1.18), (1.06, 1.16), (1.1, 1.02), (1.02, 1.10)]
    pans = [((540, 1100), (540, 1010)), ((540, 1000), (540, 930)),
            ((520, 980), (560, 900)), ((540, 1000), (540, 940)),
            ((540, 900), (540, 960)), ((540, 1150), (540, 1080))]
    sc = Scene(img=imgs[i % 4], z=zs[i % len(zs)], pan=pans[i % len(pans)])
    sc.big = auto_big(line.text)
    emph = line.emph()
    sc.top = (emph[0] if emph else "")[:18]
    if i == total - 1:
        sc.cta = True
        sc.dim = 0.35
    return sc


def normalize_episode(data: Dict[str, Any], topic: str = "", provider: str = "",
                      model: str = "") -> Episode:
    topic = _clean_text(topic or data.get("topic") or data.get("주제") or "", 120)
    raw_lines = data.get("lines") or data.get("대사") or []
    if isinstance(raw_lines, str):
        raw_lines = [x for x in raw_lines.splitlines() if x.strip()]
    if isinstance(raw_lines, dict):
        raw_lines = [raw_lines]
    lines: List[Line] = []
    for item in raw_lines:
        if isinstance(item, str):
            txt, pad = item, 0.2
        elif isinstance(item, dict):
            txt = item.get("text") or item.get("대사") or item.get("line") or ""
            pad = item.get("pad", 0.2)
        else:
            continue
        txt = _clean_text(txt, 220)
        if not txt:
            continue
        txt = _fix_markers(txt)
        try:
            pad = float(pad)
        except Exception:
            pad = 0.2
        lines.append(Line(text=txt, pad=max(0.10, min(0.45, pad))))
    if len(lines) < MIN_LINES:
        raise ScriptError(f"대사가 {len(lines)}줄뿐입니다. 4~7줄이 필요합니다. 다시 생성해 주세요.")
    lines = lines[:MAX_LINES]
    n = len(lines)

    raw_scenes = data.get("scenes") or data.get("장면") or []
    if isinstance(raw_scenes, dict):
        raw_scenes = [raw_scenes]
    scenes: List[Scene] = []
    for i in range(n):
        item = raw_scenes[i] if i < len(raw_scenes) and isinstance(raw_scenes[i], dict) else {}
        sc = _default_scene(i, lines[i], n)
        # 이미지 키
        img = str(item.get("img") or item.get("image") or "").strip().lower()
        if img in ("a", "b", "c", "d"):
            sc.img = img
        # 줌
        z = item.get("z") or []
        if isinstance(z, (list, tuple)) and len(z) == 2:
            try:
                z0, z1 = float(z[0]), float(z[1])
                if 1.0 <= z0 <= 1.6 and 1.0 <= z1 <= 1.6:
                    sc.z = (z0, z1)
            except Exception:
                pass
        # 팬
        pan = item.get("pan") or []
        if isinstance(pan, (list, tuple)) and len(pan) == 2:
            try:
                p0, p1 = pan[0], pan[1]
                sc.pan = ((max(0, min(1080, int(p0[0]))), max(0, min(1920, int(p0[1])))),
                          (max(0, min(1080, int(p1[0]))), max(0, min(1920, int(p1[1])))))
            except Exception:
                pass
        top = _clean_text(_plain(item.get("top") or item.get("label") or ""), 24)
        if top:
            sc.top = top
        if item.get("big") is not None:
            sc.big = _parse_big(item.get("big"), lines[i].text)
        elif not sc.big:
            sc.big = auto_big(lines[i].text)
        small = _clean_text(_plain(item.get("small") or item.get("caption") or ""), 46)
        if small:
            sc.small = small
        try:
            sc.dim = max(0.0, min(0.7, float(item.get("dim") or 0.0)))
        except Exception:
            sc.dim = 0.0
        rv = item.get("reveal")
        if isinstance(rv, dict) and _clean_text(rv.get("keyword") or "", 40):
            sc.reveal = {
                "kicker": _clean_text(_plain(rv.get("kicker")), 26),
                "keyword": _clean_text(_plain(rv.get("keyword")), 28),
                "sub": _to_newlines(_plain(rv.get("sub")))[:90],
            }
            sc.big = []
        sc.cta = bool(item.get("cta"))

        # CTA 장면은 마지막에서만
        if sc.cta and i != n - 1:
            sc.cta = False
        scenes.append(sc)
    scenes[-1].cta = True
    scenes[-1].dim = max(scenes[-1].dim, 0.30)

    # 마지막 장면이 반전 카드면(짧은 대본) 반전을 앞 장면으로 옮기고 CTA를 살린다
    last = scenes[-1]
    if last.reveal:
        moved = last.reveal
        last.reveal = None
        if not last.big:
            last.big = auto_big(lines[-1].text)
        target = min(3, n - 2)
        if 0 <= target < n - 1 and not any(s.reveal for s in scenes[:-1]):
            scenes[target].reveal = moved
            scenes[target].big = []

    # 반전 카드가 하나도 없으면 4번째 장면을 반전 카드로 만든다
    if not any(s.reveal for s in scenes):
        idx = min(3, n - 2)
        if idx >= 0:
            kw = (lines[idx].emph() or [""])[0]
            if not kw:
                pieces = _split_korean(lines[idx].text, 10)
                kw = pieces[-1] if pieces else "반전"
            scenes[idx].reveal = {
                "kicker": "반전 · 원리",
                "keyword": kw[:18],
                "sub": "알고 보면, 몸과 뇌가 먼저 반응한 결과",
            }
            scenes[idx].big = []
    # 반전 카드는 한 장면만
    seen_reveal = False
    for i, sc in enumerate(scenes):
        if sc.reveal:
            if seen_reveal:
                sc.reveal = None
                if not sc.big:
                    sc.big = auto_big(lines[i].text)
            seen_reveal = True
    # 화면 큰 글씨가 비면 대사에서 채운다
    for i, sc in enumerate(scenes):
        if not sc.big and not sc.reveal:
            sc.big = auto_big(lines[i].text)

    # 이미지 프롬프트
    prompts_raw = data.get("image_prompts") or data.get("images_prompt") or {}
    prompts: Dict[str, str] = {}
    if isinstance(prompts_raw, dict):
        for k in "abcd":
            v = prompts_raw.get(k) or prompts_raw.get(k.upper())
            if v:
                prompts[k] = _clean_text(v, 600)
    if len(prompts) < 4:
        prompts = _auto_prompts(topic, lines, prompts)

    # 유튜브 메타
    yt = data.get("youtube") or {}
    if not isinstance(yt, dict):
        yt = {}
    title = _clean_text(yt.get("title") or data.get("title") or topic, 100)
    desc = str(yt.get("description") or data.get("description") or "").strip()
    hashtags = yt.get("hashtags") or data.get("hashtags") or []
    if isinstance(hashtags, str):
        hashtags = [h for h in re.split(r"[\s,]+", hashtags) if h]
    hashtags = [str(h).strip() for h in hashtags if str(h).strip()][:6]
    if not any(h.lower() == "#shorts" for h in hashtags):
        hashtags.insert(0, "#Shorts")
    tags = yt.get("tags") or data.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in re.split(r"[,]", tags) if t.strip()]
    tags = [str(t).strip().lstrip("#") for t in tags if str(t).strip()][:12]
    if not tags:
        tags = ["왜그런지1분", "1분과학", "상식", "궁금증", "shorts"]
    if not desc:
        desc = f"{topic} — 1분 안에 정리했습니다. 매일 하나씩, 궁금증을 풀어 드립니다."

    return Episode(
        topic=topic, title=title, lines=lines, scenes=scenes,
        image_prompts=prompts, youtube={"title": title, "description": desc,
                                        "hashtags": hashtags, "tags": tags},
        provider=provider, model=model,
        created_at=datetime.now().isoformat(timespec="seconds"),
    )


def _auto_prompts(topic: str, lines: List[Line], existing: Dict[str, str]) -> Dict[str, str]:
    """AI가 프롬프트를 빠뜨렸을 때: 장면별로 세로 9:16 영어 프롬프트를 만든다."""
    beats = {
        "a": "a lone person in a dark room at night, seen from behind, an uneasy atmosphere",
        "b": "an empty hallway with a door slightly open, cold blue light and long shadows",
        "c": "an extreme close-up of a human face in near darkness, one eye catching the light",
        "d": "the same room at dawn, soft amber light, a calm but mysterious resolution",
    }
    out = dict(existing)
    for k in "abcd":
        if k not in out:
            out[k] = (f"{beats[k]}, concept: {topic}, "
                      "cinematic documentary still, moody low-key lighting, deep shadows, "
                      "photorealistic, vertical 9:16, no text, no watermark")
    return out


# --------------------------------------------------------------------------- LLM
SCHEMA_EXAMPLE = """{
  "topic": "비 오는 날 유독 졸린 이유",
  "lines": [
    {"text": "비 오는 날, 유독 졸린 이유. 커피를 마셔도 **눈꺼풀이 무겁습니다**.", "pad": 0.22},
    {"text": "그런데 이건 **게으름이 아니라**, 몸이 빗소리에 반응하는 겁니다.", "pad": 0.18},
    {"text": "빗소리 같은 **일정한 소리**는 뇌의 각성을 낮추고, **이완 반응**을 부릅니다.", "pad": 0.18},
    {"text": "여기에 **햇빛 부족**까지 겹치면, 수면을 부르는 신호가 더 강해지죠.", "pad": 0.20},
    {"text": "그래서 비 오는 날의 졸림은, **몸이 쉬어야 한다는 신호**입니다.", "pad": 0.20},
    {"text": "오늘 유난히 졸렸다면, 10분만 눈을 붙여 보세요. 구독과 좋아요, 부탁드립니다!", "pad": 0.26}
  ],
  "scenes": [
    {"img": "a", "z": [1.04, 1.13], "pan": [[540, 1120], [540, 1010]],
     "top": "비 오는 오후 · 창가",
     "big": [[["비 오는 날"], ["유독", "y"]], [["졸린", "w"], ["이유", "y"]]],
     "small": "커피를 마셔도 눈꺼풀이 무겁다면"},
    {"img": "b", "top": "그런데 이건", "big": [[["게으름이", "w"], ["아니다", "y"]]],
     "small": "몸이 빗소리에 먼저 반응한다"},
    {"img": "b", "top": "빗소리 · 일정한 소리",
     "big": [[["뇌의 각성이"], ["낮아진다", "y"]]],
     "small": "일정한 소리는 이완 반응을 부른다"},
    {"img": "c", "dim": 0.5,
     "reveal": {"kicker": "반전 · 생체 리듬", "keyword": "햇빛 부족",
                "sub": "빛이 줄면 수면을 부르는 신호가<br>평소보다 강해진다"}},
    {"img": "d", "top": "그래서 이 졸림은",
     "big": [[["몸이 쉬어야"], ["한다는 신호", "y"]]],
     "small": "게으름이 아니라 생체 리듬의 반응"},
    {"img": "a", "dim": 0.35, "cta": true,
     "big": [[["10분만"], ["눈을 붙여보세요", "y"]]],
     "small": "구독과 좋아요, 부탁드립니다"}
  ],
  "image_prompts": {
    "a": "rain streaking down a window at dusk, a blurred person sitting by the window, cinematic, vertical 9:16",
    "b": "a quiet room with rain outside, soft grey light, an empty chair, cinematic still",
    "c": "close-up of heavy eyelids and rain reflections on glass, dark moody lighting",
    "d": "a person resting on a sofa under a blanket while rain falls outside, warm lamp light"
  },
  "youtube": {
    "title": "비 오는 날 유독 졸린 진짜 이유 (커피로도 안 깨어나는 날)",
    "description": "빗소리와 햇빛 부족이 만드는 졸림의 정체. 1분 안에 정리했습니다.",
    "hashtags": ["#Shorts", "#1분과학", "#궁금증", "#비오는날"],
    "tags": ["비오는날", "졸림", "빗소리", "수면", "1분과학", "상식"]
  }
}"""


def build_prompt(topic: str, cfg=None) -> str:
    topic = topic.strip()
    return f"""당신은 한국어 유튜브 쇼츠 채널 '왜 그런지 1분'의 전문 작가입니다.
이 채널은 평범한 일상 속 '왜 그럴까?'를 30~45초 안에 과학·심리·상식으로 풀어 주는 미스터리 다큐 쇼츠입니다.
시청자는 40~60대 한국인입니다. 아래 주제 하나로 영상 1편을 완성하세요.

[주제] {topic}

[대본 규칙]
1. 정확히 6줄. 각 줄은 공백 포함 35~65자, 읽어서 5~9초. 전체 30~45초.
2. 4단 구조:
   - 1줄(후킹): 시청자가 겪어 봤을 구체적 장면 + 질문. 첫 문장에서 궁금증을 만든다.
   - 2~3줄(몰입): 통념을 짚고, 실제 원리나 사례·연구로 들어간다.
   - 4줄(반전): 원인을 한 단어로 부르는 '키워드 카드'. 키워드는 2~12자.
   - 5줄(정리): 의미를 한 문장으로 다시 잡아 준다.
   - 6줄(CTA): 오늘 해볼 수 있는 작은 행동. 마지막 문장은 반드시 "구독과 좋아요, 부탁드립니다!" 로 끝낸다.
3. 말하듯 쓴다. 번역투(~에 대하여, ~입니다만, 따라서, 그러나) 금지. 존댓말, 짧은 문장.
4. 각 줄에서 화면에 노란색으로 강조할 말 1~3개를 **강조** 로 표시한다. 대사에 나오는 그대로 적는다. (예: **빗소리**)
5. 사실을 지어내지 않는다. 널리 확립된 과학·심리 원리만 쓴다. 확실한 수치가 아니면 숫자를 만들지 않는다. 의학적 진단·치료, 정치·종교·특정인 비하, 겁주기식 과장은 쓰지 않는다.
6. 마지막 줄 앞까지는 '결론을 미루는' 서술을 유지하고, 중간에 답을 다 말하지 않는다.

[장면(scenes) 규칙]
- lines 와 같은 수(6개), 같은 순서. 각 장면은 그 줄을 말할 때 화면에 보이는 연출이다.
- img: "a"~"d" 중 하나. 4장의 이미지를 돌려 쓴다. (1·6번은 a, 2·3번은 b, 4번은 c, 5번은 d 권장)
- z: [시작 줌, 끝 줌] 1.02~1.30. 너무 급하지 않게 0.05~0.12 차이.
- pan: [[시작x,시작y],[끝x,끝y]]. 1080x1920 화면 좌표. x는 380~700, y는 850~1250 사이에서 완만히.
- top: 화면 위쪽 작은 라벨. 6~16자. (예: "새벽 2시 · 혼자인 방")
- big: 중앙 큰 글씨 1~2줄. 각 줄은 [["문장", "색"], ...] 조각의 배열. 색은 "w"(흰색) 또는 "y"(노랑). 한 줄은 공백 포함 4~12자. 4번(반전) 장면은 big 대신 reveal 을 쓴다.
- small: 큰 글씨 아래 작은 설명 한 줄. 12~30자. 없으면 생략 가능.
- 4번 장면은 반전 카드: {{"reveal": {{"kicker": "반전 · 분야", "keyword": "핵심 키워드", "sub": "한 줄 설명<br>두 번째 줄"}}}}, "dim": 0.4~0.55. (big 없음)
- 6번 장면은 "cta": true, "dim": 0.35. big 에는 행동을 유도하는 6~12자 두 줄.
- 5번 장면은 정리, 6번은 CTA. cta 는 마지막 장면에만.

[이미지 프롬프트]
- image_prompts: "a"~"d" 4개. 각 장면에 어울리는 영어 사진 프롬프트.
- 세로 9:16 구도, 다큐멘터리 영화 스틸, 낮은 조명과 깊은 그림자, 차분한 청록·호박색 톤, 실사풍.
- 사람은 익명의 뒷모습·실루엣·부분 클로즈업 위주. 유명인 닮은꼴 금지.
- 글자·로고·워터마크·자막이 들어가지 않게. 상단과 하단은 비교적 비워 둔다(자막 자리).
- 4장이 서로 다른 장소·구도가 되게 한다.

[유튜브 메타데이터]
- youtube.title: 40자 이내, 궁금증을 자극하는 한국어 제목. 숫자나 반전 표현을 넣어도 좋다.
- youtube.description: 2~3문장. 영상 요약 + 시청자 질문 유도.
- youtube.hashtags: 3~5개. 반드시 "#Shorts" 포함.
- youtube.tags: 6~10개(쉼표 없는 배열).

[출력]
설명 없이 아래 구조의 JSON 하나만 출력하세요. 키 이름과 구조를 정확히 지키세요.
{SCHEMA_EXAMPLE}

주제는 "{topic}" 입니다. 위 예시의 내용을 베끼지 말고, 이 주제에 맞게 새로 쓰세요."""


def _pick_error(r: requests.Response) -> str:
    try:
        data = r.json()
    except Exception:
        return (r.text or "")[:400].strip()
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err)
        if err:
            return str(err)
        if data.get("message"):
            return str(data["message"])
    return str(data)[:400]


def _raise_for(r: requests.Response, provider: str) -> None:
    if r.status_code < 400:
        return
    detail = _pick_error(r)
    if r.status_code == 401:
        raise ScriptError(f"{provider} API 키가 올바르지 않습니다(401). 설정 탭에서 확인하세요.\n{detail}")
    if r.status_code == 402:
        raise ScriptError(f"{provider} 크레딧이 부족합니다(402).\n{detail}")
    if r.status_code == 403:
        raise ScriptError(f"{provider} 접근이 거부되었습니다(403). 키 권한/지역 제한을 확인하세요.\n{detail}")
    if r.status_code == 404:
        raise ScriptError(f"{provider} 모델을 찾지 못했습니다(404). 모델 이름을 확인하세요.\n{detail}")
    if r.status_code == 429:
        raise ScriptError(f"{provider} 무료 한도/호출 한도에 걸렸습니다(429). 잠시 후 다시 시도하세요.\n{detail}")
    raise ScriptError(f"{provider} 호출 실패(HTTP {r.status_code}).\n{detail}")


def _post(url: str, provider: str, headers: Dict[str, str], payload: Dict[str, Any],
          timeout: int = 180) -> Dict[str, Any]:
    last: Optional[Exception] = None
    for attempt in range(1, 4):
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=timeout)
        except requests.RequestException as e:
            last = e
            time.sleep(1.5 * attempt)
            continue
        _raise_for(r, provider)
        try:
            return r.json()
        except Exception as e:
            raise ScriptError(f"{provider} 응답을 해석하지 못했습니다: {e}")
    raise ScriptError(f"{provider} 접속에 실패했습니다. 인터넷 연결을 확인하세요.\n{last}")


def call_openai(prompt: str, api_key: str, model: str = "", temperature: float = 0.85) -> str:
    if not api_key.strip():
        raise ScriptError("OpenAI API 키가 비어 있습니다. 설정 탭에서 입력하세요.")
    payload = {
        "model": (model or DEFAULT_OPENAI_MODEL).strip(),
        "messages": [
            {"role": "system", "content": "You write Korean short-form science scripts. Output only valid JSON."},
            {"role": "user", "content": prompt},
        ],
        "temperature": max(0.0, min(1.6, temperature)),
        "response_format": {"type": "json_object"},
    }
    data = _post(OPENAI_URL, "OpenAI", {"Authorization": f"Bearer {api_key.strip()}"}, payload)
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ScriptError(f"OpenAI 응답 형식이 예상과 다릅니다: {str(data)[:300]}")


def _gemini_fallbacks(model: str) -> List[str]:
    """지금 고른 모델 뒤에 시도해 볼 Gemini 모델 목록(중복 제거)."""
    ordered = [DEFAULT_GEMINI_MODEL] + list(LLM_MODELS.get("gemini") or [])
    out: List[str] = []
    for m in ordered:
        m = (m or "").strip()
        if m and m != model and m not in out:
            out.append(m)
    return out


def _model_unavailable(err: Exception) -> bool:
    """모델 이름 때문에 실패한 오류인가(키·한도·네트워크 문제와 구분)."""
    text = str(err).lower()
    return ("404" in text) or any(h in text for h in GEMINI_UNAVAILABLE_HINTS)


def _call_gemini_once(prompt: str, api_key: str, model: str, temperature: float) -> str:
    url = GEMINI_URL.format(model=model) + f"?key={api_key.strip()}"
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": max(0.0, min(2.0, temperature)),
            "maxOutputTokens": 4096,
            "responseMimeType": "application/json",
        },
    }
    if model.startswith("gemini-2.5"):
        # 사고(thinking) 토큰을 끄면 JSON 이 잘리지 않고 빠르게 온다
        payload["generationConfig"]["thinkingConfig"] = {"thinkingBudget": 0}
    try:
        data = _post(url, "Gemini", {"Content-Type": "application/json"}, payload)
    except ScriptError as e:
        if "thinkingConfig" in str(e) or "400" in str(e):
            payload["generationConfig"].pop("thinkingConfig", None)
            data = _post(url, "Gemini", {"Content-Type": "application/json"}, payload)
        else:
            raise
    try:
        cands = data.get("candidates") or []
        parts = cands[0].get("content", {}).get("parts", []) if cands else []
        return "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    except Exception:
        raise ScriptError(f"Gemini 응답 형식이 예상과 다릅니다: {str(data)[:300]}")


def _discover_gemini_models(api_key: str) -> List[str]:
    """키로 쓸 수 있는 Gemini 모델 이름을 API 에서 직접 받아 온다.

    이름을 모르는 채로 또 404 를 맞지 않게 하는 마지막 안전장치.
    대본용으로 쓸 만한 것(flash-lite → flash → 나머지) 순서로 돌려준다.
    """
    try:
        r = requests.get(GEMINI_MODELS_URL, params={"key": api_key.strip(), "pageSize": 200},
                         timeout=30)
    except requests.RequestException:
        return []
    if r.status_code >= 400:
        return []
    try:
        data = r.json()
    except Exception:
        return []
    names: List[str] = []
    for m in (data.get("models") or []):
        if not isinstance(m, dict):
            continue
        methods = m.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue
        name = str(m.get("name") or "").replace("models/", "").strip()
        if not name.startswith("gemini"):
            continue
        if any(x in name for x in ("embedding", "image", "tts", "audio", "live")):
            continue
        names.append(name)

    def rank(n: str) -> int:
        if "flash-lite" in n:
            return 0
        if "flash" in n:
            return 1
        return 2

    return sorted(names, key=lambda n: (rank(n), n))


def call_gemini_model(prompt: str, api_key: str, model: str = "",
                      temperature: float = 0.85,
                      log=None) -> Tuple[str, str]:
    """Gemini 로 대본을 쓰고 (본문, 실제 사용한 모델) 을 돌려준다.

    고른 모델이 신규 사용자에게 막혔을 때(404 · no longer available)에는
    gemini-3.5-flash-lite 부터 차례대로 다시 시도하고, 그래도 모두 막히면
    API 의 모델 목록에서 쓸 수 있는 모델을 받아 한 번 더 시도한다.
    """
    if not api_key.strip():
        raise ScriptError("Gemini API 키가 비어 있습니다. 설정 탭에서 입력하세요.")
    model = (model or DEFAULT_GEMINI_MODEL).strip()
    queue: List[str] = [model] + _gemini_fallbacks(model)
    tried: List[str] = []
    last: Optional[Exception] = None
    while queue:
        m = queue.pop(0)
        if m in tried:
            continue
        tried.append(m)
        try:
            return _call_gemini_once(prompt, api_key, m, temperature), m
        except ScriptError as e:
            last = e
            if not _model_unavailable(e):
                raise
            if not queue:
                queue.extend(n for n in _discover_gemini_models(api_key) if n not in tried)
            if queue and log:
                log(f"Gemini 모델 '{m}' 을(를) 쓸 수 없어 '{queue[0]}' 로 다시 시도합니다.")
            if queue:
                time.sleep(0.5)
    raise last or ScriptError("Gemini 대본 생성에 실패했습니다.")


def call_gemini(prompt: str, api_key: str, model: str = "", temperature: float = 0.85) -> str:
    return call_gemini_model(prompt, api_key, model, temperature)[0]


# --------------------------------------------------------------------------- 데모
def demo_episode(topic: str) -> Episode:
    """키 없이 파이프라인을 확인하는 예시 대본. 실제 업로드용이 아니라 형식 확인용."""
    t = (topic or "왜 그런지 1분").strip().rstrip("?？.。")
    lines = [
        Line(f"{t}. 그냥 **기분 탓**일까요?", 0.22),
        Line("아닙니다. 우리 몸과 뇌는, 눈에 보이지 않는 **환경 변화**에도 먼저 반응합니다.", 0.18),
        Line("특히 **빛과 소리**, 그리고 **온도**가 바뀌면 몸의 리듬도 같이 흔들리죠.", 0.18),
        Line("그래서 과학자들은 이걸, 뇌가 **몸을 지키려는 반응**이라고 설명합니다.", 0.20),
        Line("다시 말해 지금 느끼는 그 감각은, **이상한 게 아니라 자연스러운 신호**입니다.", 0.20),
        Line("오늘은 그냥 넘기지 마세요. 재밌으셨다면 **구독과 좋아요**, 부탁드립니다!", 0.26),
    ]
    data = {
        "topic": topic,
        "lines": [ln.to_dict() for ln in lines],
        "scenes": [
            {"img": "a", "top": "그냥 기분 탓일까", "big": [[["정말"], ["기분 탓일까", "y"]]],
             "small": "몸은 이미 먼저 반응하고 있다"},
            {"img": "b", "top": "몸과 뇌는", "big": [[["보이지 않는"], ["변화에 반응", "y"]]],
             "small": "눈에 보이지 않아도 신호는 온다"},
            {"img": "c", "top": "빛 · 소리 · 온도", "big": [[["몸의 리듬이"], ["흔들린다", "y"]]],
             "small": "환경이 바뀌면 리듬도 같이 바뀐다"},
            {"img": "c", "dim": 0.52,
             "reveal": {"kicker": "반전 · 생체 반응", "keyword": "몸을 지키는 신호",
                        "sub": "이상해서가 아니라, 몸이 먼저\n반응한 결과"}},
            {"img": "d", "top": "그래서 이 감각은",
             "big": [[["이상한 게 아니라"], ["자연스러운 신호", "y"]]],
             "small": "몸이 보내는 신호를 읽어 주세요"},
            {"img": "a", "dim": 0.35, "cta": True,
             "big": [[["오늘은"], ["그냥 넘기지 마세요", "y"]]],
             "small": "구독과 좋아요, 부탁드립니다"},
        ],
        "youtube": {
            "title": f"{t} (1분 정리)",
            "description": f"{t}에 대해 1분 안에 정리했습니다. 데모 대본으로 만든 예시 영상입니다.",
            "hashtags": ["#Shorts", "#1분과학", "#궁금증"],
            "tags": ["1분과학", "상식", "궁금증", "왜그런지1분", "shorts"],
        },
    }
    ep = normalize_episode(data, topic=topic, provider="demo", model="demo-writer")
    return ep


# --------------------------------------------------------------------------- 진입점
def generate_episode(topic: str, cfg=None, log=None) -> Episode:
    topic = (topic or "").strip()
    if len(topic) < 2:
        raise ScriptError("주제를 한 줄로 입력해 주세요. 예: 비 오는 날 유독 졸린 이유")
    provider = (getattr(cfg, "llm_provider", "demo") or "demo").lower()
    model = getattr(cfg, "model_name", "") or getattr(cfg, "llm_model", "") or ""
    if provider == "demo":
        if log:
            log("데모 대본으로 만듭니다 (키 불필요). 실제 업로드에는 OpenAI·Gemini 대본을 권장합니다.")
        return apply_cta(demo_episode(topic), bool(getattr(cfg, "cta_enabled", True)), log=log)

    prompt = build_prompt(topic, cfg)
    if log:
        log(f"{provider} · {model or '기본 모델'} 로 대본을 쓰는 중...")
    last_err: Optional[Exception] = None
    for attempt in range(1, 3):
        try:
            if provider == "openai":
                text = call_openai(prompt, cfg.openai_api_key, model, cfg.script_temp)
            elif provider == "gemini":
                text, model = call_gemini_model(prompt, cfg.gemini_api_key, model,
                                                cfg.script_temp, log=log)
            else:
                raise ScriptError(f"알 수 없는 대본 제공자: {provider}")
            data = extract_json(text)
            ep = normalize_episode(data, topic=topic, provider=provider, model=model)
            if log:
                log(f"대본 완성: {len(ep.lines)}줄 · 예상 {ep.seconds_estimate(cfg.rate):.0f}초")
            return apply_cta(ep, bool(getattr(cfg, "cta_enabled", True)), log=log)
        except ScriptError as e:
            last_err = e
            if log:
                log(f"대본 생성 실패({attempt}/2): {str(e).splitlines()[0]}")
            if attempt == 1:
                time.sleep(1.0)
    raise last_err or ScriptError("대본 생성에 실패했습니다.")
