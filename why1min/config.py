"""Why1Min Studio 설정 보관.

설정은 한 파일(`config.json`)에 모은다.
  - 기본 위치: %APPDATA%\\Why1MinStudio\\config.json  (Windows)
  - 프로그램 폴더에 `portable.txt` 를 두면 프로그램 폴더의 config.json 을 쓴다.
  - 환경변수 WHY1MIN_STUDIO_HOME 으로 위치를 바꿀 수 있다.
API 키는 화면에 `sk-....abcd` 처럼 가려서 보여 주고, 파일 권한은 소유자만(0600)으로 맞춘다.
"""
from __future__ import annotations

import json
import os
import stat
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

APP_NAME = "Why1Min Studio"
APP_NAME_KO = "왜 그런지 1분 스튜디오"
VERSION = "1.3.1"

W, H, FPS = 1080, 1920, 30
LOUDNESS_LUFS = -14.0
TRUE_PEAK_DB = -1.5

# ---------------------------------------------------------------- 제공자
LLM_PROVIDERS: Dict[str, str] = {
    "demo": "데모 대본 (키 없이 내장 예시) · 무료",
    "openai": "OpenAI GPT · 유료(아주 저렴)",
    "gemini": "Google Gemini · 무료 한도 있음",
}
LLM_MODELS: Dict[str, List[str]] = {
    "demo": ["demo-writer"],
    "openai": ["gpt-4o-mini", "gpt-4.1-mini", "gpt-4o"],
    # 2026-12: gemini-2.5-flash 는 신규 사용자에게 404
    #   ("This model models/gemini-2.5-flash is no longer available to new users")
    #   가 돌아온다. 그래서 gemini-3.5-flash-lite 를 기본 1순위로 둔다.
    "gemini": ["gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro"],
}

# 신규 Gemini 키에서 더 이상 쓸 수 없게 된 모델. config.json 에 남아 있으면
# 불러올 때 1순위 모델(gemini-3.5-flash-lite)로 옮긴다.
GEMINI_RETIRED_MODELS: set = {"gemini-2.5-flash"}


def default_llm_model(provider: str) -> str:
    """제공자별 기본(1순위) 대본 모델."""
    models = LLM_MODELS.get((provider or "").strip().lower()) or ["demo-writer"]
    return models[0]


def migrate_gemini_model(provider: str, model: str) -> str:
    """예전 config.json 의 은퇴한 Gemini 모델을 현재 기본 모델로 바꾼다."""
    p = (provider or "").strip().lower()
    m = (model or "").strip()
    if p == "gemini" and m and m in GEMINI_RETIRED_MODELS:
        return default_llm_model("gemini")
    return model

IMAGE_PROVIDERS: Dict[str, str] = {
    "sample": "내장 샘플 이미지 4장 (무료 · 키 불필요)",
    "folder": "내 PC 폴더의 이미지 사용 (무료)",
    "openai": "OpenAI 이미지 생성 (gpt-image-1 / dall-e-3)",
    "gemini": "Google Gemini Imagen",
}
IMAGE_MODELS: Dict[str, List[str]] = {
    "sample": ["sample"],
    "folder": ["folder"],
    "openai": ["gpt-image-1", "dall-e-3"],
    "gemini": ["imagen-4.0-generate-001", "imagen-4.0-fast-generate-001", "imagen-3.0-generate-002"],
}

EDGE_VOICES: List[Tuple[str, str]] = [
    ("ko-KR-HyunsuMultilingualNeural", "현수 · 남성, 차분하고 낮은 톤 (1·2편과 동일)"),
    ("ko-KR-InJoonNeural", "인준 · 남성, 또렷한 톤"),
    ("ko-KR-HyunsuNeural", "현수 · 남성, 기본 톤"),
    ("ko-KR-SunHiNeural", "선히 · 여성, 밝은 톤"),
    ("ko-KR-JiMinNeural", "지민 · 여성, 설명형 톤"),
]

