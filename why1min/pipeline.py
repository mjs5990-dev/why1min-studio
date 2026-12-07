"""주제 1줄 -> 완성 mp4 + 업로드 문안.

순서: 대본(AI) -> 이미지 4장 -> 음성(단어 경계) -> 타임라인 -> 오디오 믹스 -> 영상 -> 합치기 -> 문안
중간 산출물은 작업 폴더에 그대로 남겨 두어, 대본만 고쳐 렌더를 다시 돌릴 수 있다.
"""
from __future__ import annotations

import json
import re
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from PIL import Image

from . import audio as audio_mod
from . import ffmpeg_util, script_engine, tts, visuals
from . import timeline as tl
from .config import assets_dir
from .render import Renderer, RenderError


class PipelineError(RuntimeError):
    pass


class Cancelled(PipelineError):
    def __init__(self, msg: str = "사용자가 작업을 중지했습니다.") -> None:
        super().__init__(msg)


@dataclass
class Result:
    video_path: str = ""
    preview_path: str = ""
    metadata_path: str = ""
    episode_path: str = ""
    workdir: str = ""
    title: str = ""
    duration: float = 0.0
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return self.__dict__


def slugify(text: str, limit: int = 28) -> str:
    s = re.sub(r"[\\/:*?\"<>|\r\n\t]", " ", text or "")
    s = re.sub(r"\s+", "-", s.strip())
    s = s.strip("-._")
    return (s or "episode")[:limit]


def _check_cancel(cancel_event) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise Cancelled()


def _read_lines_cache(workdir: Path, ep, cfg=None) -> Optional[List[Dict[str, Any]]]:
    p = workdir / "audio" / "lines.json"
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if len(data) != len(ep.lines):
        return None
    want = (f"{getattr(cfg, 'voice', '')}|{int(getattr(cfg, 'rate', 22))}|"
            f"{int(getattr(cfg, 'pitch_hz', -3))}") if cfg is not None else ""
    for item, line in zip(data, ep.lines):
        if (item.get("text") or "").strip() != line.text.strip():
            return None
        if not Path(item.get("file") or "").exists():
            return None
        if want and item.get("voice") and item.get("voice") != want:
            return None
    return data


