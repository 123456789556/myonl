# -*- coding: utf-8 -*-
"""P326：手机场景页分镜条、导出页隐藏小游戏入口、示范案例同故事。"""
import pytest
from pathlib import Path

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]


def test_scene_strip_is_wired():
    html = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
    assert "/editor_scene_strip.js?v=p326" in html
    assert "/editor_scene_strip.css?v=p326" in html
    assert "/mg_pack.js?v=p327" in html
    assert "/zip_store.js?v=p328" in html
    server = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")
    assert '"/editor_scene_strip.js"' in server
    assert '"/editor_scene_strip.css"' in server
    js = (ROOT / "editor" / "editor_scene_strip.js").read_text(encoding="utf-8")
    assert "m-sf-strip" in js and "MutationObserver" in js and "m-sf-chip" in js


def test_scene_rows_carry_inherited_background():
    js = (ROOT / "editor" / "editor_scene.js").read_text(encoding="utf-8")
    assert "var lastBg" in js
    assert "背景是延续的" in js
    assert 'data-bg="' in js


def test_minigame_entry_is_last_and_accepts_local_html():
    js = (ROOT / "editor" / "mobile" / "editor_export.js").read_text(encoding="utf-8")
    rows = js.split("var ROWS =", 1)[1].split("];", 1)[0]
    assert rows.rstrip().splitlines()[-1].lstrip().startswith('["mg"')
    assert "function openMg" in js and '"html"' in js
    assert "MYONLMG" in (ROOT / "editor" / "mg_pack.js").read_text(encoding="utf-8")
    assert "MYONLZip" in (ROOT / "editor" / "zip_store.js").read_text(encoding="utf-8")
    assert "async function unpack" in (ROOT / "editor" / "zip_store.js").read_text(encoding="utf-8")
    assert "srcdoc" in (ROOT / "web" / "myonl-player.js").read_text(encoding="utf-8")


def test_dir_import_is_above_the_folded_minigame_row():
    js = (ROOT / "editor" / "mobile" / "editor_export.js").read_text(encoding="utf-8")
    assert '["dir", "导入工程目录"' in js
    assert '["zimp", "导入工程 .zip"' in js
    assert 'webkitdirectory' in js
    assert js.index('["dir"') < js.index('["zimp"') < js.index('["mg"')


def test_demo_story_is_same_on_desktop_and_mobile():
    desk = (ROOT / "games" / "newbie_demo" / "script.gal").read_text(encoding="utf-8")
    mobile = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")
    for line in ("@chapter 第一幕 · 站台", "@[小满] 你也在等这趟？", "@set 勇气 += 1", "@[我] 那明天，我早点来。"):
        assert line in desk and line in mobile
    assert "bg_夜站" in desk and "bg_夜站" in mobile
