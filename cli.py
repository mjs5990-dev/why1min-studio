#!/usr/bin/env python3
"""Why1Min Studio 명령줄 실행기.

예)
  python cli.py --topic "비 오는 날 유독 졸린 이유"
  python cli.py --topic "..." --llm gemini --images openai
  python cli.py --episode "C:\\...\\episode.json"        # 대본만 고쳐 다시 렌더
  python cli.py --check                                  # ffmpeg·폰트·BGM 점검
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from why1min import __version__, assets_dir, ffmpeg_util  # noqa: E402
from why1min.config import AppConfig, IMAGE_PROVIDERS, LLM_PROVIDERS, config_path  # noqa: E402
from why1min.pipeline import Cancelled, PipelineError, produce  # noqa: E402
from why1min.script_engine import Episode, ScriptError  # noqa: E402


def _check() -> int:
    ok = True
    try:
        exe = ffmpeg_util.find_ffmpeg()
        print(f"[OK] ffmpeg: {exe}")
    except Exception as e:  # noqa: BLE001
        ok = False
        print(f"[X] ffmpeg: {e}")
    for name in ("Pretendard-Black.otf", "Pretendard-ExtraBold.otf",
                 "Pretendard-SemiBold.otf", "Pretendard-Bold.otf", "bed_mystery.mp3"):
        p = assets_dir() / name
        print(f"[{'OK' if p.exists() else 'X'}] {name}")
        ok = ok and p.exists()
    for k in "abcd":
        p = assets_dir() / "samples" / f"sample_{k}.jpg"
        print(f"[{'OK' if p.exists() else 'X'}] samples/sample_{k}.jpg")
        ok = ok and p.exists()
    print(f"설정 파일: {config_path()}")
    print("결과:", "정상" if ok else "문제 있음")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Why1Min Studio · 왜 그런지 1분 쇼츠 자동 제작")
    ap.add_argument("--topic", help="주제 한 줄")
    ap.add_argument("--episode", help="이미 만든 episode.json 으로 렌더만")
    ap.add_argument("--llm", choices=list(LLM_PROVIDERS), help="대본 제공자")
    ap.add_argument("--images", choices=list(IMAGE_PROVIDERS), help="이미지 소스")
    ap.add_argument("--folder", default="", help="--images folder 일 때 이미지 폴더")
    ap.add_argument("--out", default="", help="결과 저장 폴더")
    ap.add_argument("--voice", default="", help="Edge TTS 목소리")
    ap.add_argument("--rate", type=int, default=None, help="말 속도 %% (기본 22)")
    ap.add_argument("--pitch", type=int, default=None, help="피치 Hz (기본 -3)")
    ap.add_argument("--no-bgm", action="store_true", help="BGM 없이 만들기")
    ap.add_argument("--bgm-file", default="", help="내 PC 의 MP3/WAV BGM 파일 경로")
    ap.add_argument("--bgm-gain", choices=["soft", "normal", "clear"], default=None,
                    help="BGM 크기: soft(약하게) / normal(보통) / clear(선명하게)")
    ap.add_argument("--no-cta", action="store_true", help="마지막 '구독 · 좋아요' 부탁 빼기")
    ap.add_argument("--check", action="store_true", help="환경 점검")
    ap.add_argument("--version", action="version", version=f"Why1Min Studio {__version__}")
    args = ap.parse_args(argv)

    if args.check:
        return _check()

    cfg = AppConfig.load()
    if args.llm:
        cfg.llm_provider = args.llm
        cfg.llm_model = ({"demo": "demo-writer", "openai": "gpt-4o-mini",
                          "gemini": "gemini-3.5-flash-lite"}).get(args.llm, cfg.llm_model)
    if args.images:
        cfg.image_provider = args.images
    if args.folder:
        cfg.image_folder = args.folder
    if args.out:
        cfg.output_dir = args.out
    if args.voice:
        cfg.voice = args.voice
    if args.rate is not None:
        cfg.rate = args.rate
    if args.pitch is not None:
        cfg.pitch_hz = args.pitch
    if args.no_bgm:
        cfg.bgm_enabled = False
    if args.bgm_file:
        cfg.bgm_file = args.bgm_file
    if args.bgm_gain:
        cfg.bgm_gain = args.bgm_gain
    if args.no_cta:
        cfg.cta_enabled = False

    def log(msg: str) -> None:
        print(msg, flush=True)

    last = {"p": -1}

    def progress(p: float, msg: str = "") -> None:
        pct = int(round(p * 100))
        if pct != last["p"]:
            last["p"] = pct
            if pct % 5 == 0 or pct >= 100:
                print(f"  [{pct:3d}%] {msg}", flush=True)

    draft = None
    if args.episode:
        p = Path(args.episode).expanduser()
        if not p.exists():
            print(f"[오류] 대본 파일이 없습니다: {p}")
            return 2
        try:
            draft = Episode.load(str(p))
        except Exception as e:  # noqa: BLE001
            print(f"[오류] 대본을 읽지 못했습니다: {e}")
            return 2
        if not args.topic:
            args.topic = draft.topic

    if not args.topic:
        ap.print_help()
        return 2

    print(f"Why1Min Studio {__version__} · 주제: {args.topic}")
    print(f"  대본 {cfg.llm_provider} / 이미지 {cfg.image_provider} / "
          f"목소리 {cfg.voice} {cfg.rate:+d}% / BGM {cfg.bgm_gain if cfg.bgm_enabled else '없음'}"
          f" / CTA {'켜짐' if cfg.cta_enabled else '끔'}")
    try:
        res = produce(args.topic, cfg, log=log, progress=progress, draft=draft)
    except Cancelled as e:
        print(f"\n[중지] {e}")
        return 130
    except (PipelineError, ScriptError) as e:
        print(f"\n[오류] {e}")
        return 1
    except KeyboardInterrupt:
        print("\n[중지] 사용자가 멈췄습니다.")
        return 130
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"\n[오류] 예상하지 못한 문제: {e}")
        return 1

    print("\n=== 완성 ===")
    print("영상:", res.video_path)
    print("미리보기:", res.preview_path)
    print("업로드 문안:", res.metadata_path)
    print("대본:", res.episode_path)
    print("작업 폴더:", res.workdir)
    print(f"길이: {res.duration:.1f}초")
    if res.note:
        print("참고:", res.note)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
