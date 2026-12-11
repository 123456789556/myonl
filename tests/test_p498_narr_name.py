# -*- coding: utf-8 -*-
"""P498：旁白句不许在对话框左上角画出「null」。

真身：drawDialogue 无条件调 drawNamePlate，而旁白 `say.char` 是 null，
`measureText(null)` 把 null 当字符串量宽度、`fillText(null)` 直接把「null」
写进面板。修法是让名字块高度 nameH 当闸门（旁白时 nameH 为 0）。

这条只锁「旁白不画牌」，不涉及任何素材裁剪或体积。
"""
from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.unit]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _player() -> str:
    with open(os.path.join(ROOT, "web", "myonl-player.js"), encoding="utf-8") as f:
        return f.read()


def test_旁白走nameH闸门而不是直调():
    src = _player()
    assert "if (nameH) drawNamePlate(ctx, vis, say, tx0" in src
    assert "\n       drawNamePlate(ctx, vis, say, tx0" not in src


def test_有名字时仍然画牌():
    src = _player()
    # 选项整板里名字牌也走 say.char 闸门；P505 把横屏的浮层分支并进整板后，
    # 「有名字就画牌」只剩这一处判断，别再退回无脑直调。
    assert "const nameH = say.char ? Math.round(L.nameSize * 0.95) : 0;" in src
    assert "if (say.char) {" in src
    assert "drawChoicesBoard(vis);" in src
