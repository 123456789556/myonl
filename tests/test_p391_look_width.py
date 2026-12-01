# -*- coding: utf-8 -*-
"""P391/P392/P407b：横屏外观页的分组列表与预览抢宽度。

P391：横屏一律给预览留 112px；800 宽以上换 3 列。
P392：列表与预览之间从 58px 收到 26px（118px 预留），800+ 改成 200px 一格自动铺。
P407b：用户嫌 3 列裸文本不整洁，改成 2 列 × 5 行纸卡；预览宽度改成可拖的
       var(--m-pv-w, 180px)，列表跟着预览实时收放，不再写死 118px。
不碰 390×844（竖屏走不到这条）。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")


def test_横屏给预览留位():
    assert ".m-grouplist { max-width: calc(100% - var(--m-pv-w, 180px) - 10px); }" in CSS
    assert "calc(100% - 118px)" not in CSS
    assert "@media (min-width:800px)" in CSS


def test_八百以上列数自动铺():
    assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in CSS
    assert "flex: 1 1 auto; max-width: none;" in CSS
    assert "text-align: left;" in CSS
