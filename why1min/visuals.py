"""장면 이미지 4장 준비.

  sample : 프로그램에 들어 있는 9:16 샘플 4장 (키 불필요 · 무료)
  folder : 사용자가 고른 폴더의 사진 (무료)
  openai : OpenAI Images (gpt-image-1 / dall-e-3)
  gemini : Google Gemini Imagen

생성에 실패해도 'API 실패 시 샘플 이미지로 계속'이 켜져 있으면 샘플로 렌더를 이어 간다.
키가 없어도 파이프라인 전체를 끝까지 돌려 볼 수 있게 하기 위해서다.
"""
from __future__ import annotations

import base64
import io
import time
from pathlib import Path
from typing import Dict, List, Optional

import requests
from PIL import Image, ImageFilter

from .config import assets_dir

OPENAI_IMAGES_URL = "https://api.openai.com/v1/images/generations"
GEMINI_IMAGEN_URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
                     "{model}:predict?key={key}")

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
DEFAULT_GEMINI_IMAGE_MODEL = "imagen-4.0-generate-001"

STYLE_SUFFIX = ("vertical 9:16 composition, cinematic documentary still, moody low-key lighting, "
                "deep shadows, muted teal and amber palette, photorealistic, high detail, "
                "no text, no letters, no watermark, keep the top and bottom areas calm")


class ImageError(RuntimeError):
    """사용자에게 그대로 보여 줄 수 있는 한국어 오류."""


def _pick_error(r: requests.Response) -> str:
    try:
        data = r.json()
    except Exception:
        return (r.text or "")[:300].strip()
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err)
        if err:
            return str(err)
        if data.get("message"):
            return str(data["message"])
    return str(data)[:300]


def _raise_for(r: requests.Response, provider: str) -> None:
    if r.status_code < 400:
        return
    detail = _pick_error(r)
    if r.status_code == 401:
        raise ImageError(f"{provider} API 키가 올바르지 않습니다(401). {detail}")
    if r.status_code in (402, 403):
        raise ImageError(f"{provider} 결제/권한 문제입니다({r.status_code}). 크레딧과 요금제를 확인하세요. {detail}")
    if r.status_code == 429:
        raise ImageError(f"{provider} 호출 한도에 걸렸습니다(429). 잠시 후 다시 시도하세요. {detail}")
    raise ImageError(f"{provider} 이미지 생성 실패(HTTP {r.status_code}): {detail}")


def _save_vertical(raw: bytes, out_path: Path) -> str:
    """받은 이미지를 1080x1920 세로로 맞춰 저장한다(남는 부분은 잘라 낸다)."""
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    target_w, target_h = 1080, 1920
    r = max(target_w / im.width, target_h / im.height)
    im = im.resize((max(1, int(im.width * r + 0.5)), max(1, int(im.height * r + 0.5))),
                   Image.LANCZOS)
    x = (im.width - target_w) // 2
    y = (im.height - target_h) // 2
    im = im.crop((x, y, x + target_w, y + target_h))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path, quality=93, optimize=True)
    return str(out_path)


# --------------------------------------------------------------------------- OpenAI
def generate_openai(prompt: str, out_path: Path, api_key: str, model: str = "gpt-image-1",
                    quality: str = "medium", timeout: int = 240) -> str:
    if not api_key.strip():
        raise ImageError("OpenAI API 키가 비어 있습니다. 설정 탭에서 입력하세요.")
    model = (model or "gpt-image-1").strip()
    payload = {"model": model, "prompt": prompt, "n": 1}
    if model.startswith("dall-e"):
        payload.update({"size": "1024x1792", "response_format": "b64_json", "quality": "standard"})
    else:
        payload.update({"size": "1024x1536", "quality": quality or "medium"})
    r = requests.post(OPENAI_IMAGES_URL, headers={"Authorization": f"Bearer {api_key.strip()}"},
                      json=payload, timeout=timeout)
    _raise_for(r, "OpenAI")
    data = r.json() or {}
    item = (data.get("data") or [{}])[0]
    b64 = item.get("b64_json")
    if not b64 and item.get("url"):
        rr = requests.get(item["url"], timeout=timeout)
        rr.raise_for_status()
        return _save_vertical(rr.content, out_path)
    if not b64:
        raise ImageError(f"OpenAI 응답에 이미지가 없습니다: {str(data)[:200]}")
    return _save_vertical(base64.b64decode(b64), out_path)


# --------------------------------------------------------------------------- Gemini
def generate_gemini(prompt: str, out_path: Path, api_key: str,
                    model: str = DEFAULT_GEMINI_IMAGE_MODEL, timeout: int = 240) -> str:
    if not api_key.strip():
        raise ImageError("Gemini API 키가 비어 있습니다. 설정 탭에서 입력하세요.")
    model = (model or DEFAULT_GEMINI_IMAGE_MODEL).strip()
    url = GEMINI_IMAGEN_URL.format(model=model, key=api_key.strip())
    payload = {
        "instances": [{"prompt": prompt}],
        "parameters": {"sampleCount": 1, "aspectRatio": "9:16",
                       "personGeneration": "allow_adult"},
    }
    r = requests.post(url, headers={"Content-Type": "application/json"}, json=payload, timeout=timeout)
    _raise_for(r, "Gemini")
    data = r.json() or {}
    preds = data.get("predictions") or []
    if not preds:
        raise ImageError(f"Gemini 응답에 이미지가 없습니다: {str(data)[:200]}")
    b64 = preds[0].get("bytesBase64Encoded") or preds[0].get("image", {}).get("bytesBase64Encoded")
    if not b64:
        raise ImageError("Gemini 응답에서 이미지 데이터를 찾지 못했습니다.")
    return _save_vertical(base64.b64decode(b64), out_path)


