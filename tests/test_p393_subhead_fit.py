# -*- coding: utf-8 -*-
"""P393：横屏二级页（外观分组页）返回钮被页头切掉 1.5px，最后一项被状态栏盖住。

真人点按实测：844×390 下 `.m-back` 是 44×44，但 `.m-subhead` 只有 42 高，
按钮 y=-1.5，顶部在屏幕外；Playwright 的 click 直接判“outside of viewport”。
底部同理：390×844 副页滚到最大，最后一张卡底边 804，状态栏从 766 开始，38px 永远看不见；
844×390 状态栏从 326 开始，最后一张卡底边 370，44px 被盖。
改法：横屏页头从 42 抬到 45，44 的返回钮正好落在 y=0；
      竖屏副页底部留 80、横屏留 66（都叠 safe-area），最后一项能滚到状态栏上面；
      横屏副页预览从 fixed 右上角改回 flex 行内 120 宽，和 470 宽表单一起居中；
      滑杆右侧的数字从只读改成可点入，回车/失焦按 min/max/step 夹一次再回灌滑杆。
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


def test_二级页底部给状态栏留出空间():
    assert "padding: 14px 14px calc(80px + env(safe-area-inset-bottom));" in CSS
    assert "padding: 10px 14px calc(66px + env(safe-area-inset-bottom));" in CSS


def test_横屏二级页预览站在表单旁边而不是浮在右上角():
    assert "position: static !important; flex: 0 1 120px; min-width: 98px;" in CSS
    assert ".m-subbody .uid-preview-stage canvas { width: 100% !important; height: auto !important; }" in CSS


def test_手机二级页的数字点开能直接填():
    assert "function makeValuesEditable(body)" in MOBILE_JS
    assert 'val.setAttribute("contenteditable", "true")' in MOBILE_JS
    assert 'range.dispatchEvent(new Event("input", {bubbles: true}))' in MOBILE_JS
