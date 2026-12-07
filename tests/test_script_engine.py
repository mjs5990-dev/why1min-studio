import json

import pytest

from why1min import script_engine as se


def test_extract_json_plain():
    assert se.extract_json('{"a": 1}')["a"] == 1


def test_extract_json_fence_and_prose():
    text = '설명입니다.\n```json\n{"lines": ["x"]}\n```\n끝.'
    assert se.extract_json(text)["lines"] == ["x"]


def test_extract_json_trailing_comma():
    assert se.extract_json('{"a": [1,2,], }')["a"] == [1, 2]


def test_extract_json_failure():
    with pytest.raises(se.ScriptError):
        se.extract_json("그냥 문장")


def _base(lines=None):
    return {
        "lines": lines or [
            {"text": "첫 줄 **후킹**입니다.", "pad": 0.2},
            {"text": "둘째 줄, 원리를 **설명**합니다.", "pad": 0.2},
            {"text": "셋째 줄, 사례를 **보여** 줍니다.", "pad": 0.2},
            {"text": "넷째 줄, 반전은 **이것**입니다.", "pad": 0.2},
            {"text": "다섯째 줄, 정리 **문장**입니다.", "pad": 0.2},
            {"text": "여섯째 줄, 구독해 주세요.", "pad": 0.25},
        ],
        "youtube": {"title": "제목", "description": "설명", "hashtags": ["#1분과학"], "tags": ["a", "b"]},
    }


def test_normalize_minimal_repairs_scenes():
    ep = se.normalize_episode(_base(), topic="테스트 주제")
    assert len(ep.lines) == 6
    assert len(ep.scenes) == 6
    assert ep.scenes[-1].cta is True
    assert sum(1 for s in ep.scenes if s.reveal) == 1
    assert all(s.big or s.reveal for s in ep.scenes)
    assert "#Shorts" in ep.youtube["hashtags"]


def test_normalize_cta_moves_to_last():
    data = _base()
    data["scenes"] = [{"cta": True}, {}, {}, {}, {}, {}]
    ep = se.normalize_episode(data, topic="t")
    assert not ep.scenes[0].cta
    assert ep.scenes[-1].cta


def test_normalize_reveal_dedup():
    data = _base()
    data["scenes"] = [{}, {}, {}, {"reveal": {"keyword": "가"}}, {"reveal": {"keyword": "나"}}, {}]
    ep = se.normalize_episode(data, topic="t")
    kws = [s.reveal["keyword"] for s in ep.scenes if s.reveal]
    assert kws == ["가"]


def test_normalize_too_few_lines():
    with pytest.raises(se.ScriptError):
        se.normalize_episode({"lines": ["하나", "둘"]}, topic="t")


def test_marker_repair():
    data = _base()
    data["lines"][0]["text"] = "**짝이 안 맞는 강조입니다."
    ep = se.normalize_episode(data, topic="t")
    assert ep.lines[0].text.count("**") % 2 == 0


def test_auto_big_highlights_keyword():
    big = se.auto_big("빗소리는 **일정한 소리**라서 뇌를 이완시킵니다")
    joined = " ".join(" ".join(s[0] for s in line) for line in big)
    assert "일정한 소리" in joined
    assert any(s[1] == "y" for line in big for s in line)


def test_demo_episode_structure(demo_ep):
    assert demo_ep.provider == "demo"
    assert len(demo_ep.lines) == 6
    assert demo_ep.scenes[-1].cta
    assert len(demo_ep.image_prompts) == 4
    assert demo_ep.youtube["title"]
    assert "#Shorts" in demo_ep.youtube["hashtags"]


def test_metadata_text(demo_ep):
    text = demo_ep.metadata_text()
    assert "[유튜브 제목]" in text and "[태그" in text


def test_roundtrip(tmp_path, demo_ep):
    p = tmp_path / "ep.json"
    demo_ep.save(str(p))
    loaded = se.Episode.load(str(p))
    assert [ln.text for ln in loaded.lines] == [ln.text for ln in demo_ep.lines]
    assert len(loaded.scenes) == len(demo_ep.scenes)


def test_to_newlines_variants():
    assert se._to_newlines("가<br>나") == "가\n나"
    assert se._to_newlines("가\\n나") == "가\n나"
    assert se._to_newlines("가\\\\n나") == "가\n나"