# --------------------------------------------------------------------------- 공통
def _sample_paths() -> Dict[str, str]:
    folder = assets_dir() / "samples"
    out = {}
    for k in "abcd":
        p = folder / f"sample_{k}.jpg"
        if p.exists():
            out[k] = str(p)
    if len(out) < 4:
        raise ImageError(f"내장 샘플 이미지가 부족합니다: {folder}")
    return out


def _folder_paths(folder: str) -> Dict[str, str]:
    p = Path(folder).expanduser()
    if not p.exists() or not p.is_dir():
        raise ImageError(f"이미지 폴더를 찾지 못했습니다: {folder}")
    files = sorted([f for f in p.iterdir() if f.suffix.lower() in IMAGE_EXTS], key=lambda f: f.name)
    if not files:
        raise ImageError(f"폴더에 이미지가 없습니다: {folder}")
    out = {}
    for i, k in enumerate("abcd"):
        out[k] = str(files[i % len(files)])
    return out


def prepare_images(ep, cfg, workdir: Path, log=None, cancel_event=None) -> Dict[str, str]:
    """episode 의 image_prompts 로 4장을 준비하고 경로 dict 를 돌려준다."""
    def _log(msg: str) -> None:
        if log:
            log(msg)

    provider = (getattr(cfg, "image_provider", "sample") or "sample").lower()
    if provider == "sample":
        _log("내장 샘플 이미지 4장을 씁니다 (무료).")
        return _sample_paths()
    if provider == "folder":
        try:
            paths = _folder_paths(cfg.image_folder)
        except Exception as e:  # noqa: BLE001
            if not getattr(cfg, "image_fallback", True):
                raise
            _log(f"[주의] {e}")
            _log("대신 내장 샘플 이미지로 계속합니다.")
            return _sample_paths()
        _log(f"폴더의 이미지를 씁니다: {Path(cfg.image_folder).expanduser()}")
        return paths

    prompts = ep.image_prompts or {}
    out_dir = Path(workdir) / "images"
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, str] = {}
    try:
        for i, k in enumerate("abcd"):
            if cancel_event is not None and cancel_event.is_set():
                raise ImageError("사용자가 작업을 중지했습니다.")
            style = (getattr(cfg, "image_style", "") or "").strip() or STYLE_SUFFIX
            if "9:16" not in style:
                style += ", vertical 9:16 composition"
            if "no text" not in style.lower():
                style += ", no text, no watermark"
            prompt = (prompts.get(k) or f"concept: {ep.topic}") + ", " + style
            dest = out_dir / f"{k}.png"
            _log(f"이미지 {i + 1}/4 생성 중 · {k} ...")
            if provider == "openai":
                generate_openai(prompt, dest, cfg.openai_api_key, cfg.image_model,
                                cfg.image_quality)
            elif provider == "gemini":
                model = cfg.image_model if cfg.image_model in (
                    "imagen-4.0-generate-001", "imagen-4.0-fast-generate-001",
                    "imagen-3.0-generate-002") else DEFAULT_GEMINI_IMAGE_MODEL
                generate_gemini(prompt, dest, cfg.gemini_api_key, model)
            else:
                raise ImageError(f"알 수 없는 이미지 제공자: {provider}")
            paths[k] = str(dest)
            time.sleep(1.2)
        _log("이미지 4장 완성.")
        return paths
    except Exception as e:  # noqa: BLE001
        if not getattr(cfg, "image_fallback", True):
            raise
        _log(f"[주의] 이미지 생성 실패: {str(e).splitlines()[0]}")
        _log("대신 내장 샘플 이미지로 계속합니다. (설정에서 끌 수 있습니다)")
        return _sample_paths()


def estimate_image_cost(provider: str, model: str, count: int = 4) -> str:
    provider = (provider or "sample").lower()
    if provider == "sample":
        return "무료"
    if provider == "folder":
        return "무료 (내 PC 사진)"
    if provider == "openai":
        if "dall-e" in (model or ""):
            return f"약 ${0.04 * count:.2f} ~ ${0.08 * count:.2f} (장당 $0.04~$0.08)"
        return f"약 ${0.02 * count:.2f} ~ ${0.06 * count:.2f} (장당 품질별 $0.005~$0.15)"
    if provider == "gemini":
        return f"장당 약 $0.02~$0.04 (요금제에 따라 다름) · {count}장"
    return "알 수 없음"


__all__ = ["prepare_images", "generate_openai", "generate_gemini", "estimate_image_cost",
           "ImageError", "List", "Optional"]
