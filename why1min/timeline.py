"""음성 목록 -> 장면 시작 시각 · 영상 길이 · 자막 큐.

1·2편의 build.py(장면 시작/ဝ)와 3·4편 render.py(단어 경계 자막) 규칙을 합쳤다.
자막은 단어 경계 시각에 맞춰 2~17자 단위로 끊고, **강조** 부분은 노란색으로 나눈다.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from . import theme


def build_timeline(lines: Sequence[Dict[str, Any]], lead: float = 0.14,
                   tail: float = 0.12) -> Dict[str, Any]:
    """lines: [{dur, pad, ...}] -> starts, end"""
    starts: List[float] = []
    t = lead
    for ln in lines:
        starts.append(round(t, 3))
        t += float(ln.get("dur") or 0.0) + float(ln.get("pad") or 0.0)
    end = round(t + tail, 3)
    return {"starts": starts, "end": end, "fps": theme.FPS, "lead": lead}


# --------------------------------------------------------------------------- 자막
def parse_marked(text: str) -> List[Tuple[str, bool]]:
    """'**강조**' 표시를 (글자, 강조여부) 목록으로."""
    out: List[Tuple[str, bool]] = []
    hl = False
    i = 0
    while i < len(text):
        if text[i:i + 2] == "**":
            hl = not hl
            i += 2
            continue
        out.append((text[i], hl))
        i += 1
    return out


def split_chunks(chars: List[Tuple[str, bool]], max_len: int = 17) -> List[List[Tuple[str, bool]]]:
    phrases: List[List[Tuple[str, bool]]] = []
    cur: List[Tuple[str, bool]] = []
    for ch, hl in chars:
        cur.append((ch, hl))
        if ch in ",.?!…":
            phrases.append(cur)
            cur = []
    if cur:
        phrases.append(cur)
    chunks: List[List[Tuple[str, bool]]] = []
    buf: List[Tuple[str, bool]] = []
    for p in phrases:
        if len(buf) + len(p) <= max_len:
            buf += p
        else:
            if buf:
                chunks.append(buf)
            buf = p[:]
    if buf:
        chunks.append(buf)
    merged: List[List[Tuple[str, bool]]] = []
    for c in chunks:
        if merged and len(c) < 10 and len(merged[-1]) + len(c) <= max_len + 9:
            merged[-1] = merged[-1] + c
        else:
            merged.append(c)
    final: List[List[Tuple[str, bool]]] = []
    for c in merged:
        while len(c) > max_len + 7:
            spaces = [i for i, (ch, hl) in enumerate(c) if ch == " " and 5 <= i <= len(c) - 5]
            if not spaces:
                break
            mid = len(c) // 2
            cut = min(spaces, key=lambda i: abs(i - mid))
            final.append(c[:cut])
            c = c[cut:]
        final.append(c)
    out = []
    for c in final:
        if not "".join(ch for ch, _ in c).strip():
            continue
        out.append([(ch, hl) for ch, hl in c])
    return out


def plain_of(chunk: List[Tuple[str, bool]]) -> str:
    return "".join(ch for ch, _ in chunk)


def join_text(chunks: Iterable[List[Tuple[str, bool]]]) -> str:
    return "".join(plain_of(c) for c in chunks)


def join_chunk(pairs: Iterable[Tuple[str, bool]]) -> str:
    return "".join(ch for ch, _ in pairs)


def _norm(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", s)


def _protect_keywords(chunks: List[List[Tuple[str, bool]]], keep: Sequence[str]
                      ) -> List[List[Tuple[str, bool]]]:
    """강조 키워드가 자막 두 개로 갈라지면 한 큐로 합친다."""
    if not keep:
        return chunks
    out = [list(c) for c in chunks]
    i = 0
    while i < len(out) - 1:
        joined = plain_of(out[i]) + plain_of(out[i + 1])
        cut = len(plain_of(out[i]))
        merged = False
        for kw in keep:
            if not kw:
                continue
            pos = joined.find(kw)
            while pos != -1:
                if pos < cut < pos + len(kw):
                    out[i] = out[i] + out[i + 1]
                    del out[i + 1]
                    merged = True
                    break
                pos = joined.find(kw, pos + 1)
            if merged:
                break
        if not merged:
            i += 1
    return out


def emph_keywords(lines: Sequence[Dict[str, Any]]) -> List[str]:
    kws: List[str] = []
    for ln in lines:
        for m in re.findall(r"\*\*(.+?)\*\*", ln.get("text") or ""):
            m = m.strip()
            if m and m not in kws:
                kws.append(m)
    return kws


def build_subtitles(lines: Sequence[Dict[str, Any]], starts: Sequence[float],
                    end: float) -> Tuple[List[List[List[Tuple[str, bool]]]], List[List[Tuple[float, float]]]]:
    """줄별 자막 조각(SUBT)과 각 조각의 (시작, 끝) 시각(CUE)."""
    keep = [k for k in emph_keywords(lines) if " " in k or len(k) >= 6]
    subt: List[List[List[Tuple[str, bool]]]] = []
    for ln in lines:
        chunks = split_chunks(parse_marked(ln.get("text") or ""))
        chunks = _protect_keywords(chunks, keep)
        # 너무 긴 큐는 두 줄로 그릴 때를 위해 그대로 둔다
        subt.append(chunks)

    cue: List[List[Tuple[float, float]]] = []
    n = len(lines)
    for i, ln in enumerate(lines):
        plain = "".join(c for c, _ in parse_marked(ln.get("text") or ""))
        wp = [(m.start(), m.end()) for m in re.finditer(r"\S+", plain)]
        words = [plain[a:b] for a, b in wp]
        t0 = starts[i] + 0.10
        dur = float(ln.get("dur") or 0.0)
        times = [t0 + dur * (a / max(1, len(plain))) for a, b in wp]
        j = 0
        for b in (ln.get("words") or []):
            nb = _norm(b.get("w") or "")
            if not nb:
                continue
            for k in range(j, min(j + 3, len(wp))):
                if _norm(words[k]) == nb:
                    times[k] = starts[i] + float(b.get("t") or 0.0)
                    j = k + 1
                    break
        for k in range(1, len(times)):
            times[k] = max(times[k], times[k - 1] + 0.06)
        t_end = starts[i + 1] if i + 1 < n else end - 0.05
        offs: List[int] = []
        o = 0
        for c in subt[i]:
            offs.append(o)
            o += len(c)
        starts_i: List[float] = []
        for ci, off in enumerate(offs):
            if ci == 0:
                starts_i.append(starts[i] - 0.04)
            else:
                k = next((x for x, (a, b) in enumerate(wp) if b > off), len(wp) - 1)
                starts_i.append(max(starts[i] + 0.05, times[k] - 0.12))
        spans = []
        for ci in range(len(starts_i)):
            spans.append((starts_i[ci], starts_i[ci + 1] if ci + 1 < len(starts_i) else t_end))
        cue.append(spans)
    return subt, cue


def protect_phrases(lines: Sequence[Dict[str, Any]]) -> List[str]:
    return [k for k in emph_keywords(lines) if " " in k]
