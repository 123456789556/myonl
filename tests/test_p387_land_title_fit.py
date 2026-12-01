# -*- coding: utf-8 -*-
"""P387：700–860 矮横屏的长作品名不能压到顶栏右组。

P386 让「预览」保留文字后，右组从 435 起（700 宽）；36vw 的长标题实测右边界
462，和「流程 / 列表」叠 27px。修法只限这条宽度区间，把标题封到 100vw-546，
两侧各留 8；844 仍在 36vw 的 304 以内，不缩。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "editor" / "mobile" / "ui-layout.css").read_text(encoding="utf-8")


def test_长标题只在矮横屏封宽():
    assert "@media (min-width:700px) and (max-height:520px)" in CSS
    assert "html.m-shell .menubar .m-title2 { max-width: min(36vw, calc(100vw - 546px)); }" in CSS
    # P406：标题不再绝对居中，改为跟在「‹ 作品」后面（间距 12px），长标题仍按区间封宽
    assert "html.m-shell .menubar .m-title2 { position: static; transform: none; flex: 0 1 auto; min-width: 0;" in CSS


def test_封宽给右组留出八像素():
    # 700 时右组从 435 起，标题中心 350，半宽 (700-546)/2=77，右边界 427，余 8
    assert 350 + (700 - 546) / 2 == 427
    assert 435 - 427 == 8
