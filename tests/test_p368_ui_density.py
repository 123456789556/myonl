"""P368：继续收口手机端密度。

用户原话：不要一屏全是又宽又大的圆角块，不要为看按钮拖页面，不要非剧本废话。
这轮只动密度和重复信息，不动功能。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXP = (ROOT / "editor" / "mobile" / "editor_export.js").read_text(encoding="utf-8")
LAYOUT = (ROOT / "editor" / "mobile" / "ui-layout.css").read_text(encoding="utf-8")
HOME = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")
EDITOR = (ROOT / "editor" / "css" / "mobile" / "10-editor.css").read_text(encoding="utf-8")
STRIP = (ROOT / "editor" / "editor_scene_strip.css").read_text(encoding="utf-8")
PRO = (ROOT / "editor" / "editor_pro.js").read_text(encoding="utf-8")
LAYOUT_JS = (ROOT / "editor" / "mobile" / "ui_layout.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_export_rows_are_compact_not_70px_slabs():
    assert "min-height: 56px" in LAYOUT
    assert "min-height: 70px" not in LAYOUT
    assert "padding: 10px 12px" in LAYOUT
    assert "width: 28px; height: 28px; border-radius: 6px" in LAYOUT
    assert "background: rgba(14, 99, 156, .16)" not in LAYOUT


def test_export_drops_repeated_explainer():
    assert "体积不设上限，功能优先" not in EXP
    assert "导出的文件只保存在本机，不会上传" not in EXP
    assert '("素材约 " + fmtMB(size))' in EXP


def test_ui_design_preview_is_phone_not_half_screen():
    assert "width: 150px !important; height: 267px !important" in HOME
    assert "width: 158px !important; height: 342px !important" not in HOME
    assert "background: transparent !important; border: 0 !important" in HOME


def test_wide_form_gives_extra_width_to_controls_not_preview():
    assert "Math.min(prevCap, fw - 190)" in LAYOUT_JS
    assert "window.innerHeight <= 520 && window.innerWidth >= 700" in LAYOUT_JS


def test_success_preview_bar_does_not_repeat_top_label():
    assert ".preview-bar:not(.err)" in EDITOR
    assert "display: none !important" in EDITOR
    assert "html.m-shell .pv-rail" in EDITOR


def test_empty_scene_hint_is_three_words():
    assert '"本行无素材"' in PRO
    assert "可拖入图片自动插入 @bg" not in PRO


def test_landscape_form_wins_width_over_list():
    assert "minmax(340px, min(560px, 62vw))" in STRIP
