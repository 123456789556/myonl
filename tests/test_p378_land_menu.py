"""P378：横屏素材动作表改成两列，5/6 行动作都在一屏内，不靠盲滑。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = (ROOT / "editor/mobile/ui-layout.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_横屏动作表两列且抬高上限():
    assert "@media (orientation: landscape) and (max-height: 520px)" in LAYOUT
    assert "grid-template-columns: 1fr 1fr" in LAYOUT
    assert "max-height: calc(100dvh - 48px)" in LAYOUT
    assert "grid-column: 1 / -1" in LAYOUT
