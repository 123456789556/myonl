"""P386：横屏顶栏「预览」不再只剩 ▶。

P202 为了省宽度，横屏把「预览」压成一个三角。844×390 实测顶栏到「列表 / ⋯」之间还有 100px
空档，三角反而被读成播放键；P386 起横屏也保留文字。
P501 起顶栏干脆不再建这颗钮（预览是底栏固定的一格），CSS 明确把它撤掉。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = (ROOT / "editor/mobile/ui_layout.js").read_text(encoding="utf-8")
POLISH = (ROOT / "editor/mobile/ui_polish.js").read_text(encoding="utf-8")
UILAY = (ROOT / "editor/mobile/ui-layout.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_横屏不再把预览压成三角():
    assert 'iconify(document.getElementById("mTopPreview")' not in LAYOUT
    # 菜单仍然按 P202 压成 ☰，省宽度那条没被一起删
    assert 'iconify(document.querySelector(\'.menubar .menu-item[data-menu="file"]\'), w, "菜单", "☰", "菜单");' in LAYOUT


def test_顶栏不再建预览钮_预览留在底栏():
    assert 'pvb.id = "mTopPreview"' not in POLISH
    assert "html.m-shell #mTopPreview { display: none !important; }" in UILAY
