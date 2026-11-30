"""P386：横屏顶栏「预览」不再只剩 ▶。

P202 为了省宽度，横屏把「预览」压成一个三角。844×390 实测顶栏到「列表 / ⋯」之间还有 100px
空档，三角反而被读成播放键；P386 起横屏也保留文字。
- 844：预览 45×38，与流程/列表组间隔 106px，标题不撞；
- 700：预览 45×38，与组间隔 34px，仍不撞；
- 390×844：仍是 57×38 的文字，未改。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = (ROOT / "editor/mobile/ui_layout.js").read_text(encoding="utf-8")
POLISH = (ROOT / "editor/mobile/ui_polish.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_横屏不再把预览压成三角():
    assert 'iconify(document.getElementById("mTopPreview")' not in LAYOUT
    # 菜单仍然按 P202 压成 ☰，省宽度那条没被一起删
    assert 'iconify(document.querySelector(\'.menubar .menu-item[data-menu="file"]\'), w, "菜单", "☰", "菜单");' in LAYOUT


def test_预览按钮本身仍以文字创建():
    assert 'pvb.textContent = "预览";' in POLISH
    assert 'pvb.id = "mTopPreview"' in POLISH
