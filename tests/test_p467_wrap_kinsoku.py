"""P467：折行避头尾 + 章节卡不该压着台词。

复刻时实拍到的两个问题：

1. 手机端 `@chapter` 播放期间，上一句台词还画在卡片下面（桌面端是提前返回、
   根本不画对话框）。两端行为不一致，玩家看到的是"黑场 + 标题 + 一行旧台词"。
2. 折行是纯字符级，"……" 会被挤到下一行开头，屏幕上出现过一整行只有一个「…」。

前者修在 `web/myonl-player.js` 的绘制顺序，后者两端各加一套避头尾规则。
"""
from __future__ import annotations

import os

import pytest

from engine.render_utils import NO_LINE_END, NO_LINE_START, _wrap_text

pytestmark = [pytest.mark.unit]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAYER = os.path.join(ROOT, "web", "myonl-player.js")


def _mono(s):
    return len(s) * 10


def test_句末省略号不会被挤到下一行开头():
    lines = _wrap_text("他说完就走了……", None, 40, measure=_mono)
    for line in lines[1:]:
        assert not line.startswith("…"), lines


def test_句号不落在行首():
    lines = _wrap_text("一二三四五。", None, 40, measure=_mono)
    assert not lines[1].startswith("。") if len(lines) > 1 else True


def test_左引号不留在行尾():
    lines = _wrap_text("他说「好", None, 30, measure=_mono)
    for line in lines[:-1]:
        assert not line.endswith("「"), lines


def test_窄到只剩一个标点也不死循环():
    lines = _wrap_text("……", None, 10, measure=_mono)
    assert lines and "".join(lines) == "……"


def test_避头尾字集本身不空():
    assert "…" in NO_LINE_START and "。" in NO_LINE_START
    assert "「" in NO_LINE_END


def test_网页端章节卡期间不画台词():
    with open(PLAYER, encoding="utf-8") as f:
        src = f.read()
    idx = src.index("drawChapter();")
    seg = src[idx:idx + 700]
    assert "if (!state.chapter)" in seg, "章节卡还在播时不跳过台词，桌面网页两端又不一致了"
    assert seg.index("if (!state.chapter)") < seg.index("drawDialogue(vis)")


def test_两端避头尾字集一致():
    with open(PLAYER, encoding="utf-8") as f:
        src = f.read()
    assert "NO_LINE_START" in src and "NO_LINE_END" in src
    assert "，。、；：？！…" in src