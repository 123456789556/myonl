# -*- coding: utf-8 -*-
"""P391：横屏外观页的「文件柜」行宽 399，右边还压着 98 宽预览。

700×390 第二列的箭头被预览盖住；844×390 两列 399 太宽，字和箭头隔一大片。
改法：横屏一律给预览留 112px；800 宽以上换 3 列并给预览留 150px。
不碰 390×844（推拉手机宽度走不到这条）。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")


def test_横屏给预览留位():
    assert ".m-grouplist { max-width: calc(100% - 112px); }" in CSS
    assert "@media (min-width:800px)" in CSS
    assert "max-width: calc(100% - 150px);" in CSS


def test_八百以上换三列():
    assert "grid-template-columns: repeat(3, minmax(0, 1fr)); column-gap: 12px;" in CSS
    assert ".m-gr-val { max-width: 56%; }" in CSS