def produce(topic: str, cfg, log: Optional[Callable[[str], None]] = None,
            progress: Optional[Callable[[float, str], None]] = None,
            cancel_event=None, draft=None, workdir: Optional[str] = None,
            reuse_images: bool = True, reuse_audio: bool = True) -> Result:
    def _log(msg: str) -> None:
        if log:
            log(msg)

    def _prog(p: float, msg: str = "") -> None:
        if progress:
            progress(p, msg)

    try:
        ffmpeg_util.find_ffmpeg()
    except ffmpeg_util.FFmpegError as e:
        raise PipelineError(str(e)) from e

    started = time.time()
    out_root = Path(cfg.resolved_output_dir()).expanduser()
    out_root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # ---------------------------------------------------------------- 1. 대본
    _prog(0.02, "대본 준비")
    if draft is None:
        ep = script_engine.generate_episode(topic, cfg, log=log)
        work = Path(workdir) if workdir else out_root / "work" / f"{stamp}_{slugify(topic)}"
    else:
        ep = draft
        work = Path(workdir) if workdir else out_root / "work" / f"{stamp}_{slugify(ep.topic or topic)}"
    work.mkdir(parents=True, exist_ok=True)
    if not ep.topic:
        ep.topic = topic
    # 엔딩 '구독 · 좋아요' 부탁 (설정에서 끌 수 있다, 기본 켜짐)
    script_engine.apply_cta(ep, bool(getattr(cfg, "cta_enabled", True)), log=_log)
    _check_cancel(cancel_event)
    _prog(0.10, "대본 완료")

    # ---------------------------------------------------------------- 2. 이미지
    existing = {k: v for k, v in (ep.images or {}).items() if v and Path(v).exists()}
    if reuse_images and len(existing) >= 4:
        _log("이전에 만든 이미지 4장을 그대로 씁니다.")
        images = existing
    else:
        _log("장면 이미지 4장을 준비합니다...")
        images = visuals.prepare_images(ep, cfg, work, log=log, cancel_event=cancel_event)
    ep.images = images
    _check_cancel(cancel_event)
    _prog(0.30, "이미지 준비 완료")

    # ---------------------------------------------------------------- 3. 음성
    lines = _read_lines_cache(work, ep, cfg) if reuse_audio else None
    if lines:
        _log("같은 대본의 음성을 다시 씁니다 (이미 만들어 둔 파일).")
    else:
        _log("음성을 만듭니다 (Edge TTS)...")
        lines = tts.narrate(ep, cfg, work, log=log, cancel_event=cancel_event)
        (work / "audio" / "lines.json").write_text(
            json.dumps(lines, ensure_ascii=False, indent=1), encoding="utf-8")
    _check_cancel(cancel_event)
    _prog(0.45, "음성 완료")

    # ---------------------------------------------------------------- 4. 타임라인
    meta = tl.build_timeline(lines, lead=0.14, tail=0.12)
    starts, end = meta["starts"], meta["end"]
    if not (20.0 <= end <= 80.0):
        _log(f"[주의] 영상 길이가 {end:.1f}초입니다. 1분 쇼츠는 보통 30~45초가 좋습니다.")
    ep_dict = ep.to_dict()
    ep_dict.update({"start": 0.14, "starts": starts, "end": end})
    (work / "timeline.json").write_text(
        json.dumps({"starts": starts, "end": end, "fps": meta["fps"]}, indent=1), encoding="utf-8")
    (work / "episode.json").write_text(
        json.dumps(ep_dict, ensure_ascii=False, indent=2), encoding="utf-8")
    _prog(0.50, "타임라인 완료")

    # ---------------------------------------------------------------- 5. 오디오
    _check_cancel(cancel_event)
    _log("효과음·BGM을 섞고 음량을 -14 LUFS 로 맞춥니다...")
    try:
        mix_info = audio_mod.mix(lines, starts, end, ep_dict["scenes"], work, cfg, log=log)
    except audio_mod.AudioError as e:
        raise PipelineError(str(e)) from e
    _prog(0.55, "오디오 완료")

    # ---------------------------------------------------------------- 6. 영상
    _check_cancel(cancel_event)
    renderer = Renderer(ep_dict, cfg, tts_lines=lines)
    video_only = work / "video_only.mp4"
    _log(f"영상을 렌더합니다 · {end:.1f}초 · 1080x1920 · 30fps")

    def _rprog(p: float, msg: str) -> None:
        _prog(0.55 + 0.40 * p, msg)

    renderer.render_video(str(video_only), progress=_rprog, cancel_event=cancel_event)
    _check_cancel(cancel_event)
    _prog(0.96, "영상과 소리를 합치는 중")

    # ---------------------------------------------------------------- 7. 합치기
    name = f"why1min_{datetime.now().strftime('%Y%m%d_%H%M')}_{slugify(ep.topic or topic, 24)}"
    final = out_root / f"{name}.mp4"
    ffmpeg_util.ffmpeg(["-i", str(video_only), "-i", mix_info["path"],
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-shortest", "-movflags", "+faststart", str(final)],
                       desc="영상·소리 합치기")

    # ---------------------------------------------------------------- 8. 미리보기
    preview = out_root / f"{name}_preview.png"
    try:
        _prog(0.98, "미리보기 만드는 중")
        _make_preview(renderer, starts, end, preview)
    except Exception as e:  # noqa: BLE001
        _log(f"[주의] 미리보기 생성 실패: {e}")

    # ---------------------------------------------------------------- 9. 업로드 문안
    meta_path = out_root / f"{name}_업로드문안.md"
    meta_path.write_text(_upload_text(ep, end), encoding="utf-8")
    ep_copy = out_root / f"{name}_episode.json"
    try:
        ep_copy.write_text(json.dumps(ep_dict, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        ep_copy = Path("")

    dur = ffmpeg_util.media_duration(str(final)) or end
    note = ""
    if (cfg.image_provider in ("openai", "gemini")) and all(
            Path(images[k]).parent.name == "samples" for k in "abcd"):
        note = "이미지 API를 쓰지 못해 내장 샘플 이미지로 만들었습니다."
    if cfg.llm_provider == "demo":
        note = (note + " " if note else "") + "데모 대본으로 만든 예시입니다(업로드 전 AI 대본 권장)."

    cfg.remember_output(str(final))
    try:
        cfg.save()
    except Exception:
        pass
    _prog(1.0, "완료")
    _log(f"완성: {final} · {dur:.1f}초")
    return Result(video_path=str(final), preview_path=str(preview),
                  metadata_path=str(meta_path), episode_path=str(ep_copy) if ep_copy else "",
                  workdir=str(work), title=ep.youtube.get("title") or ep.title,
                  duration=round(dur, 2), note=note)


# --------------------------------------------------------------------------- 미리보기
def _make_preview(renderer: Renderer, starts: List[float], end: float, out_path: Path) -> None:
    rev = next((i for i, sc in enumerate(renderer.scenes) if sc.get("reveal")), 3)
    picks = [0.6, starts[min(1, len(starts) - 1)] + 1.0,
             starts[rev] + 1.2 if rev < len(starts) else end * 0.6,
             max(0.5, end - 2.2)]
    tiles = []
    for t in picks:
        tiles.append(renderer.frame(max(0.0, min(end - 0.2, t))).convert("RGB"))
    sheet = renderer.frame(max(0.0, starts[rev] + 1.2 if rev < len(starts) else 1.0)).convert("RGB")
    sheet.save(out_path)
    # 2x2 조합도 함께 남긴다 (폴더에서 한눈에 보기)
    grid = Path(str(out_path).replace("_preview.png", "_sheet.png"))
    cell = (540, 960)
    canvas = Image.new("RGB", (cell[0] * 2, cell[1] * 2), (0, 0, 0))
    for i, im in enumerate(tiles[:4]):
        canvas.paste(im.resize(cell), ((i % 2) * cell[0], (i // 2) * cell[1]))
    canvas.save(grid)


def _upload_text(ep, end: float) -> str:
    yt = ep.youtube or {}
    lines = [
        f"# {yt.get('title') or ep.title}",
        "",
        f"- 길이: {end:.1f}초 · 1080x1920 (9:16)",
        f"- 대본: {'데모(예시)' if ep.provider == 'demo' else ep.provider}",
        "",
        "## 유튜브 제목",
        yt.get("title") or ep.title,
        "",
        "## 설명란",
        (yt.get("description") or "").strip(),
        "",
        "## 해시태그",
        " ".join(h if str(h).startswith("#") else "#" + str(h) for h in (yt.get("hashtags") or [])),
        "",
        "## 태그 (쉼표로 구분)",
        ", ".join(str(t).lstrip("#") for t in (yt.get("tags") or [])),
        "",
        "## 업로드 체크",
        "- [ ] 쇼츠로 올리기 (9:16 · 60초 이내)",
        "- [ ] 제목/설명/태그 붙여넣기",
        "- [ ] 고정 댓글: 영상에서 궁금한 점, 댓글로 남겨 주세요.",
        "",
        "## 사용한 대사",
    ]
    for i, ln in enumerate(ep.lines, 1):
        lines.append(f"{i}. {ln.plain()}")
    return "\n".join(lines)
