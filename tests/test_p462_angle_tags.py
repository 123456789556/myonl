# -*- coding: utf-8 -*-
"""P462：富文本认尖括号写法。

移植 Unity/HTML 系剧本时台词里是 `<b>…</b>`，引擎原来只认 `{b}…{/b}`，
标签被原样画到屏幕上。本组测试固定住「两种写法等价」这条契约。
"""
from __future__ import annotations

import pytest

from engine import richtext

pytestmark = [pytest.mark.unit]


def test_angle_bold_stripped():
    assert richtext.strip("<b>供电已恢复</b>") == "供电已恢复"


def test_angle_bold_segment_style():
    segs = richtext.parse("<b>粗</b>细")
    assert segs[0][0] == "粗" and segs[0][1][0] is True
    assert segs[1][0] == "细" and segs[1][1][0] is False


def test_angle_and_brace_mixed():
    segs = richtext.parse("{b}甲</b><b>乙{/b}")
    # 未闭合的花括号开标签在句尾自动闭合；尖括号闭标签单独出现时按原文显示
    assert "".join(t for t, _ in segs).replace("</b>", "") == "甲乙"


def test_angle_italic():
    segs = richtext.parse("<i>斜</i>")
    assert segs[0][1][1] is True


def test_angle_color_and_size():
    segs = richtext.parse('<color=#ff6666>红</color><size=40>大</size>')
    assert segs[0][1][2] == "#ff6666"
    assert segs[1][1][3] == 40


def test_angle_size_out_of_range_is_literal():
    # size 越界按原文显示，不吞字（与花括号口径一致）
    assert richtext.strip("<size=200>大</size>") == "<size=200>大</size>"


def test_unknown_angle_tag_stays_literal():
    # 不认识的标签原样保留，避免把正文里的比较符号吃掉
    assert richtext.strip("1 < 2 且 a<b") == "1 < 2 且 a<b"
    assert richtext.strip("<span>文字</span>") == "<span>文字</span>"


def test_visible_prefix_angle_counts_visible_only():
    assert richtext.visible_prefix("<b>供电已恢复</b>", 2) == "<b>供电"


def test_visible_prefix_angle_keeps_tag_intact():
    # 「前缀」2 字 + 「粗体」2 字 = 4 个可视字，标签不计数但要完整带上
    out = richtext.visible_prefix("前缀<b>粗体</b>后缀", 4)
    assert out == "前缀<b>粗体"
    assert richtext.strip(out) == "前缀粗体"


@pytest.mark.parametrize("text", [
    "<b>甲</b>乙",
    "{b}甲{/b}乙",
    "<b>{i}甲{/i}</b>乙",
])
def test_strip_matches_plain(text):
    assert richtext.strip(text) == "甲乙"


def test_nested_angle_bold_italic():
    segs = richtext.parse("<b>甲<i>乙</i>丙</b>")
    styles = [(t, s[0], s[1]) for t, s in segs]
    assert styles == [("甲", True, False), ("乙", True, True), ("丙", True, False)]