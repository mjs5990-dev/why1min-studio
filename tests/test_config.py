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


def test_gemini_default_model_is_35_flash_lite():
    from why1min.config import LLM_MODELS, VERSION
    assert VERSION == "1.3.1"
    assert LLM_MODELS["gemini"][0] == "gemini-3.5-flash-lite"
    assert AppConfig(llm_provider="gemini").model_name == "gemini-3.5-flash-lite"


def test_old_config_gemini_model_is_migrated(tmp_path):
    """v1.3.0 config.json 의 gemini-2.5-flash 는 불러올 때 옮겨져야 한다."""
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"llm_provider": "gemini", "llm_model": "gemini-2.5-flash",
                             "gemini_api_key": "AIza-test"}), encoding="utf-8")
    c = AppConfig.load(str(p))
    assert c.llm_model == "gemini-3.5-flash-lite"
    assert c.gemini_api_key == "AIza-test"


def test_live_gemini_model_choice_kept(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"llm_provider": "gemini", "llm_model": "gemini-2.5-pro"}),
                 encoding="utf-8")
    assert AppConfig.load(str(p)).llm_model == "gemini-2.5-pro"
