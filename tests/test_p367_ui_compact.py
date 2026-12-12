"""P367：手机界面收口。

用户看真机截图后提的五条：顶栏标题不在行中、圆角块太多、素材图太大、
控件宽得像整条、非剧本文字太多。这里只钉可验证的落点，不重测像素。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = (ROOT / "editor" / "mobile" / "ui-layout.css").read_text(encoding="utf-8")
WORKBENCH = (ROOT / "editor" / "css" / "10-workbench.css").read_text(encoding="utf-8")
HOME = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")
SCENE = (ROOT / "editor" / "css" / "50-scene.css").read_text(encoding="utf-8")
STAGE = (ROOT / "editor" / "editor_scene_stage.js").read_text(encoding="utf-8")
TRASH = (ROOT / "editor" / "mobile" / "editor_trash.js").read_text(encoding="utf-8")
UI = (ROOT / "editor" / "editor_uidesign.js").read_text(encoding="utf-8")


def test_顶栏标题垂直居中且触控达标():
    assert "height: 44px !important" in LAYOUT
    assert "line-height: 44px !important" in LAYOUT
    assert "border-radius: 4px !important" in LAYOUT


def test_窄横屏默认列表且表单不再被挤成零宽():
    strip = (ROOT / "editor" / "editor_scene_strip.css").read_text(encoding="utf-8")
    layout = (ROOT / "editor" / "mobile" / "ui_layout.js").read_text(encoding="utf-8")
    assert "grid-template-columns: minmax(200px, 1fr) minmax(340px, min(560px, 68vw))" in strip
    assert "m-graph-on .scene-page .scene-body" in strip
    assert "return window.innerWidth >= 1000;" in layout
    # P509：矮横屏不再用「表单至少 190」夹舞台（那会把 844 宽的舞台夹成 194×109）
    assert "var narrow = window.innerHeight <= 520 && window.innerWidth >= 700;" in layout
    assert "var prevCap = narrow ? 240 : 230, formMin = narrow ? 330 : 190;" in layout
    assert "var byWin = window.innerWidth - rail - formMin - 24," in layout


def test_素材分类不拉伸且照片墙收紧():
    assert "flex: 0 1 auto; min-width: 68px; height: 34px; border-radius: 6px" in LAYOUT
    assert "repeat(auto-fill, minmax(104px, 1fr))" in LAYOUT
    assert "repeat(auto-fill, minmax(104px, 1fr))" in WORKBENCH
    # P503：缩略图不再硬裁 16:10（立绘会被裁成一条裙子）；P509：改固定 118px 等高（原比例 + 限高会让立绘卡高出一倍）
    assert "height: 118px; object-fit: contain" in WORKBENCH


def test_素材大图抽屉只占下三分之一():
    assert "max-height: 34dvh" in HOME
    assert "width: auto; max-width: 100%; max-height: 34dvh" in HOME
    assert "border-radius: 10px 10px 0 0" in HOME


def test_场景预览不再用死黑底色():
    assert "background: var(--mantle); border: 1px solid var(--surface0)" in SCENE
    assert "object-fit: contain; background: var(--mantle)" in SCENE
    assert "border-radius: 4px; border: 1px solid var(--surface1); background: rgba(20,20,20,.75); color: #fff" in SCENE
    assert '"真实渲染（点此还原）"' not in STAGE


def test_非剧本说明收紧():
    assert "画面预览" in (ROOT / "editor" / "editor_uidesign_stage.js").read_text(encoding="utf-8")
    assert "手机上的样子（当前作品背景" not in UI
    assert "点素材插入剧本；删掉后引用会断链。" in TRASH
    assert "沿用上一场景背景" not in STAGE
    assert "还没选背景" in STAGE
