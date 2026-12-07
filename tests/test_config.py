import json
import subprocess

import pytest

from why1min import ffmpeg_util
from why1min.config import AppConfig, config_path


def test_config_roundtrip(tmp_path):
    p = tmp_path / "config.json"
    c = AppConfig(openai_api_key="sk-test-123456789", llm_provider="gemini", rate=25)
    c.save(str(p))
    loaded = AppConfig.load(str(p))
    assert loaded.openai_api_key == "sk-test-123456789"
    assert loaded.llm_provider == "gemini"
    assert loaded.rate == 25


def test_mask_key():
    from why1min.config import mask_key
    assert mask_key("") == "(없음)"
    assert mask_key("sk-abcdefghijklmnop").startswith("sk-a")
    assert mask_key("sk-abcdefghijklmnop").endswith("mnop")


def test_output_dir_default(monkeypatch, tmp_path):
    c = AppConfig(output_dir=str(tmp_path / "x"))
    assert c.resolved_output_dir() == tmp_path / "x"


def test_ffmpeg_found():
    exe = ffmpeg_util.find_ffmpeg()
    assert exe
    out = subprocess.check_output([exe, "-version"]).decode()
    assert "ffmpeg" in out.lower()


def test_media_duration(tmp_path):
    exe = ffmpeg_util.find_ffmpeg()
    tone = tmp_path / "t.mp3"
    subprocess.check_call([exe, "-y", "-v", "error", "-f", "lavfi", "-i",
                           "sine=frequency=440:duration=1.5", "-q:a", "9", str(tone)])
    dur = ffmpeg_util.media_duration(str(tone))
    assert 1.2 <= dur <= 1.8
