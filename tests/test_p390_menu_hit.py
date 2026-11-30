# -*- coding: utf-8 -*-
"""P390：横屏 844 的「☰ 菜单」只有 36×38，左右各 3px 点到的是空 menubar。

P386 保留「预览」文字后，菜单仍是 icon-only；40-scene 那组 44px 透明热区
原来只盖住 #mHomeBack / #mTopPreview / .scn-more，漏了 .menu-item。
本测试只钉契约：.menu-item 必须进那两条 :is() 列表；行数不涨。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "editor" / "css" / "mobile" / "40-scene.css").read_text(encoding="utf-8")


def test_菜单进热区列表():
    assert "html.m-shell :is(#mHomeBack, #mTopPreview, .menubar .scn-more, .menubar .menu-item," in CSS
    assert "html.m-shell :is(#mHomeBack, #mStageBtn, #mTopPreview, .menubar .scn-more, .menubar .menu-item," in CSS


def test_热区仍是44且不新增行数():
    assert "width: max(44px, 100%); height: max(44px, 100%);" in CSS
    assert CSS.count(".menubar .menu-item") == 2
