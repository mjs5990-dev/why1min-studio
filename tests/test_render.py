import json
from pathlib import Path

import pytest

from why1min import ffmpeg_util
from why1min.config import AppConfig, assets_dir
from why1min.render import Renderer


@pytest.fixture()
def episode(tmp_path):
    samples = {k: str(assets_dir() / "samples" / f"sample_{k}.jpg") for k in "abcd"}
    ep = {
        "topic": "테스트",
        "lines": [
            {"text": "첫 문장 **강조**입니다.", "dur": 1.2, "pad": 0.1,
             "words": [{"t": 0.0, "d": 0.3, "w": "첫"}, {"t": 0.4, "d": 0.3, "w": "문장"},
                       {"t": 0.8, "d": 0.3, "w": "강조입니다"}]},
            {"text": "둘째 문장입니다.", "dur": 1.2, "pad": 0.1,
             "words": [{"t": 0.0, "d": 0.4, "w": "둘째"}, {"t": 0.5, "d": 0.4, "w": "문장입니다"}]},
        ],
        "scenes": [
            {"img": "a", "z": [1.02, 1.08], "pan": [[540, 1000], [540, 950]],
             "top": "테스트 장면", "big": [[["첫 문장"], ["강조", "y"]]], "small": "작은 설명"},
            {"img": "b", "z": [1.02, 1.06], "pan": [[540, 1000], [540, 980]],
             "dim": 0.35, "cta": True, "big": [[["구독해"], ["주세요", "y"]]],
             "small": "1분 과학"},
        ],
        "images": samples,
        "start": 0.14,
        "end": 2.9,
        "starts": [0.14, 1.44],
    }
    return ep


def test_frame_size_and_mode(episode):
    r = Renderer(episode, AppConfig())
    img = r.frame(0.5)
    assert img.size == (1080, 1920)
    assert img.mode == "RGBA"
    # 검은 화면이 아니어야 한다 (배경 + 스크림 + 글자)
    from PIL import ImageStat
    assert sum(ImageStat.Stat(img.convert("RGB")).mean) > 12


def test_still(tmp_path, episode):
    r = Renderer(episode, AppConfig())
    p = tmp_path / "still.png"
    r.save_still(1.6, str(p))
    assert p.exists() and p.stat().st_size > 5000


def test_short_video_encode(tmp_path, episode):
    episode["end"] = 1.2
    r = Renderer(episode, AppConfig())
    out = tmp_path / "v.mp4"
    r.render_video(str(out))
    assert out.exists() and out.stat().st_size > 3000
    info = ffmpeg_util.probe(str(out))
    assert info["width"] == 1080 and info["height"] == 1920


def test_missing_image(tmp_path, episode):
    episode["images"]["c"] = str(tmp_path / "nope.png")
    r = Renderer(episode, AppConfig())
    from why1min.render import RenderError
    with pytest.raises(RenderError):
        r.prepare()
