"""P381：844×390 预览整页只盖到 x=60，左侧露出源码页页头和行号的残影；整页层应从 0 起。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIX = (ROOT / "editor/ui-fix.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_横屏预览整页盖住左侧残影():
    assert "left: 0 !important; right: 0 !important; top: 0 !important; bottom: 0 !important;" in FIX
    assert "padding: var(--safe-top, 0px) var(--safe-right, 0px) 0 var(--safe-left, 0px) !important;" in FIX