KEY_LINKS: List[Tuple[str, str]] = [
    ("OpenAI API 키", "https://platform.openai.com/api-keys"),
    ("Google Gemini API 키", "https://aistudio.google.com/apikey"),
]

# 편당 대략 비용 (2026-12 공개 가격 기준, 실제 청구는 각 서비스 요금 페이지 기준)
COST_TABLE: List[Tuple[str, str]] = [
    ("대본 · Gemini 3.5 Flash Lite", "무료 한도 안에서 대체로 $0"),
    ("대본 · OpenAI gpt-4o-mini", "약 $0.01 미만"),
    ("이미지 4장 · gpt-image-1 (medium)", "약 $0.16 ~ $0.24 (장당 $0.04~$0.06)"),
    ("이미지 4장 · dall-e-3", "약 $0.16 ~ $0.32 (장당 $0.04~$0.08)"),
    ("이미지 4장 · Gemini Imagen", "장당 약 $0.02~$0.04 (요금제에 따라 다름)"),
    ("음성 · Edge TTS", "무료 (인터넷 필요)"),
    ("렌더 · 내 PC", "무료"),
]

DEFAULTS = {
    "brand": "왜 그런지 1분",
    "voice": "ko-KR-HyunsuMultilingualNeural",
    "rate": 22,
    "pitch_hz": -3,
}


def is_frozen() -> bool:
    """PyInstaller 로 묶은 exe 안에서 실행 중인가."""
    return bool(getattr(sys, "frozen", False)) or hasattr(sys, "_MEIPASS")


