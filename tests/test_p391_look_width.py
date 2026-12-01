# -*- coding: utf-8 -*-
"""P391/P392：横屏外观页的「文件柜」行宽 399，右边还压着 98 宽预览。

700×390 第二列的箭头被预览盖住；844×390 两列 399 太宽，字和箭头隔一大片。
P391：横屏一律给预览留 112px；800 宽以上换 3 列。
P392：列表与预览之间从 58px 收到 26px（118px 预留），800+ 改成 200px 一格自动铺，
       844 仍是 3 列，1024×500 自动 4 列，行宽不再回到 287。
不碰 390×844（推拉手机宽度走不到这条）。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")


def test_横屏给预览留位():
    assert ".m-grouplist { max-width: calc(100% - 118px); }" in CSS
    assert "calc(100% - 112px)" not in CSS
    assert "@media (min-width:800px)" in CSS


def test_八百以上列数自动铺():
    assert "grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); column-gap: 12px;" in CSS
    assert ".m-gr-val { max-width: 56%; }" in CSS
