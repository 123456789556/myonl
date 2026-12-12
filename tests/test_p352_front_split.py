# -*- coding: utf-8 -*-
"""P352：前端大文件拆分守卫（卡片视图 + 根样式）。"""
from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "editor"


def test_卡片视图处理体已离开主脚本():
    main = (EDITOR / "editor_main.js").read_text(encoding="utf-8")
    card = (EDITOR / "editor_card_view.js").read_text(encoding="utf-8")
    for token in ("function renderCards", "function buildForm", "function buildCard"):
        assert token not in main, f"editor_main.js 仍持有 {token}"
        assert token in card, f"editor_card_view.js 缺 {token}"
    assert "MyonlEditorCardView" in main and "return { renderCards, enterCardView }" in card


def test_主脚本显式装配卡片视图依赖():
    main = (EDITOR / "editor_main.js").read_text(encoding="utf-8")
    for token in ("cardViewApi", "cardView, postJSON, summaryOf", "setLastError:",
                  "const renderCards = cardViewApi.renderCards",
                  "const enterCardView = cardViewApi.enterCardView"):
        assert token in main, f"装配缺 {token}"


def test_卡片脚本先于主脚本加载():
    html = (EDITOR / "index.html").read_text(encoding="utf-8")
    assert '<script src="/editor_card_view.js?v=p352"></script>' in html
    assert html.index("/editor_card_view.js") < html.index("/editor_main.js")


def test_检查器与补全已离开主脚本():
    main = (EDITOR / "editor_main.js").read_text(encoding="utf-8")
    insp = (EDITOR / "editor_inspector.js").read_text(encoding="utf-8")
    for token in ("function renderInspector", "function showAutocomplete", "function triggerComplete"):
        assert token not in main, f"editor_main.js 仍持有 {token}"
        assert token in insp, f"editor_inspector.js 缺 {token}"
    assert "MyonlEditorInspector" in main and "return {" in insp


def test_撤销栈行号面包屑已离开主脚本():
    main = (EDITOR / "editor_main.js").read_text(encoding="utf-8")
    state = (EDITOR / "editor_editor_state.js").read_text(encoding="utf-8")
    for token in ("function _histPush", "function updateLineNumbers", "function updateBreadcrumb"):
        assert token not in main, f"editor_main.js 仍持有 {token}"
        assert token in state, f"editor_editor_state.js 缺 {token}"
    assert "MyonlEditorState" in main and "setSourceValue: setSourceValue" in state


def test_新拆脚本先于主脚本加载():
    html = (EDITOR / "index.html").read_text(encoding="utf-8")
    for path in ("/editor_inspector.js", "/editor_editor_state.js"):
        assert f'<script src="{path}?v=p352"></script>' in html
        assert html.index(path) < html.index("/editor_main.js")


def test_根样式入口不再承载规则():
    entry = (EDITOR / "editor.css").read_text(encoding="utf-8")
    mobile = (EDITOR / "mobile.css").read_text(encoding="utf-8")
    # P510：桌面组件多一个 60-log.css（运行日志页），入口仍只放 import、一条规则都不承载
    assert len([ln for ln in entry.splitlines() if ln.startswith("@import")]) == 7
    assert len([ln for ln in mobile.splitlines() if ln.startswith("@import")]) == 6
    assert "{" not in entry and "{" not in mobile
