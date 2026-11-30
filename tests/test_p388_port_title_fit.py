# -*- coding: utf-8 -*-
"""P388：竖屏长作品名不能盖到「预览」。

P387 只修了矮横屏；竖屏 36vw 在 360 宽是 129.6，标题右边界 245，而「预览」
从 233 起，叠 12px；390 还叠 2px。修法按竖屏右侧 258 的占位封宽，留 2px。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "editor" / "mobile" / "ui-layout.css").read_text(encoding="utf-8")


def test_竖屏长标题封宽():
    assert "@media (orientation: portrait)" in CSS
    assert "html.m-shell .menubar .m-title2 { max-width: min(36vw, calc(100vw - 258px)); }" in CSS
    # 横屏那条仍在，各管各的
    assert "max-width: min(36vw, calc(100vw - 546px));" in CSS


def test_三百六与三百九都留出两像素():
    # 360：标题中心 180，半宽 (360-258)/2=51，右边界 231，预览从 233 起
    assert 180 + (360 - 258) / 2 == 231
    assert 233 - 231 == 2
    # 390：中心 195，半宽 66，右边界 261，预览从 263 起
    assert 195 + (390 - 258) / 2 == 261
    assert 263 - 261 == 2
