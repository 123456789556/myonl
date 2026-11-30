"""P342：窄横屏场景表单不再被分镜条挤成竖条。

两件事：
- 844×390 这类窄横屏，场景表单至少 340px；关蓝图时列表吃满左列，表单吃右列；
- 弹窗详情卡收到 298px，并左对齐长字段，别在手机上铺满屏。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STRIP = (ROOT / "editor" / "editor_scene_strip.css").read_text(encoding="utf-8")
DIALOG = (ROOT / "editor" / "mobile" / "editor_dialog.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_landscape_scene_form_has_min_width():
    assert "grid-template-columns: minmax(200px, 1fr) minmax(340px, min(560px, 62vw))" in STRIP
    assert "m-graph-on .scene-page .scene-body" in STRIP
    assert "m-graph-on .scene-page #sceneForm { grid-column: 3; }" in STRIP


def test_mobile_dialog_narrow_and_left_aligned():
    assert "width:min(298px,100%)" in DIALOG
    assert ".m-dlg-card.left .m-dlg-m{text-align:left}" in DIALOG
    assert 'cfg.left ? " left"' in DIALOG
