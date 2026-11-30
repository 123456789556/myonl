"""P374：空工程卡不再拿品牌 icon 当封面，也不再用首字装身份。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOME = (ROOT / "editor/mobile/editor_home.js").read_text(encoding="utf-8")
HOME_CSS = (ROOT / "editor/mobile/home.css").read_text(encoding="utf-8")
OFFLINE = (ROOT / "editor/gal_offline.js").read_text(encoding="utf-8")
SHARE = (ROOT / "engine/asset_share.py").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_空工程卡不装首字():
    assert 'data-empty="' in HOME and 'p.assets === 0' in HOME
    assert 'card.getAttribute("data-empty") === "1" ? "▢"' in OFFLINE
    assert '.m-home-card[data-empty="1"] .m-card-thumb:empty::before' in HOME_CSS
    assert 'if auto == "icon":' in SHARE
