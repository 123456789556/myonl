# -*- coding: utf-8 -*-
"""P395：外观二级页从「左 470 表单 + 右 120 小预览」改成「大预览 + 一排小胶囊」。

用户原话：很多胶囊点开之后才会出现详细调整；左半边太大、右半边太小；
竖屏和横屏预览都要能看。做法：
- 7 条滑杆先收成 2 列的胶囊网格，只显示短标签 + 当前值；
- 点哪枚胶囊，哪枚占满两列，展开整条滑杆，数字仍可直接填；
- 展开的胶囊排到第一行，永远在可视区顶部，不被后面的胶囊挤出屏幕；
- 竖屏预览 180×320，横屏 142×308，增大后仍在 390 高屏内；
- 副页整层隐藏状态栏，把 22/26 高让给预览；
- 下拉选项也收成一条胶囊，不再各占一张大卡。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")
MOBILE_JS = (ROOT / "editor" / "mobile" / "editor_mobile.js").read_text(encoding="utf-8")


def test_外观参数收成两列胶囊():
    assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in CSS
    assert ".m-subbody .ui-dl.row.m-cap {" in CSS
    assert "grid-template-columns: minmax(0, 1fr) auto 14px;" in CSS


def test_点开的胶囊占满两列并排到第一行():
    assert ".m-subbody .ui-dl.row.m-cap.m-open {" in CSS
    assert "grid-column: 1 / -1; order: -1;" in CSS
    assert ".m-subbody .ui-dl.row.m-cap.m-open > input[type=range] { display: block; }" in CSS
    assert ".m-subbody .ui-dl.row.m-cap.m-open > span:first-child { white-space: normal;" in CSS


def test_胶囊由脚本包成网格且关闭态不抢数字编辑():
    assert "function makeRowsCollapsible(body)" in MOBILE_JS
    assert 'grid.className = "m-cap-grid"' in MOBILE_JS
    assert 'labelEl.textContent = short' in MOBILE_JS
    assert 'labelEl.textContent = labelEl.dataset.full' in MOBILE_JS
    assert 'valEl.setAttribute("contenteditable", "false")' in MOBILE_JS
    assert 'valEl.setAttribute("contenteditable", "true")' in MOBILE_JS


def test_竖屏横屏都给大预览且不越界():
    assert ".m-subbody .uid-preview-stage canvas { width: 180px !important; height: 320px !important; }" in CSS
    assert ".m-subbody .ui-design-preview .uid-preview-stage canvas { width: 142px !important; height: 308px !important; }" in CSS
    assert "body.m-sub-open .statusbar { display: none !important; }" in CSS


def test_下拉选项也收成两条一行的胶囊():
    assert ".m-subbody .m-sel-grid {" in CSS
    assert ".m-subbody .ui-dl.row.m-sel {" in CSS
    assert 'grid-template-areas: "lab ctl";' in CSS
    assert 'row.classList.add("m-sel")' in MOBILE_JS
    assert 'selGrid.className = "m-sel-grid"' in MOBILE_JS
