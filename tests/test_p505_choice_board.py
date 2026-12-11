# -*- coding: utf-8 -*-
"""P505：横屏选项并进底部整块板。

真身：横屏选项原来是「一团径向暗晕当问句底 + 浮在画面中部的按钮」。
问句在暗晕里居中折断（"一条台词一行。站在左还是右……"折成两行居中），
暗晕在青瓷这种浅底皮肤上就是一块黑斑，比旁边的对话框糙一档。

现在横竖屏都走 drawChoicesBoard：同底、同宽、名字牌 → 问句 → 行列表。

这条只锁绘制分支，不涉及素材或体积。
"""
from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.unit]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _player() -> str:
    with open(os.path.join(ROOT, "web", "myonl-player.js"), encoding="utf-8") as f:
        return f.read()


def _fn_body(src: str, name: str) -> str:
    i = src.index("function " + name + "(vis) {")
    j = src.index("\n  }\n", i)
    return src[i:j]


def test_横屏也走整板():
    body = _fn_body(_player(), "drawChoices")
    assert "drawChoicesBoard(vis);" in body
    # 旧浮层分支的三件套不该再回来：几何、居中压暗、浮按钮
    assert "choiceGeom()" not in body
    assert "createRadialGradient" not in body
    assert "0.052" not in body


def test_整板自己画名字牌():
    src = _player()
    body = _fn_body(src, "drawChoicesBoard")
    assert "if (say.char) {" in body
    assert "drawNamePlate(ctx, vis, say, x + padX" in body

def test_手机横屏收窄():
    body = _fn_body(_player(), "drawChoicesBoard")
    # 判据必须用物理 CSS 高：L.viewH 是逻辑值（短边恒 1080），拿它比 520 永远不成立
    assert "const narrow = L.landscape && cssH < 520;" in body
    assert "Math.round(L.viewW * 0.62)" in body
    assert "L.viewH * (L.scale || 1)" in body
