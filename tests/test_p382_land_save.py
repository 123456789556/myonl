"""P382：844×390 横屏把状态栏整条藏了，写完一句没有任何保存反馈。
手机状态栏本来就是 fixed 贴底，横屏让它只留一条 22 高的「已保存/行号/检查」，
占在 tabbar 上方，不再给正文加一整行。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EDITOR_CSS = (ROOT / "editor/css/mobile/10-editor.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_横屏状态栏不整条藏():
    assert "@media (max-height: 520px) { .statusbar { display: flex !important; } .m-tabbar { bottom: 0 !important; } }" in EDITOR_CSS
    assert "statusbar { display: none !important; }" not in EDITOR_CSS


def test_横屏状态栏贴tabbar_22高():
    assert ".statusbar { height: 22px !important; font-size: 11px !important; bottom: calc(42px + env(safe-area-inset-bottom)) !important; }" in EDITOR_CSS


def test_竖屏状态栏高度不动():
    assert ".m-tabbar { height: calc(42px + env(safe-area-inset-bottom)) !important; }" in EDITOR_CSS
    assert "textarea#source, .hl-layer { line-height: 24px !important; padding-top: 8px !important; }" in EDITOR_CSS
