"""P490：手机端正文左右留白不对称——量出来的数、改后的算式、源码契约。

用户看到的现象是「字在面板里偏向右边、右边贴着边」。量出来的真因不是折行宽度
（390×844 上 textW=892 逻辑 = 322 CSS，一行 20 字上下，正常），而是左缘多加了
一个 padX：textLeft() 已经把正文带在面板里居中，再加一次就成了左 112 / 右 0。
"""
from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

PLAYER = Path(__file__).resolve().parents[1] / "web" / "myonl-player.js"


def _gaps(panel_x: int, panel_w: int, pad_x: int) -> tuple[int, int]:
    """按引擎现在的口径算左右留白：正文带宽 = panel_w - 2*padX，左缘居中。"""
    text_w = panel_w - pad_x * 2
    left = (panel_x + (panel_w - text_w) / 2) - panel_x
    right = (panel_x + panel_w) - (panel_x + (panel_w - text_w) / 2 + text_w)
    return int(left), int(right)


def test_手机_390x844_的左右留白相等():
    # 实测值：panelX=38、panelW=1004、padX=56（textW 892）
    left, right = _gaps(38, 1004, 56)
    assert (left, right) == (56, 56)


def test_旧算法确实会偏右():
    """留一条记录：多减一个 padX 时，左 112、右 0，这就是用户看到的样子。"""
    panel_x, panel_w, pad_x = 38, 1004, 56
    text_w = panel_w - pad_x * 2
    left = (panel_x + (panel_w - text_w) / 2 + pad_x) - panel_x
    right = (panel_x + panel_w) - (panel_x + (panel_w - text_w) / 2 + pad_x + text_w)
    assert (int(left), int(right)) == (112, 0)


def test_播放器左缘只加一次_padX():
    src = PLAYER.read_text(encoding="utf-8")
    assert "? rect.x + padX : textLeft(rect);" in src
    assert "textLeft(rect) + padX" not in src