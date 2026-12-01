# -*- coding: utf-8 -*-
"""P393：横屏二级页（外观分组页）返回钮被页头切掉 1.5px。
P395b 把横屏页头整条从版面拿掉，只留左上 44×44 返回钮浮着；预览从 142×308 放大到 171×370。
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
    assert "flex: 0 0 171px; min-width: 171px; width: 171px !important;" in CSS
    assert "flex: 0 1 360px; max-width: 360px !important;" in CSS
    assert "width: 171px !important; height: auto !important;" in CSS
    assert ".uid-preview-stage.uid-stage-landscape canvas { width: 100% !important; height: auto !important; }" in CSS
    assert ".m-subpage .m-subhead .m-back { width: 44px; height: 44px; }" in CSS


def test_手机二级页的数字点开能直接填():
    assert "function makeValuesEditable(body)" in MOBILE_JS
    assert 'val.setAttribute("contenteditable", "true")' in MOBILE_JS
    assert 'range.dispatchEvent(new Event("input", {bubbles: true}))' in MOBILE_JS
