from pathlib import Path

from why1min import visuals
from why1min.config import AppConfig, assets_dir


def test_samples_exist():
    paths = visuals._sample_paths()
    assert set(paths) == set("abcd")
    for p in paths.values():
        assert Path(p).exists()


def test_folder_mapping(tmp_path):
    from PIL import Image
    for i in range(2):
        Image.new("RGB", (108, 192), (i * 40, 20, 30)).save(tmp_path / f"{i}.jpg")
    paths = visuals._folder_paths(str(tmp_path))
    assert set(paths) == set("abcd")
    assert Path(paths["a"]).name == "0.jpg"
    assert Path(paths["c"]).name == "0.jpg"   # 2장이면 돌려 쓴다


def test_prepare_images_sample(tmp_path, demo_ep):
    paths = visuals.prepare_images(demo_ep, AppConfig(), tmp_path)
    assert len(paths) == 4
    assert all(Path(p).exists() for p in paths.values())


def test_image_cost_text():
    assert visuals.estimate_image_cost("sample", "x") == "무료"
    assert "OpenAI" not in visuals.estimate_image_cost("openai", "gpt-image-1")
    assert "$" in visuals.estimate_image_cost("openai", "gpt-image-1")


class _Resp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.text = ""

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def _b64_png(w=60, h=100):
    import base64, io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (30, 60, 90)).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def test_generate_openai_parses_b64(tmp_path, monkeypatch):
    import requests
    payload = {"data": [{"b64_json": _b64_png()}]}
    monkeypatch.setattr(requests, "post", lambda *a, **k: _Resp(payload))
    out = tmp_path / "a.png"
    visuals.generate_openai("prompt", out, "sk-test")
    from PIL import Image
    im = Image.open(out)
    assert im.size == (1080, 1920)


def test_generate_gemini_parses_predictions(tmp_path, monkeypatch):
    import requests
    payload = {"predictions": [{"bytesBase64Encoded": _b64_png(90, 160)}]}
    monkeypatch.setattr(requests, "post", lambda *a, **k: _Resp(payload))
    out = tmp_path / "b.png"
    visuals.generate_gemini("prompt", out, "key")
    from PIL import Image
    assert Image.open(out).size == (1080, 1920)


def test_image_api_failure_falls_back(tmp_path, demo_ep, monkeypatch):
    from why1min.config import AppConfig
    cfg = AppConfig(image_provider="openai", image_fallback=True)
    def boom(*a, **k):
        raise visuals.ImageError("quota")
    monkeypatch.setattr(visuals, "generate_openai", boom)
    paths = visuals.prepare_images(demo_ep, cfg, tmp_path)
    assert all(Path(p).exists() for p in paths.values())
