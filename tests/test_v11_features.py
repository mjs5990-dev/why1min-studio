"""v1.1 기능 테스트: 엔딩 '구독 · 좋아요' CTA, BGM 컴프레션·덕킹, GUI 설정 연결.

화면 없이(GUI는 가짜 위젯으로) 코드 경로를 검증한다.
소리 테스트는 ffmpeg 로 짧은 합성 음성을 만들어 실제 믹스 결과의 dB 를 잰다.
"""
import json
import subprocess
import sys
import types
import wave
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

from why1min import audio, script_engine
from why1min.config import AppConfig, assets_dir
from why1min.render import Renderer


# --------------------------------------------------------------------------- CTA
def test_apply_cta_adds_subscribe_and_like(demo_ep):
    ep = script_engine.apply_cta(demo_ep, True)
    last = ep.lines[-1].plain()
    assert "구독" in last and "좋아요" in last
    assert ep.scenes[-1].cta is True


def test_apply_cta_only_subscribe_gets_like():
    ep = script_engine.demo_episode("테스트 주제")
    ep.lines[-1].text = "끝까지 봐 주셔서 고맙습니다. 구독 부탁드립니다."
    ep = script_engine.apply_cta(ep, True)
    text = ep.lines[-1].plain()
    assert "구독" in text and "좋아요" in text
    assert "구독과 좋아요, 부탁드립니다!" not in text   # 이미 있는 구독을 살린다


def test_apply_cta_is_idempotent(demo_ep):
    once = script_engine.apply_cta(demo_ep, True).lines[-1].text
    twice = script_engine.apply_cta(demo_ep, True).lines[-1].text
    assert once == twice


def test_apply_cta_off_removes_cta_scene(demo_ep):
    before = demo_ep.lines[-1].text
    ep = script_engine.apply_cta(demo_ep, False)
    assert ep.lines[-1].text == before
    assert ep.scenes[-1].cta is False


def test_demo_last_line_is_cta():
    ep = script_engine.demo_episode("비 오는 날 유독 졸린 이유")
    assert "구독" in ep.lines[-1].plain() and "좋아요" in ep.lines[-1].plain()


def test_prompt_asks_for_cta():
    prompt = script_engine.build_prompt("테스트")
    assert "구독과 좋아요, 부탁드립니다!" in prompt


# --------------------------------------------------------------------------- 렌더 타이밍
def _episode_with_tts(tmp_path):
    samples = {k: str(assets_dir() / "samples" / f"sample_{k}.jpg") for k in "abcd"}
    lines = [
        {"text": "첫 문장입니다.", "pad": 0.1},
        {"text": "마지막입니다. 구독과 좋아요, 부탁드립니다!", "pad": 0.1},
    ]
    scenes = [
        {"img": "a", "top": "테스트", "big": [[["첫 문장"]]],
         "z": [1.02, 1.08], "pan": [[540, 1000], [540, 950]]},
        {"img": "b", "dim": 0.35, "cta": True, "big": [[["마지막"]]],
         "z": [1.02, 1.06], "pan": [[540, 1000], [540, 980]]},
    ]
    ep = {"topic": "t", "lines": lines, "scenes": scenes, "images": samples,
          "start": 0.14, "starts": [0.14, 2.40], "end": 5.40}
    tts = [
        {"text": lines[0]["text"], "dur": 2.06, "pad": 0.1, "file": "", "words": []},
        {"text": lines[1]["text"], "dur": 2.90, "pad": 0.1, "file": "",
         "words": [{"t": 0.0, "d": 0.5, "w": "마지막입니다"},
                   {"t": 0.9, "d": 0.5, "w": "구독과"},
                   {"t": 1.4, "d": 0.5, "w": "좋아요,"},
                   {"t": 2.0, "d": 0.7, "w": "부탁드립니다!"}]},
    ]
    return ep, tts


