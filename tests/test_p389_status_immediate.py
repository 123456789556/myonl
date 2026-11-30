# -*- coding: utf-8 -*-
"""P389：检查结果回来时，状态栏不能先写 29 条再等 700ms 改成 30 指令。

场景页的 setStatus 会把「检查无误 · 29 条」（parser 的 op 数）直接写进 #status；
手机口径要按源码 @ 行数显示 30 指令，但 fixStatus 只在 700ms 的 tick 里跑，
中间这段时间同一个状态栏前后两个数。改法：盯 #status，变一次就立刻换算。
观察者并进 tick 那一行，ui_polish.js 行数不涨。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "editor" / "mobile" / "ui_polish.js").read_text(encoding="utf-8")


def test_status一变就换算():
    assert "new MutationObserver(fixStatus).observe(st, { childList: true, characterData: true, subtree: true })" in JS
    # 在 tick 里挂上，不是等下一轮 700ms
    assert "fixStatus(); (function () { var st = $(\"status\");" in JS


def test_只挂一次():
    assert "st.__mSbWatch" in JS
    assert "if (!st || st.__mSbWatch || !window.MutationObserver) return;" in JS
    assert "st.__mSbWatch = 1;" in JS
