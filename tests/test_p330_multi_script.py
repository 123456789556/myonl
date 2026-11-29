# -*- coding: utf-8 -*-
"""P330：一个作品多份剧本，能新建、切换、导出、导入；界面文案用软件通用术语。"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]


def test_files_store_is_wired():
    html = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
    assert "/files_store.js?v=p330" in html
    server = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")
    assert '"/files_store.js"' in server
    js = (ROOT / "editor" / "files_store.js").read_text(encoding="utf-8")
    assert "window.MYONLFiles" in js
    assert 'var ROOT = "script.gal"' in js
    assert "rootText" in js and "@include" in js
    assert "rootTextMap" in js and "activeName" in js
    assert "function walk" in js and "map.push" in js
    assert "function link" in js and "function unlink" in js and "function linked" in js
    assert "新建文件会自动接到主剧本末尾" in js
    assert 'data-act="link"' in js and 'data-act="unlink"' in js
    assert "取消接入" in js and "新文件会先接到主剧本末尾" in js
    assert "mFilNew" in js and "m-files-page" in js


def test_file_menu_opens_files_page():
    js = (ROOT / "editor" / "editor_shell.js").read_text(encoding="utf-8")
    assert 'label: "剧本文件"' in js
    assert "window.MYONLFiles.open()" in js


def test_check_and_preview_use_whole_work():
    main = (ROOT / "editor" / "editor_main.js").read_text(encoding="utf-8")
    assert "wholeScript(editorText)" in main
    assert "window.__previewWholeRoot" in main
    assert "mapCheckError" in main and "sameFile" in main
    assert "checkPath = sourceMap ? undefined" in main
    assert "整部作品 · " in main and "解析成功 · 整部作品预览" in main
    pro = (ROOT / "editor" / "editor_pro.js").read_text(encoding="utf-8")
    assert "window.__proRootPath" in pro and "window.__proText" in pro
    assert "!wholeRoot && userMoved" in pro


def test_outline_resolves_jumps_across_files(tmp_path):
    from engine.editor_project import _collect_project_labels
    (tmp_path / "script.gal").write_text("@label start\n@include chapter2.gal\n@end\n", encoding="utf-8")
    (tmp_path / "chapter2.gal").write_text("@label c2\n@jump start\n@end\n", encoding="utf-8")
    got = _collect_project_labels(str(tmp_path))
    assert got["errors"] == []
    assert {l["name"] for l in got["labels"]} == {"start", "c2"}
    assert got["jumps"][0]["target"] == "start"

    (tmp_path / "chapter2.gal").write_text("@label c2\n@jump nowhere\n@end\n", encoding="utf-8")
    got = _collect_project_labels(str(tmp_path))
    assert len(got["errors"]) == 1
    assert got["errors"][0]["file"] == "chapter2.gal"


def test_export_and_import_keep_all_gal_files():
    js = (ROOT / "editor" / "mobile" / "editor_export.js").read_text(encoding="utf-8")
    assert "p.files" in js and "active" in js and "root" in js
    assert ".gal" in js
    assert "rootText" in js


def test_export_copy_uses_software_terms():
    js = (ROOT / "editor" / "mobile" / "editor_export.js").read_text(encoding="utf-8")
    rows = js.split("var ROWS =", 1)[1].split("];", 1)[0]
    for bad in ("导入别人的作品", "藏在这里", "给自己留后路", "从别处拿回来", "别人发来的 zip", "发给谁都能开"):
        assert bad not in rows, bad
    for good in ("导入作品", "备份", "小游戏（可选）", "可在其他设备继续编辑", "可在电脑上直接编辑"):
        assert good in rows, good
    sections = js.split("var sec = \"\";", 1)[1].split("return sec", 1)[0]
    assert "分享与导出" in sections and "备份" in sections and "导入" in sections
