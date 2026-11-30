"""P343：手机素材详情改底部抽屉，场景选中条收细。

守四件事：
- 详情抽屉从屏幕底部起，不再居中；顶部圆角 12，不铺投影；
- 抽屉字段是「标签 / 值」两列，长来源可折行；
- 场景同步只保留一条 2px 指示线，左右留白相等；
- 路由和页面真的把 sheet.css 接上了，不是只写了文件。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHEET = (ROOT / "editor" / "sheet.css").read_text(encoding="utf-8")
HOME_CSS = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")
STRIP = (ROOT / "editor" / "editor_scene_strip.css").read_text(encoding="utf-8")
INDEX = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
EDITOR = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")
DIALOG = (ROOT / "editor" / "mobile" / "editor_dialog.js").read_text(encoding="utf-8")
MOBILE = (ROOT / "editor" / "mobile" / "editor_mobile.js").read_text(encoding="utf-8")
SHEET_JS = (ROOT / "editor" / "sheet.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_sheet_is_bottom_anchored_and_flat():
    assert 'align-items: flex-end !important' in SHEET
    assert 'padding: 0 !important' in SHEET
    assert 'border-radius: 12px 12px 0 0' in SHEET
    assert 'box-shadow: none' in SHEET
    assert "width: 100%" in SHEET
    assert "max-width: 520px" in SHEET


def test_sheet_rows_are_label_value_two_columns():
    assert 'grid-template-columns: 64px minmax(0, 1fr)' in SHEET
    assert 'class="m-dlg-k"' in DIALOG
    assert 'class="m-dlg-v m-dlg-full"' in DIALOG
    assert "line.indexOf(\"：\")" in DIALOG


def test_scene_marker_is_one_thin_line_with_symmetric_inset():
    assert 'border-left: 0 !important' in STRIP
    assert 'padding-left: 14px !important' in STRIP
    assert 'padding-right: 14px !important' in STRIP
    assert 'left: 6px; width: 2px' in STRIP
    assert 'border-radius: 10px !important' in STRIP
    assert ':not(.active)::before { background: transparent; }' in STRIP


def test_sheet_route_and_link_are_wired():
    assert '("GET", "/sheet.css"): "_serve_editor_css"' in EDITOR
    assert '("GET", "/sheet.js"): "_serve_js"' in EDITOR
    assert '/sheet.css?v=p348' in INDEX
    assert '/sheet.js?v=p348' in INDEX
    assert 'wrap.dataset.kind = cfg.kind || "confirm"' in DIALOG


def test_info_sheet_has_no_close_x_and_scrim_closes():
    assert "m-dlg-x" not in SHEET
    assert "m-dlg-x" not in DIALOG
    assert "if (e.target === wrap)" in DIALOG


def test_info_sheet_can_drag_down_to_close():
    assert '<div class="m-dlg-grip" aria-hidden="true"></div>' in DIALOG
    assert "translateY(var(--drag-y, 0px))" in SHEET
    assert "touch-action: none" in SHEET
    assert 'closest(".m-dlg-grip, .m-sheet-grip")' in SHEET_JS
    assert 'setProperty("--drag-y", drag.dy + "px")' in SHEET_JS
    assert 'Math.max(72, Math.round(d.h * 0.35))' in SHEET_JS
    assert "wrap.click()" in SHEET_JS


def test_asset_sheet_uses_the_same_drag_gesture():
    """P353：素材大图抽屉也要能下拉关闭，不能只有统一 info 弹窗有手势。"""
    assert '<div class="m-sheet-grip" aria-hidden="true"></div>' in MOBILE
    assert "m-sheet-grip" in HOME_CSS
    assert 'closest(".m-dlg-grip, .m-sheet-grip")' in SHEET_JS
    assert 'card.style.transform = "translateY(" + drag.dy + "px)"' in SHEET_JS
    assert "mask.click()" in SHEET_JS
