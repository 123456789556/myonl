# -*- coding: utf-8 -*-
"""P393：横屏二级页（外观分组页）返回钮被页头切掉 1.5px。
P395 改概念后，底部不再给状态栏让位——副页整层隐藏状态栏，把高度让给大预览；
底部只留 24（竖屏）/14（横屏）呼吸。页头 45 的修复保留。

真人点按实测：844×390 下 `.m-back` 是 44×44，但 `.m-subhead` 只有 42 高，
按钮 y=-1.5，顶部在屏幕外；Playwright 的 click 直接判“outside of viewport”。
竖屏 390×844 的 50 高页头不走页头这条。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")
MOBILE_JS = (ROOT / "editor" / "mobile" / "editor_mobile.js").read_text(encoding="utf-8")


def test_横屏二级页头装得下四十四返回钮():
    assert ".m-subhead { height: 45px; }" in CSS
    assert ".m-subhead { height: 42px; }" not in CSS


def test_二级页把状态栏让给大预览():
    assert "body.m-sub-open .statusbar { display: none !important; }" in CSS
    assert "padding: 14px 14px calc(24px + env(safe-area-inset-bottom));" in CSS
    assert "padding: 10px 14px calc(14px + env(safe-area-inset-bottom));" in CSS


def test_横屏二级页大预览在左胶囊在右():
    assert "flex: 0 0 150px; min-width: 150px; width: 150px !important;" in CSS
    assert "flex: 0 1 360px; max-width: 360px !important;" in CSS
    assert "width: 142px !important; height: 308px !important;" in CSS


def test_手机二级页的数字点开能直接填():
    assert "function makeValuesEditable(body)" in MOBILE_JS
    assert 'val.setAttribute("contenteditable", "true")' in MOBILE_JS
    assert 'range.dispatchEvent(new Event("input", {bubbles: true}))' in MOBILE_JS
