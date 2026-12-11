"""P369：剧本页头部减重 —— 模式切换从两块描边大按钮改成文字页签，
场景搜索默认收起（点「搜索」才展开），列表首屏多露内容。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPORT_CSS = (ROOT / "editor/css/mobile/30-export.css").read_text(encoding="utf-8")
MOBILE_JS = (ROOT / "editor/mobile/editor_mobile.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_模式条是文字页签不是两块大按钮():
    # P500：左右内边距 12→8、页签自身 12→7 —— 用户要求「这一条宽度降下来」，仍是文字页签
    assert "padding: 2px 8px 0" in EXPORT_CSS
    assert "padding: 0 7px; height: 44px" in EXPORT_CSS
    assert "min-width: 104px" not in EXPORT_CSS
    assert ".m-modebar .m-mode.on { background: transparent;" in EXPORT_CSS
    assert "inset 0 -2px 0 var(--blue-ink)" in EXPORT_CSS


def test_场景搜索默认收起且可展开():
    assert "scene-page:not(.m-search-on) .scene-tools" in EXPORT_CSS
    assert "scnFind" in MOBILE_JS
    assert 'scnFind.textContent = "搜索"' in MOBILE_JS
    assert 'p.classList.toggle("m-search-on")' in MOBILE_JS


def test_搜索按钮只在列表出现且不被收进更多():
    assert ".scene-page.m-detail .scn-find" in EXPORT_CSS
    assert "b === scnFind" in MOBILE_JS
    assert "head.insertBefore(scnFind, scnMore)" in MOBILE_JS


def test_进详情时收掉搜索态():
    assert 'p.classList.remove("m-search-on")' in MOBILE_JS
