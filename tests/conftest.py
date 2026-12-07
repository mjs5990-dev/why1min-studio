import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from why1min.config import AppConfig  # noqa: E402
from why1min import script_engine  # noqa: E402


@pytest.fixture()
def cfg(tmp_path):
    c = AppConfig()
    c.output_dir = str(tmp_path / "out")
    c.image_provider = "sample"
    c.llm_provider = "demo"
    return c


@pytest.fixture()
def demo_ep():
    return script_engine.demo_episode("비 오는 날 유독 졸린 이유")