def test_cta_badge_appears_when_word_is_spoken(tmp_path):
    ep, tts = _episode_with_tts(tmp_path)
    r = Renderer(ep, AppConfig(), tts_lines=tts)
    # '구독과' 는 2.40 + 0.9 = 3.30 초에 시작, 배지는 0.15초 먼저
    assert r.cta_t == pytest.approx(3.15, abs=0.01)
    img_early = r.frame(3.0)
    img_late = r.frame(3.6)
    # 배지가 뜨기 전/후 프레임이 실제로 달라야 한다
    assert img_early.tobytes() != img_late.tobytes()


def test_subtitle_spans_use_tts_duration(tmp_path):
    ep, tts = _episode_with_tts(tmp_path)
    r = Renderer(ep, AppConfig(), tts_lines=tts)
    first = r.cue[0]
    assert first[0][0] < 0.2
    # 첫 줄 자막은 실제 음성 길이(2.06초)에 맞춰 바뀐다 (예전처럼 한 순간에 끝나지 않음)
    assert first[-1][1] > 2.0


def test_cta_off_hides_badge(tmp_path):
    ep, tts = _episode_with_tts(tmp_path)
    cfg = AppConfig()
    cfg.cta_enabled = False
    r = Renderer(ep, cfg, tts_lines=tts)
    assert r.frame(3.6).tobytes() != Renderer(ep, AppConfig(), tts_lines=tts).frame(3.6).tobytes()


# --------------------------------------------------------------------------- BGM
def _write_wav(path: Path, x: np.ndarray, sr: int = 48000) -> str:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    return str(path)


def test_bed_compression_evens_out_levels(tmp_path):
    sr = 48000
    quiet = np.random.default_rng(1).normal(0, 0.05, sr * 2)
    loud = np.random.default_rng(2).normal(0, 0.80, sr * 2)
    x = np.concatenate([quiet, loud])
    before = abs(audio._rms_db(loud) - audio._rms_db(x[: sr * 2]))
    y = audio._compress_bed(x)
    after = abs(audio._rms_db(y[sr * 2:]) - audio._rms_db(y[: sr * 2]))
    assert after < before - 3     # 조용한 구간이 확실히 올라온다
    assert float(np.max(np.abs(y))) <= 0.96


def test_bgm_presets_are_ordered():
    soft, normal, clear = (audio.bgm_preset(k)["gap_db"] for k in ("soft", "normal", "clear"))
    assert soft < normal < clear
    assert audio.bgm_preset("없는값")["label"] == "보통"


def _synthetic_lines(tmp_path):
    sr = 48000
    t = np.arange(int(sr * 0.9)) / sr
    tone = 0.6 * np.sin(2 * np.pi * 300 * t) * np.hanning(len(t))
    files = []
    for i in range(2):
        p = tmp_path / f"line{i}.wav"
        _write_wav(p, tone)
        files.append({"text": f"줄{i}", "file": str(p), "dur": 0.9, "pad": 0.6,
                      "words": [{"t": 0.0, "d": 0.3, "w": f"줄{i}"}]})
    return files


def test_mix_ducks_bed_under_voice(tmp_path):
    lines = _synthetic_lines(tmp_path)
    starts = [0.14, 2.30]
    end = 4.60
    scenes = [{"img": "a"}, {"img": "b", "cta": True}]
    cfg = AppConfig()
    cfg.sfx_enabled = False
    cfg.bgm_gain = "normal"
    info = audio.mix(lines, starts, end, scenes, tmp_path, cfg)
    assert info["bed"].endswith("bed_mystery.mp3")
    assert info["bed_gap_db"] is not None and info["bed_speech_db"] is not None
    # 말할 때는 줄고, 말 사이에는 커진다 (약 9dB 차이)
    assert info["bed_gap_db"] - info["bed_speech_db"] > 5
    assert -30 <= info["bed_gap_db"] <= -22
    assert -38 <= info["bed_speech_db"] <= -30
    assert Path(info["path"]).exists()


