"""P375：手机素材卡不再挂封面胶囊，改到点开的大图动作区。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXT = (ROOT / "editor/editor_assets_ext.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_手机不生成逐卡胶囊():
    assert 'if (document.documentElement.classList.contains("m-shell")) return;' in EXT


def test_大图动作区有设封面():
    assert 'm-sheet-act m-sheet-cover' in EXT
    assert 'acts.insertBefore(btn, acts.firstChild);' in EXT
    assert 'sheetOpenName()' in EXT
    assert 'coverSheetBtn.disabled = on;' in EXT
