"""P379：素材搜索的清除键只有 24×24，补到 44 命中区（视觉不动）。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCENE = (ROOT / "editor/css/mobile/40-scene.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_搜索清除键命中区到44():
    assert "#assetCollapse, #assetSearchClear, #cpClose" in SCENE
