"""P358：手机端非真机项收口。

这些断言只盯“能静态确认的样式/入口契约”，不代替真机截图：
1. 作品卡「⋯」菜单七行必须回到 44px 命中区（全局 button height:28 曾把内边距裁掉）。
2. 外观页分组入口同样不能再被 28px 压扁。
3. 首页底栏素材/回收箱在模块晚挂载时最多等 2.2 秒，不立刻报“没加载”。
4. 导出首屏只保留一个实心主动作（手机版 H5），另两个降为描边次动作。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = [pytest.mark.unit]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _block(src: str, selector: str) -> str:
    """取 selector 后第一对花括号里的内容；找不到就空串。"""
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", src)
    return m.group(1) if m else ""


def test_more_menu_rows_are_44px() -> None:
    css = _read("editor/mobile/ui-layout.css")
    block = _block(css, "html.m-shell .m-more-row2")
    assert "height: auto !important" in block
    assert "min-height: 44px" in block


def test_group_rows_are_44px() -> None:
    css = _read("editor/mobile/ui-layout.css")
    block = _block(css, "html.m-shell .m-group-row")
    assert "height: auto !important" in block
    assert "min-height: 44px" in block


def test_home_nav_waits_for_module() -> None:
    js = _read("editor/mobile/editor_home.js")
    assert "function whenReady(get, run, msg)" in js
    assert "return window.MYONLAssetLib;" in js
    assert "return window.MYONLTrash;" in js
    # 旧写法是 undefined 就立刻 toast，手快一点就以为入口坏了
    assert 'if (window.MYONLAssetLib) window.MYONLAssetLib.open();' not in js


def _depth_at(src: str, needle: str) -> int:
    """needle 出现位置的花括号嵌套深度：0=顶层，>0=被 @media 等块包住。"""
    idx = src.index(needle)
    depth = 0
    for ch in src[:idx]:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
    return depth


def test_look_preview_does_not_cover_rows() -> None:
    css = _read("editor/ui-fix.css")
    block = _block(css, ".center-page:not(.mode-export) .ui-design-preview")
    # 200px 盒子装 342px 画布，前四组会被预览盖住
    assert "height: auto" in block
    assert "max-height: none" in block


def test_look_tab_resets_scroll() -> None:
    js = _read("editor/editor_shell.js")
    assert "if (cp) cp.scrollTop = 0;" in js


def test_export_has_single_solid_primary() -> None:
    css = _read("editor/css/mobile/30-export.css")
    # 规则必须在顶层：塞进 landscape 块里等于竖屏不生效（P358 第一版就这么写错过）
    assert _depth_at(css, "html.m-shell #uidExportSingle") == 0
    assert "html.m-shell #uidExportPortable" in css
    block = _block(css, "html.m-shell #uidExportSingle,\nhtml.m-shell #uidExportPortable")
    assert "background: var(--base) !important" in block
    assert "border: 1px solid var(--blue) !important" in block