def app_dir() -> Path:
    """읽기 전용 자원(assets, config.example.json)이 있는 폴더.

    PyInstaller onefile 로 만든 exe 는 실행할 때마다 임시 폴더에 풀리므로
    그 경로(sys._MEIPASS)를 돌려준다. 소스로 실행할 때는 이 파일 기준 app 폴더.
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


def exe_dir() -> Path:
    """exe(또는 소스)가 놓인 폴더. portable.txt 와 결과 저장 위치 판단에 쓴다."""
    if is_frozen():
        try:
            return Path(sys.executable).resolve().parent
        except Exception:  # noqa: BLE001
            pass
    return Path(__file__).resolve().parent.parent


def assets_dir() -> Path:
    return app_dir() / "assets"


def config_dir() -> Path:
    env = os.environ.get("WHY1MIN_STUDIO_HOME")
    if env:
        return Path(env).expanduser()
    root = exe_dir()
    if (root / "portable.txt").exists():
        return root
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home())
        return Path(base) / "Why1MinStudio"
    return Path.home() / ".why1min_studio"


def error_log_path() -> Path:
    """치명적 오류를 남기는 로그. 화면이 뜨지 않을 때 사용자가 보낼 수 있게 한다."""
    return config_dir() / "error.log"


def config_path() -> Path:
    return config_dir() / "config.json"


def mask_key(key: str) -> str:
    key = (key or "").strip()
    if not key:
        return "(없음)"
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}{'*' * max(4, min(12, len(key) - 8))}{key[-4:]}"


@dataclass
class AppConfig:
    # ---- 대본 ----
    llm_provider: str = "demo"
    llm_model: str = "demo-writer"
    openai_api_key: str = ""
    gemini_api_key: str = ""
    script_temp: float = 0.85

    # ---- 이미지 ----
    image_provider: str = "sample"
    image_model: str = "gpt-image-1"
    image_quality: str = "medium"       # gpt-image-1: low / medium / high
    image_folder: str = ""
    image_fallback: bool = True          # API 실패 시 샘플 이미지로 계속
    image_style: str = (
        "cinematic documentary still, moody low-key lighting, deep shadows, "
        "muted teal and amber palette, photorealistic, high detail"
    )

    # ---- 음성 ----
    voice: str = DEFAULTS["voice"]
    rate: int = 22                       # % (1·2편과 동일: +22%)
    pitch_hz: int = -3                   # Hz
    voice_volume: int = 0

    # ---- 화면 ----
    brand: str = DEFAULTS["brand"]
    show_brand: bool = True
    subtitle_size: int = 66
    subtitle_y: int = 1288
    sfx_enabled: bool = True
    bgm_enabled: bool = True
    bgm_gain: str = "normal"            # soft / normal / clear (약하게 / 보통 / 선명하게)
    bgm_file: str = ""                  # 빈 값이면 내장 BGM (assets/bed_mystery.mp3)
    cta_enabled: bool = True            # 마지막에 '구독 · 좋아요' 부탁 (기본 켜짐)

    # ---- 저장 ----
    output_dir: str = ""
    keep_temp: bool = True
    last_episode: str = ""
    recent_outputs: List[str] = field(default_factory=list)

    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "AppConfig":
        data = data or {}
        names = {f.name for f in fields(cls)}
        clean = {}
        for k, v in data.items():
            if k in names and v is not None:
                clean[k] = v
        # v1.3.1: 기존 config.json 에 남은 gemini-2.5-flash 를 그대로 두면
        # 404("no longer available to new users") 로 막힌다. 불러올 때 옮긴다.
        if "llm_model" in clean:
            clean["llm_model"] = migrate_gemini_model(
                clean.get("llm_provider", ""), clean["llm_model"])
        return cls(**clean)

    def save(self, path: Optional[str] = None) -> str:
        target = Path(path) if path else config_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)
        try:
            os.chmod(target, stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass
        return str(target)

    @classmethod
    def load(cls, path: Optional[str] = None) -> "AppConfig":
        target = Path(path) if path else config_path()
        if not target.exists():
            return cls()
        try:
            raw = json.loads(target.read_text(encoding="utf-8-sig"))
        except Exception:
            return cls()
        return cls.from_dict(raw)

    # ---- 편의 ----
    def llm_key(self) -> str:
        p = (self.llm_provider or "demo").lower()
        if p == "openai":
            return self.openai_api_key.strip()
        if p == "gemini":
            return self.gemini_api_key.strip()
        return ""

    def image_key(self) -> str:
        p = (self.image_provider or "sample").lower()
        if p == "openai":
            return self.openai_api_key.strip()
        if p == "gemini":
            return self.gemini_api_key.strip()
        return ""

    @property
    def model_name(self) -> str:
        """지금 대본 제공자에 맞는 모델 이름(비었거나 어긋나면 제공자 기본값)."""
        p = (self.llm_provider or "demo").strip().lower()
        m = self.llm_model.strip()
        if p == "gemini" and not m.startswith("gemini"):
            return default_llm_model("gemini")
        if p == "openai" and not m.startswith(("gpt", "o1", "o3", "o4")):
            return default_llm_model("openai")
        if m:
            return m
        return default_llm_model(p)

    def resolved_output_dir(self) -> Path:
        if self.output_dir.strip():
            return Path(self.output_dir).expanduser()
        home = Path.home()
        for name in ("Videos", "비디오"):
            cand = home / name
            if cand.exists():
                return cand / "Why1Min"
        return home / "Why1Min"

    def resolved_bgm_file(self) -> str:
        """사용자가 고른 BGM 파일 경로(없으면 빈 문자열 = 내장 BGM)."""
        p = (self.bgm_file or "").strip()
        return p if p else ""

    def remember_output(self, path: str) -> None:
        items = [p for p in self.recent_outputs if p != path]
        items.insert(0, path)
        self.recent_outputs = items[:12]


def key_status(cfg: AppConfig) -> List[Tuple[str, bool]]:
    return [
        ("OpenAI", bool(cfg.openai_api_key.strip())),
        ("Gemini", bool(cfg.gemini_api_key.strip())),
        ("ffmpeg", True),
    ]