def test_mix_accepts_user_bgm_file(tmp_path):
    lines = _synthetic_lines(tmp_path)
    bed = tmp_path / "my_bgm.wav"
    _write_wav(bed, np.random.default_rng(4).normal(0, 0.2, 48000 * 6))
    cfg = AppConfig()
    cfg.sfx_enabled = False
    cfg.bgm_file = str(bed)
    info = audio.mix(lines, [0.14, 2.30], 4.60, [{"img": "a"}, {"img": "b", "cta": True}],
                     tmp_path, cfg)
    assert info["bed"] == str(bed)
    assert info["bed_gap_db"] is not None


def test_mix_without_bgm(tmp_path):
    lines = _synthetic_lines(tmp_path)
    cfg = AppConfig()
    cfg.bgm_enabled = False
    cfg.sfx_enabled = False
    info = audio.mix(lines, [0.14, 2.30], 4.60, [{"img": "a"}, {"img": "b", "cta": True}],
                     tmp_path, cfg)
    assert info["duck"] is False
    assert Path(info["path"]).exists()


def test_missing_user_bgm_raises_korean_error(tmp_path):
    lines = _synthetic_lines(tmp_path)
    cfg = AppConfig()
    cfg.bgm_file = str(tmp_path / "없는파일.mp3")
    with pytest.raises(audio.AudioError) as e:
        audio.mix(lines, [0.14, 2.30], 4.60, [{"img": "a"}, {"img": "b"}], tmp_path, cfg)
    assert "BGM 파일" in str(e.value)


# --------------------------------------------------------------------------- 설정·GUI
def test_config_new_fields_roundtrip(tmp_path):
    p = tmp_path / "config.json"
    c = AppConfig()
    c.bgm_gain = "clear"
    c.bgm_file = "D:/music/x.mp3"
    c.cta_enabled = False
    c.save(str(p))
    back = AppConfig.load(str(p))
    assert (back.bgm_gain, back.bgm_file, back.cta_enabled) == ("clear", "D:/music/x.mp3", False)


class _Widget:
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: _Widget()


def _install_gui_stubs(monkeypatch):
    ctk = types.ModuleType("customtkinter")
    ctk.CTk = _Widget
    for fn in ("set_appearance_mode", "set_default_color_theme"):
        setattr(ctk, fn, lambda *a, **k: None)
    for name in ("CTkFrame", "CTkLabel", "CTkButton", "CTkTextbox", "CTkOptionMenu",
                 "CTkProgressBar", "CTkSwitch", "CTkSlider", "CTkEntry", "CTkTabview",
                 "CTkScrollableFrame", "CTkFont", "CTkComboBox"):
        setattr(ctk, name, _Widget)
    monkeypatch.setitem(sys.modules, "customtkinter", ctk)
    tk = types.ModuleType("tkinter")
    tk.filedialog = MagicMock()
    tk.messagebox = MagicMock()
    monkeypatch.setitem(sys.modules, "tkinter", tk)
    monkeypatch.setitem(sys.modules, "tkinter.filedialog", tk.filedialog)
    monkeypatch.setitem(sys.modules, "tkinter.messagebox", tk.messagebox)


def test_gui_collects_bgm_and_cta_settings(monkeypatch):
    _install_gui_stubs(monkeypatch)
    sys.modules.pop("gui", None)
    import gui

    app = gui.StudioApp()
    for name in ("key_openai", "key_gemini", "model_menu", "voice_menu", "image_model_menu",
                 "folder_entry", "out_entry"):
        setattr(app, name, MagicMock(get=lambda: "gpt-4o-mini" if name == "model_menu" else ""))
    for name in ("rate_slider", "pitch_slider"):
        setattr(app, name, MagicMock(get=lambda: 22))
    for name in ("fallback_switch", "sfx_switch", "bgm_switch", "cta_switch"):
        setattr(app, name, MagicMock(get=lambda: 1))
    app.bgm_gain_menu = MagicMock(get=lambda: "선명하게")
    app.bgm_entry = MagicMock(get=lambda: "D:/music/bgm.mp3")

    cfg = app._collect()
    assert cfg.bgm_gain == "clear"
    assert cfg.bgm_file == "D:/music/bgm.mp3"
    assert cfg.cta_enabled is True
    assert cfg.bgm_enabled is True
