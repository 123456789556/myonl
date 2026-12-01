# -*- coding: utf-8 -*-
"""P395：外观二级页从「左 470 表单 + 右 120 小预览」改成「大预览 + 一排小胶囊」。

用户原话：很多胶囊点开之后才会出现详细调整；左半边太大、右半边太小；
竖屏和横屏预览都要能看。做法：
- 7 条滑杆先收成 2 列的胶囊网格，只显示短标签 + 当前值；
- 点哪枚胶囊，哪枚占满两列就地展开整条滑杆，数字仍可直接填；不跳到第一行，免得手指下的内容跑掉；
- 展开后只显示中文短标签，button_width 这类内部键不再露给用户；
- 竖屏预览 200×432；横屏把 45 高页头从版面拿掉，只左上浮一个 44 返回钮，
  预览因此能放到 171×370，仍在 390 高屏内；360 高小横屏放到 156×336；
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


def test_点开的胶囊占满两列并就地展开():
    assert ".m-subbody .ui-dl.row.m-cap.m-open {" in CSS
    assert "grid-column: 1 / -1;" in CSS
    assert "order: -1;" not in CSS
    assert ".m-subbody .ui-dl.row.m-cap.m-open > input[type=range] { display: block; }" in CSS
    assert ".m-subbody .ui-dl.row.m-cap.m-open > span:first-child { white-space: normal;" in CSS


def test_胶囊由脚本包成网格且关闭态不抢数字编辑():
    assert "function makeRowsCollapsible(body)" in MOBILE_JS
    assert 'grid.className = "m-cap-grid"' in MOBILE_JS
    assert 'labelEl.textContent = short' in MOBILE_JS
    assert 'labelEl.textContent = labelEl.dataset.short' in MOBILE_JS
    assert 'labelEl.textContent = labelEl.dataset.full' not in MOBILE_JS
    # 文本输入行（按钮图标）也剥掉 (icons) 这类内部键，不再整串露给用户
    assert 'plainLabel.textContent = plainShort' in MOBILE_JS
    assert 'placeholder="可留空；键=图片名"' in (
        ROOT / "editor" / "editor_uidesign.js").read_text(encoding="utf-8")
    assert 'valEl.setAttribute("contenteditable", "false")' in MOBILE_JS
    assert 'valEl.setAttribute("contenteditable", "true")' in MOBILE_JS


def test_竖屏横屏都给大预览且不越界():
    assert ".m-subbody .uid-preview-stage.uid-stage-portrait canvas { width: 200px !important; height: auto !important; }" in CSS
    assert ".m-subbody .ui-design-preview .uid-preview-stage.uid-stage-portrait canvas { width: 171px !important; height: auto !important; }" in CSS
    assert ".uid-preview-stage.uid-stage-landscape canvas { width: 100% !important; height: auto !important; }" in CSS
    assert "flex: 0 0 171px; min-width: 171px; width: 171px !important;" in CSS
    assert "flex-basis: 156px; min-width: 156px; width: 156px !important;" in CSS
    assert "body.m-sub-open .statusbar { display: none !important; }" in CSS
    # P399：横屏页头保留 44 返回钮和标题，正文整体下移 44，预览不再压标题
    assert "position: absolute; left: env(safe-area-inset-left, 0px); top: env(safe-area-inset-top, 0px);" in CSS
    assert "left: env(safe-area-inset-left, 0px); top: env(safe-area-inset-top, 0px);" in CSS
    assert "display: block; position: absolute; left: 52px; top: 13px;" in CSS
    assert ".m-subpage .m-subhead .m-subtitle { display: none; }" not in CSS
    assert ".m-subbody { padding-top: 44px; }" in CSS


def test_下拉选项也收成两条一行的胶囊():
    assert ".m-subbody .m-sel-grid {" in CSS
    assert ".m-subbody .ui-dl.row.m-sel {" in CSS
    assert 'grid-template-areas: "lab ctl";' in CSS
    assert 'row.classList.add("m-sel")' in MOBILE_JS
    assert 'selGrid.className = "m-sel-grid"' in MOBILE_JS
