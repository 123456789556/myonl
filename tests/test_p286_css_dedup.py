# -*- coding: utf-8 -*-
"""P286（backlog #26 第一批）：CSS 去重契约。

这批只合并「选择器 + 声明体逐字节相同 + 同一媒体上下文 + 层叠结果不变」的副本，
规则只有两条命运：保留一处 / 删掉重复副本，不改任何取值。

守三件事：
1. 被合并掉的选择器在目标文件里恰好出现一次（strip.css 里两条跨文件副本应为 0 次）；
2. 各样式行数不超预算表 cap（p173 单文件表 / p258 区总量表，数字从表里读，不写死）；
3. 保留下来的规则仍逐字节含原来的关键声明片段（防合并时手滑改值）。

口径来源：
- cap 读 tests/test_p173_file_budget.py 的 FILE_BUDGET 与 tests/test_p258_budget_gaps.py
  的 HOT_FILES / AREA_CAP；本批实测行数见 docs/P286-CSS组件化-评估.md。
- ui-layout.css 单文件记账 634、实测 649，靠 editor/mobile 区总量兜底（p258 既有口径），
  这里只断言区总量，不拿单文件 cap 卡它。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests._editor_css import editor_css_text

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
EDITOR_CSS = ROOT / "editor" / "editor.css"
UI_FIX_CSS = ROOT / "editor" / "ui-fix.css"
STRIP_CSS = ROOT / "editor" / "strip.css"
PERF_CSS = ROOT / "editor" / "perf.css"
UI_LAYOUT_CSS = ROOT / "editor" / "mobile" / "ui-layout.css"
HOME_CSS = ROOT / "editor" / "mobile" / "home.css"


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _count_selector(text: str, selector: str) -> int:
    """统计选择器出现次数：允许行首缩进，也允许被 @media 守卫写在同一行前面。"""
    pattern = re.escape(selector) + r"\s*(?:,|\{)"
    return len(re.findall(pattern, text))


# 被合并后保留在 editor.css 的选择器（前一段副本已删，后一段保留）
EDITOR_KEPT = [
    ".editor-toolbar .tb-btn:hover",
    ".editor-toolbar .tb-btn.primary:hover",
    ".right-tab:hover",
    ".set-tab:hover",
    ".m-tab.active::after",
    ".m-group-row:active",
]

# 跨文件合并：保留在 ui-fix.css（加载顺序晚于 strip.css），strip.css 副本删净
CROSS_KEPT_IN_FIX = [
    "#scenePage #sceneForm > .sf-stage-wrap",
    "#scenePage #sceneForm > .sf-actions",
]


@pytest.mark.parametrize("selector", EDITOR_KEPT)
def test_editor_kept_selector_appears_once(selector: str) -> None:
    """根样式（editor.css + mobile.css 拼接）里这批去重选择器恰好剩一处。"""
    assert _count_selector(editor_css_text(), selector) == 1, selector


@pytest.mark.parametrize("selector", CROSS_KEPT_IN_FIX)
def test_cross_kept_in_uifix_once(selector: str) -> None:
    """跨文件副本保留在 ui-fix.css，恰好一处。"""
    assert _count_selector(read(UI_FIX_CSS), selector) == 1, selector


@pytest.mark.parametrize("selector", CROSS_KEPT_IN_FIX)
def test_cross_copy_removed_from_strip(selector: str) -> None:
    """strip.css 里的跨文件副本已删净（0 次）。"""
    assert _count_selector(read(STRIP_CSS), selector) == 0, selector


def test_kept_declarations_unchanged() -> None:
    """保留规则的关键声明片段必须逐字节还在 —— 合并不许改值。"""
    editor = editor_css_text()
    fix = read(UI_FIX_CSS)

    # A1/A2 工具栏 hover
    assert "background: var(--surface1); border-color: var(--surface2)" in editor
    assert "background: var(--lavender); border-color: var(--lavender)" in editor
    # A3/A4 标签 hover
    assert ".right-tab:hover { color: var(--text); }" in editor
    assert ".set-tab:hover { background: var(--surface0); color: var(--text); }" in editor
    # B1 tab 选中细线（伪元素，两行声明都要在）
    assert 'content: ""; position: absolute; left: 25%; right: 25%;' in editor
    assert "bottom: 6px; height: 2px; border-radius: 2px; background: var(--blue);" in editor
    # B2 分组行按下反馈
    assert ".m-group-row:active" in editor
    assert "opacity: .72;" in editor
    # C 组跨文件保留在 ui-fix.css（选择器与 { 之间可能有对齐空格，按规范化匹配）
    assert re.search(
        r"#scenePage #sceneForm > \.sf-stage-wrap\s*\{\s*order: 1;\s*\}", fix
    ), "sf-stage-wrap order:1 保留规则缺失或被改值"
    assert re.search(
        r"#scenePage #sceneForm > \.sf-actions\s*\{\s*order: 20;\s*\}", fix
    ), "sf-actions order:20 保留规则缺失或被改值"


def test_file_lines_within_p173_budget() -> None:
    """p173 单文件预算表：这四份老文件只许降不许涨。"""
    from tests.test_p173_file_budget import FILE_BUDGET

    checked = {
        "editor/editor.css": EDITOR_CSS,
        "editor/mobile.css": ROOT / "editor" / "mobile.css",
        "editor/ui-fix.css": UI_FIX_CSS,
        "editor/strip.css": STRIP_CSS,
        "editor/perf.css": PERF_CSS,
    }
    for p in (ROOT / "editor" / "css").rglob("*.css"):
        checked["editor/" + p.relative_to(ROOT / "editor").as_posix()] = p
    for rel, p in checked.items():
        n = len(read(p).splitlines())
        assert n <= FILE_BUDGET[rel], f"{rel} {n} 行 > p173 预算 {FILE_BUDGET[rel]}"


def test_mobile_area_within_p258_cap() -> None:
    """p258：mobile 区总量不许超；home.css 单文件也守自己的记账上限。"""
    from tests.test_p258_budget_gaps import AREA_CAP, HOT_FILES

    home_n = len(read(HOME_CSS).splitlines())
    assert home_n <= HOT_FILES["editor/mobile/home.css"], (
        f"home.css {home_n} 行 > p258 记账 {HOT_FILES['editor/mobile/home.css']}"
    )

    area_total = 0
    for p in (ROOT / "editor" / "mobile").iterdir():
        if p.is_file() and p.suffix in (".js", ".css"):
            area_total += len(p.read_text(encoding="utf-8", errors="ignore").splitlines())
    assert area_total <= AREA_CAP["editor/mobile"], (
        f"editor/mobile 区总量 {area_total} > 上限 {AREA_CAP['editor/mobile']}"
    )
