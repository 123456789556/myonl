"""P398：外观二级页把工程参数名换成作者看得懂的话，alpha 用百分比。"""

from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
pytestmark = [pytest.mark.unit]
INDEX = ROOT / "editor" / "index.html"
UIDESIGN = ROOT / "editor" / "editor_uidesign.js"
MOBILE = ROOT / "editor" / "mobile" / "editor_mobile.js"
PRO = ROOT / "editor" / "editor_pro.js"


def test_quickbar_labels_are_plain_chinese() -> None:
    html = INDEX.read_text(encoding="utf-8")
    for label in ("按钮宽度", "按钮高度", "按钮间距", "左右边距", "上下边距",
                  "背景不透明度", "圆角大小", "放在哪", "靠哪边"):
        assert label in html, label
    for old in ("按键宽（", "按键高（", "横向边距（", "纵向边距（", "底透明度（"):
        assert old not in html, old


def test_alpha_is_shown_as_percent_but_stored_raw() -> None:
    js = UIDESIGN.read_text(encoding="utf-8")
    assert 'el.dataset.display = "percent"' in js
    assert "/ 255 * 100" in js
    mobile = MOBILE.read_text(encoding="utf-8")
    assert "pct ? Math.round(n * 100 / 255)" in mobile


def test_ui_page_title_is_not_dev_jargon() -> None:
    assert 'intercept("uiDesignModal", "界面外观")' in PRO.read_text(encoding="utf-8")


def test_mobile_shell_never_keeps_desktop_split_button() -> None:
    pro = PRO.read_text(encoding="utf-8")
    assert 'classList.contains("m-shell") || window.innerWidth < 720' in pro


def test_mobile_subpage_has_visible_save_button() -> None:
    mobile = MOBILE.read_text(encoding="utf-8")
    assert 'class="m-sub-save">保存</button>' in mobile
    assert 'document.getElementById("uidSave")' in mobile
    css = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")
    assert ".m-sub-save" in css


def test_preview_follows_real_canvas_size_not_a_fake_portrait_phone() -> None:
    stage = (ROOT / "editor" / "editor_uidesign_stage.js").read_text(encoding="utf-8")
    assert "canvasSize()" in stage
    assert "uidCanvas" in stage
    assert "--uid-ar" in stage
    assert "uid-stage-landscape" in stage
    assert "STAGE = {W: 300, H: 649" not in UIDESIGN.read_text(encoding="utf-8")
    css = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")
    assert "aspect-ratio: var(--uid-ar" in css


def test_stage_script_loads_before_uidesign() -> None:
    html = INDEX.read_text(encoding="utf-8")
    stage = html.index('/editor_uidesign_stage.js')
    assert stage < html.index('/editor_uidesign.js')


def test_preview_uses_project_copy_not_fake_bars() -> None:
    copy = (ROOT / "editor" / "editor_uidesign_copy.js").read_text(encoding="utf-8")
    stage = (ROOT / "editor" / "editor_uidesign_stage.js").read_text(encoding="utf-8")
    html = INDEX.read_text(encoding="utf-8")
    assert '/api/script' in copy
    assert 'UIDCopy.get()' in stage
    assert '"选项 " +' not in stage
    assert html.index('/editor_uidesign_copy.js') < html.index('/editor_uidesign_stage.js')


def test_preview_alpha_is_the_real_value_not_a_fake_floor() -> None:
    stage = (ROOT / "editor" / "editor_uidesign_stage.js").read_text(encoding="utf-8")
    assert "0.55 + 0.45 * v.panelA" not in stage
    assert "0.35 + 0.55 * v.qbA" not in stage
    assert "v.panelA.toFixed(2)" in stage
    assert "v.qbA.toFixed(2)" in stage


def test_preview_background_follows_the_scripts_first_bg() -> None:
    copy = (ROOT / "editor" / "editor_uidesign_copy.js").read_text(encoding="utf-8")
    stage = (ROOT / "editor" / "editor_uidesign_stage.js").read_text(encoding="utf-8")
    assert r"/^@bg\s+(\S+)/" in copy
    assert "bg: bg" in copy
    assert "list.indexOf(want)" in stage


def test_preview_has_a_readable_caption_and_ratio_tag() -> None:
    stage = (ROOT / "editor" / "editor_uidesign_stage.js").read_text(encoding="utf-8")
    css = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")
    assert "uidPreviewCaption" in stage
    assert '"选项：" + opts.join' in stage
    assert "快捷栏：存档 / 读档 / 记录 / 自动 / 跳过 / 设置" in stage
    assert '" · 16:9"' in stage
    assert ".uid-preview-caption" in css
    assert "max-height: 68vh" in css


def test_preview_zoom_opens_from_canvas_and_closes_from_backdrop() -> None:
    stage = (ROOT / "editor" / "editor_uidesign_stage.js").read_text(encoding="utf-8")
    assert 'ev.target.tagName !== "CANVAS"' in stage
    assert "if (ev.target !== S.wrap) return;" in stage


def test_mobile_dialog_position_uses_a_two_axis_pad() -> None:
    mobile = (ROOT / "editor" / "mobile" / "editor_mobile.js").read_text(encoding="utf-8")
    css = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")
    assert "function buildXYPad" in mobile
    assert "buildXYPad(body)" in mobile
    assert 'class="m-xy-pad"' in mobile
    assert "pointermove" in mobile
    assert ".m-xy-pad" in css
    assert ".m-xy-reset" in css
    html = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
    assert "左右偏移（负左 / 正右）" in html
    assert "上下偏移（负上 / 正下）" in html


def test_uidesign_preview_uses_font_body_instead_of_hardcoded_28() -> None:
    """预览里的台词字号必须跟「正文字号」控件走。

    P405 之后发现预览把 28 写死：用户把 font.body 调到 36/40，预览还是一样大，
    等于预览在撒谎。这条只锁字符串，行为由 tools/ui_probe/probe_xy_pad.py 以外的
    真浏览器截图复核。
    """
    stage = (ROOT / "editor" / "editor_uidesign_stage.js").read_text(encoding="utf-8")
    assert 'num("uidFontBody", 28)' in stage
    assert "Math.round(28 * sc)" not in stage

