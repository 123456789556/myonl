"""P384：P382 把 22 高状态栏重新露出后，横屏场景页仍按 tabbar 的 54 收底。
844×390 实测场景页 bottom=336，状态栏 top=326 —— 最后 10px 永远压在状态栏下面，
列表/表单滚到底也看不见。这里把场景页收到状态栏上沿：38 顶 + 42 tab + 22 状态 = 102。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPORT_CSS = (ROOT / "editor/css/mobile/30-export.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_横屏场景页让出状态栏高度():
    assert "height: calc(100vh - 102px) !important" in EXPORT_CSS
    assert "height: calc(var(--m-vvh, 100dvh) - 102px) !important" in EXPORT_CSS
    # 只在矮横屏生效；平板竖屏的状态栏是 26 高，不能被这条 22 高的账误伤
    block = EXPORT_CSS[EXPORT_CSS.index("/* P384") :]
    assert "@media (max-height: 520px)" in block.split("\n")[1]


def test_状态栏三层账对得上():
    editor = (ROOT / "editor/css/mobile/10-editor.css").read_text(encoding="utf-8")
    assert "height: 22px !important;" in editor
    assert "bottom: calc(42px + env(safe-area-inset-bottom)) !important;" in editor
    # 38 + 42 + 22 = 102
    assert 38 + 42 + 22 == 102
