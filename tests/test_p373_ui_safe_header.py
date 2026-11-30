"""P373：设置 / UI 设计页页头把安全带算进高度，别把 44px 返回键切一半。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCENE = (ROOT / "editor/css/mobile/40-scene.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_页头高度含安全带():
    assert "height: calc(56px + var(--safe-pad-top)) !important;" in SCENE
    assert "min-height: calc(56px + var(--safe-pad-top)) !important;" in SCENE
