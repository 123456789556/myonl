"""P301：小游戏是拿别的工具做的，所以入口得能是「一整个文件夹」。

以前只收单个 .html：拿 Craftus/Construct/Godot 导出的那种目录（index.html + js + css + 图片），
只能自己把文件挨个拼进包里，拼错一个就是白屏。这里定三条：
1. 入口写 `minigames/jump/` 是合法的（校验口径放宽到「目录」）；
2. 网页包整棵树跟着作品走，并把 entry 改写成 `目录/index.html`；
3. 单文件成品也能带整目录：按 index.html 走同一个内联器（P305）。
"""
from __future__ import annotations

import json

import pytest

from engine import minigame as mg
from engine import webpack

pytestmark = [pytest.mark.unit]

SCRIPT = "@label start\n@ 一块板子在那儿。\n@minigame 跳格子\n@ 完了。\n"


def _proj(tmp_path, entry="minigames/jump/", with_index=True):
    (tmp_path / "script.gal").write_text(SCRIPT, encoding="utf-8")
    d = tmp_path / "minigames" / "jump"
    d.mkdir(parents=True)
    if with_index:
        (d / "index.html").write_text("<p>hi</p>", encoding="utf-8")
    (d / "style.css").write_text("body{}", encoding="utf-8")
    (d / "game.js").write_text("var a=1;", encoding="utf-8")
    (tmp_path / "config.json").write_text(
        json.dumps({"minigames": {"跳格子": {"entry": entry, "title": "跳格子"}}},
                   ensure_ascii=False), encoding="utf-8")
    return tmp_path


def test_entry_rule_accepts_folder():
    assert mg.entry_problem("minigames/jump/") is None
    assert mg.entry_problem("minigames/jump/index.html") is None
    for bad in ("/abs/", "../up/", "minigames/jump", "minigames/jump/game.css"):
        assert mg.entry_problem(bad), bad


def test_build_web_copies_whole_folder(tmp_path):
    proj = _proj(tmp_path)
    out = tmp_path / "web"
    r = webpack.build_web(str(proj), str(out))
    assert not r.get("missing"), r.get("missing")
    for f in ("index.html", "style.css", "game.js"):
        assert (out / "minigames" / "jump" / f).is_file(), f
    cfg = json.loads((out / "pack.json").read_text(encoding="utf-8"))
    item = cfg["config"]["minigames"]["跳格子"]
    assert item["entry"] == "minigames/jump/index.html", "entry 要改写成目录里的 index.html"
    assert item["folder"] is True


def test_folder_without_index_is_reported_missing(tmp_path):
    proj = _proj(tmp_path, with_index=False)
    r = webpack.build_web(str(proj), str(tmp_path / "web2"))
    assert any("index.html" in m for m in r.get("missing", [])), r.get("missing")
    cfg = json.loads((tmp_path / "web2" / "pack.json").read_text(encoding="utf-8"))
    assert "minigames" not in (cfg.get("config") or {}), "装不进去就别留个坏入口"


def test_single_file_inlines_folder_entry(tmp_path):
    proj = _proj(tmp_path)
    (proj / "minigames" / "jump" / "index.html").write_text(
        '<link rel="stylesheet" href="style.css"><script src="game.js"></script>',
        encoding="utf-8")
    r = webpack.build_single(str(proj), str(tmp_path / "one.html"))
    assert not r.get("unsupported"), r.get("unsupported")
    html = (tmp_path / "one.html").read_text(encoding="utf-8")
    assert "minigames/jump/index.html" not in html, "单文件里不能留下指不到文件的入口"
    assert "var a=1;" in html, "目录里的 js 要真的装进成品"
    assert "body{}" in html, "目录里的 css 要真的装进成品"
