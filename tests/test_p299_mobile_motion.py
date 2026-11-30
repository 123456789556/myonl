"""P299：手机端的"动"和"滚"再往 QQ 那边靠一层。

三条都是可回归的静态契约：
1. 素材浮层的遮罩关的时候不能硬切（display:none）——否则抽屉还在往下滑，底下已经是页面了；
2. 底部浮层（.m-set-sheet 骨架）开的时候要有进场动画，不是凭空出现；
3. 滚动容器不许把拖动"串"给外层（滚到头就停住，不牵着整页走）。
"""
from __future__ import annotations

from pathlib import Path

from tests._editor_css import editor_css_text

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
CSS = editor_css_text()


def _block(selector: str) -> str:
    i = CSS.index(selector)
    return CSS[i:CSS.index("}", i)]


def test_sheet_mask_fades_instead_of_hard_cut():
    base = _block(".m-sheet-mask { position: fixed; inset: 0; z-index: 510;")
    assert "display: none" not in base, "遮罩又退回硬切了：关闭时抽屉下面会露成页面底色"
    assert "opacity: 0" in base and "transition: opacity" in base
    on = _block(".m-sheet-mask.on { opacity: 1;")
    assert "pointer-events: auto" in on, "遮罩淡出期间还得能挡住点击"


def test_sheet_uses_qq_style_curve():
    base = _block(".m-sheet {\n    position: fixed; left: 0; right: 0; bottom: 0;")
    assert "cubic-bezier(.4, 0, 1, 1)" in base, "关走加速曲线"
    on = _block(".m-sheet.on { transform: none;")
    assert "cubic-bezier(.2, .9, .25, 1)" in on, "开走先快后缓"


def test_asset_sheet_stacks_above_asset_pane():
    """P353：素材页 z-index 460，抽屉必须更高，否则点素材卡看起来没反应。"""
    assert "z-index: 460 !important" in CSS
    sheet = _block(".m-sheet {\n    position: fixed; left: 0; right: 0; bottom: 0;")
    mask = _block(".m-sheet-mask { position: fixed; inset: 0; z-index: 510;")
    assert "top: auto" in sheet, "抽屉又被 inset:0 拉成整屏，底部贴不住"
    assert int(sheet.split("z-index:")[1].split(";")[0].strip()) > 460
    assert int(mask.split("z-index:")[1].split(";")[0].strip()) > 460


def test_bottom_sheet_animates_in():
    assert "@keyframes mSetSheetIn" in CSS and "@keyframes mSetMaskIn" in CSS
    assert ".m-set-sheet.on {" in CSS


def test_scroll_areas_do_not_chain_to_page():
    assert "overscroll-behavior: contain" in CSS
    assert "-webkit-overflow-scrolling: touch" in CSS
    # 规则跨了多行，把从选择器开头到这条声明的整段取出来检查
    i = CSS.index(".m-home-list, .m-home-detail")
    seg = CSS[i:CSS.index("}", i)]
    for cls in (".m-home-list", ".cp-body", ".m-sheet-body", ".asset-pane"):
        assert cls in seg, cls


def test_export_report_mentions_minigames():
    """手机上注册表存在作品记录里，作者看不见 config.json —— 成品报告得报条数。"""
    js = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")
    assert "minigames: Object.keys(mgOf(p)).length" in js
    assert "个小游戏" in js