def test_schema_example_is_valid_episode():
    data = se.extract_json(se.SCHEMA_EXAMPLE)
    ep = se.normalize_episode(data, topic=data["topic"])
    assert len(ep.lines) == 6 and len(ep.scenes) == 6
    assert ep.scenes[-1].cta
    rev = [s for s in ep.scenes if s.reveal]
    assert len(rev) == 1 and "\n" in rev[0].reveal["sub"]
    assert ep.scenes[0].big[0][1][1] == "y"


def test_last_scene_is_cta_not_reveal():
    data = _base()
    data["lines"] = data["lines"][:4]
    data["scenes"] = [{}, {}, {}, {"reveal": {"keyword": "마지막 반전"}}]
    ep = se.normalize_episode(data, topic="t")
    assert ep.scenes[-1].cta and not ep.scenes[-1].reveal
    assert ep.scenes[-1].big
    assert any(s.reveal for s in ep.scenes[:-1])


def test_default_gemini_model_is_35_flash_lite():
    assert se.DEFAULT_GEMINI_MODEL == "gemini-3.5-flash-lite"


def test_gemini_retired_model_falls_back(monkeypatch):
    """gemini-2.5-flash 404 → gemini-3.5-flash-lite 로 한 번 더 시도."""
    seen = []

    def fake_post(url, provider, headers, payload, timeout=180):
        seen.append(url)
        if "models/gemini-2.5-flash:" in url:
            raise se.ScriptError(
                "Gemini 모델을 찾지 못했습니다(404). 모델 이름을 확인하세요.\n"
                "This model models/gemini-2.5-flash is no longer available to new users.")
        return {"candidates": [{"content": {"parts": [{"text": "{\"ok\": 1}"}]}}]}

    monkeypatch.setattr(se, "_post", fake_post)
    monkeypatch.setattr(se.time, "sleep", lambda *_: None)
    text, used = se.call_gemini_model("p", "key", "gemini-2.5-flash")
    assert used == "gemini-3.5-flash-lite"
    assert "gemini-3.5-flash-lite" in seen[-1]
    assert len(seen) == 2
    assert se.call_gemini("p", "key", "gemini-2.5-flash").startswith("{")


def test_gemini_auth_error_is_not_retried(monkeypatch):
    seen = []

    def fake_post(url, provider, headers, payload, timeout=180):
        seen.append(url)
        raise se.ScriptError("Gemini API 키가 올바르지 않습니다(401). 설정 탭에서 확인하세요.")

    monkeypatch.setattr(se, "_post", fake_post)
    with pytest.raises(se.ScriptError):
        se.call_gemini_model("p", "bad", "gemini-2.5-flash")
    assert len(seen) == 1


def test_gemini_discovers_model_when_all_names_fail(monkeypatch):
    """이름을 모두 모르는 모델로 바꿔도, API 모델 목록에서 골라 한 번 더 시도한다."""
    seen = []

    def fake_post(url, provider, headers, payload, timeout=180):
        seen.append(url)
        raise se.ScriptError(
            "Gemini 모델을 찾지 못했습니다(404). 모델 이름을 확인하세요.\n"
            "This model is no longer available to new users.")

    monkeypatch.setattr(se, "_post", fake_post)
    monkeypatch.setattr(se.time, "sleep", lambda *_: None)
    monkeypatch.setattr(se, "_discover_gemini_models",
                        lambda key: ["gemini-9.9-flash-lite", "gemini-9.9-pro"])
    # 목록에서 받은 모델도 fake_post 가 404 를 내므로 최종적으로 실패해야 한다
    with pytest.raises(se.ScriptError):
        se.call_gemini_model("p", "key", "gemini-2.5-flash")
    tried_models = [u.split("/models/")[1].split(":")[0] for u in seen]
    assert "gemini-9.9-flash-lite" in tried_models
    assert len(tried_models) == len(set(tried_models))   # 같은 모델을 두 번 부르지 않는다


def test_gemini_discovery_success(monkeypatch):
    def fake_post(url, provider, headers, payload, timeout=180):
        if "gemini-9.9-flash-lite:" in url:
            return {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}
        raise se.ScriptError("Gemini 모델을 찾지 못했습니다(404). This model is no longer available.")

    monkeypatch.setattr(se, "_post", fake_post)
    monkeypatch.setattr(se.time, "sleep", lambda *_: None)
    monkeypatch.setattr(se, "_discover_gemini_models", lambda key: ["gemini-9.9-flash-lite"])
    text, used = se.call_gemini_model("p", "key", "gemini-2.5-flash")
    assert used == "gemini-9.9-flash-lite"
