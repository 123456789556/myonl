"""P380：844×390 外观页的缩略手机宽 170 被塞进 98 宽浮窗，右半截出屏；改成随浮窗宽度收缩。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOME = (ROOT / "editor/css/mobile/20-home.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_横屏外观缩略手机不出屏():
    assert "width: 100% !important; box-sizing: border-box; margin: 0 0 6px !important;" in HOME
    assert "width: 88px !important; height: 190px !important;" in HOME
