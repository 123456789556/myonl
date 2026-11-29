# -*- coding: utf-8 -*-
"""P336：玩家侧成品外壳 —— 标题页出口、开场、阅读底色。"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
PLAYER = ROOT / "web" / "myonl-player.js"


def test_title_page_has_three_exits():
    js = PLAYER.read_text(encoding="utf-8")
    assert '["titleSet", "设置"]' in js
    assert '["titleLoad", "读档"]' in js
    assert '["titleExit", "退出"]' in js
    assert "state.titleRects.push" in js
    # 整屏「点哪都开始」必须排在三个入口后面
    seg = js[js.index('if (state.scene === "title")'):js.index('if (state.scene === "title")') + 1400]
    assert seg.index("state.titleRects") < seg.index("return startGame(false)")


def test_title_tools_hide_behind_panels():
    js = PLAYER.read_text(encoding="utf-8")
    seg = js[js.index("function drawTitleTools"):js.index("function exitPlayer")]
    assert "if (UI.open || state.setup || state.guide) return;" in seg


def test_opening_fade_runs_once_per_title_entry():
    js = PLAYER.read_text(encoding="utf-8")
    assert "state.titleT0" in js
    assert "/ 650" in js
    assert "state.titleT0 = 0" in js


def test_light_reading_preference_is_wired():
    js = PLAYER.read_text(encoding="utf-8")
    assert 'read: "dark"' in js
    assert '["阅读底色", "read", ["深色", "浅色"], ["dark", "light"], PREF.read]' in js
    assert 'const light = PREF.read === "light";' in js
    assert 'PREF.read = ["dark", "light"][i]' in js
    # 浅色不能只改 vis.surface：幕/字幕和选项板是独立画的硬编码深色底。
    assert "浅色阅读不能只换文字" in js
    assert 'g.addColorStop(0, "rgba(245,240,229,.95)")' in js


def test_exit_bridge_exists_on_both_sides():
    js = PLAYER.read_text(encoding="utf-8")
    assert "window.__MYONLSave.exit" in js
    java = (ROOT / "android" / "app" / "src" / "main" / "java" / "net" / "myonl"
            / "player" / "MainActivity.java").read_text(encoding="utf-8")
    assert "public void exit()" in java and "finish();" in java


def test_notice_is_visible_outside_save_panel():
    js = PLAYER.read_text(encoding="utf-8")
    assert "function drawNotice()" in js
    assert "drawNotice();" in js
    assert "网页不能自己关闭" in js
