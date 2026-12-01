"""P407：电脑端外观页改成「给效果、不给参数」。

总纲 §13④：外观默认看到实时预览、样式和色板，数字参数收进更多高级设置。
这里钉住结构落点：效果卡在前、滑杆折叠、分组横排、手机端不套用桌面逻辑。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
PANELS = (ROOT / "editor" / "css" / "20-panels.css").read_text(encoding="utf-8")
UI = (ROOT / "editor" / "editor_uidesign.js").read_text(encoding="utf-8")
MOBILE = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")
HTML = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")


def test_默认先给样式卡而不是滑杆():
    assert "const UID_EFFECTS" in UI
    assert "常用样式" in UI
    assert "点一下，预览立即变" in UI
    assert "uid-fx-list" in UI
    assert "更多高级设置" in UI


def test_数字参数默认折叠():
    assert 'more.className = "uid-advanced"' in UI
    assert "uid-advanced[open]" in PANELS
    assert "uid-adv-body" in PANELS
    assert "grid-template-columns: 1fr 1fr" in PANELS


def test_分组改成横排不再占左栏():
    assert "grid-template-columns: 220px" not in PANELS
    assert "flex-direction: row" in PANELS
    assert "order: 3" in PANELS
    assert "order: 4" in PANELS


def test_手机端不构建桌面样式卡():
    assert 'if (uidDeskBuilt || document.documentElement.classList.contains("m-shell")) return;' in UI
    assert "uidBuildDesktopOnce();" in UI


def test_预览右缘可以拖拽拉伸():
    assert 'id="uidResizer"' in UI
    assert "uidInitPreviewResizer();" in UI
    assert "uid-resizing" in UI
    assert "var(--uid-w, 860px)" in PANELS
    assert "cursor: ew-resize" in PANELS


def test_拖窄后其余区块跟着重排():
    assert "w > 0 && w < 672" in UI
    assert "(window.innerHeight - 320) * 16 / 9" in UI
    assert "uid-col-s .ui-design-tabs" in PANELS
    assert "grid-template-columns: repeat(5, minmax(0, 1fr));" in PANELS
    assert "uid-col-s .uid-fx-list" in PANELS
    assert ".uid-fx:last-child:nth-child(odd)" in PANELS
    assert "uid-col-s #uidPanelTheme" in PANELS
    assert "uid-col-s .uid-adv-body" in PANELS


def test_横屏一级页卡片与预览左缘缩放():
    assert 'id="mPreviewGrip"' in HTML
    assert "uidInitMobilePreviewGrip();" in UI
    assert "var(--m-pv-w, 180px)" in MOBILE
    assert "calc(100% - var(--m-pv-w, 180px) - 10px)" in MOBILE
    assert "grid-template-columns: repeat(2, minmax(0, 1fr))" in MOBILE
