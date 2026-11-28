"""P305：把「单文件小游戏带不走」的边界逐条补掉。

P302 遗留的四类：CSS 里的 url()/@import、module 脚本的 import、srcset、根路径/`..`
之外的整目录入口。本轮在 engine/minigame_inline.py 里按开源单文件打包器的常见做法
（内联 css 资源、把模块图摊平成 data: 模块）实现，并补上「包名 import」的明确失败。
"""
from __future__ import annotations

import base64
import json
import re
from urllib.parse import unquote

import pytest

from engine import webpack

pytestmark = [pytest.mark.unit]

SCRIPT = "@label start\n@minigame 小棋盘\n@ 完了。\n@end\n"


def _proj(tmp_path, entry, html, assets=None, extra_config=None):
    proj = tmp_path / "proj"
    (proj / "minigames").mkdir(parents=True)
    (proj / "script.gal").write_text(SCRIPT, encoding="utf-8")
    cfg = {"minigames": {"小棋盘": {"entry": entry, "title": "小棋盘"}}}
    cfg.update(extra_config or {})
    (proj / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    entry_path = proj / entry.replace("/", "\\")
    if entry.endswith("/"):
        entry_path = proj / (entry + "index.html").replace("/", "\\")
    entry_path.parent.mkdir(parents=True, exist_ok=True)
    entry_path.write_text(html, encoding="utf-8")
    for rel, content in (assets or {}).items():
        p = proj / rel.replace("/", "\\")
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8")
    return proj


def _single(proj, tmp_path, name="one.html"):
    out = tmp_path / name
    return webpack.build_single(str(proj), str(out), title="深内联"), out


def _payload(rendered: str, key: str) -> str:
    """从成品里掏出 pack 里对应小游戏的 html，避免被外层转义干扰。"""
    import re
    m = re.search(r'"' + key + r'":"((?:[^"\\]|\\.)*)"', rendered)
    assert m, f"成品里找不到 {key}"
    return m.group(1)


def test_css_url_is_inlined(tmp_path):
    png = b"\x89PNG\r\n\x1a\nfake"
    html = '<link rel="stylesheet" href="style.css">'
    proj = _proj(tmp_path, "minigames/board.html", html,
                 {"minigames/style.css": "body{background:url('bg.png')}",
                  "minigames/bg.png": png})
    stat, out = _single(proj, tmp_path)
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    assert "url(data:image/png;base64," in rendered


def test_css_import_with_media_is_wrapped(tmp_path):
    html = '<link rel="stylesheet" href="style.css">'
    assets = {
        "minigames/style.css": '@import "sub.css" print;\nbody{color:#111}',
        "minigames/sub.css": ".page{break-after:page}",
    }
    proj = _proj(tmp_path, "minigames/board.html", html, assets)
    stat, out = _single(proj, tmp_path)
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    assert "@media print" in rendered, "媒体条件不能丢"
    assert ".page{break-after:page}" in rendered
    assert '@import "sub.css"' not in rendered


def test_srcset_candidates_are_all_inlined(tmp_path):
    one = b"one"
    two = b"two"
    html = '<img src="a.png" srcset="a.png 1x, b.png 2x">'
    proj = _proj(tmp_path, "minigames/board.html", html,
                 {"minigames/a.png": one, "minigames/b.png": two})
    stat, out = _single(proj, tmp_path)
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    html_part = unquote(rendered)
    assert "srcset=" in html_part
    assert html_part.count("data:image/png;base64,") >= 2


def test_root_relative_ref_resolves_from_project_root(tmp_path):
    html = '<script src="/minigames/tools/x.js"></script>'
    proj = _proj(tmp_path, "minigames/jump/index.html", html,
                 {"minigames/tools/x.js": "var rootRef = 1;"})
    stat, out = _single(proj, tmp_path)
    assert not stat.get("unsupported"), stat.get("unsupported")
    assert "var rootRef = 1;" in out.read_text(encoding="utf-8")


def test_parent_ref_stays_inside_root(tmp_path):
    html = '<script src="../lib/y.js"></script>'
    proj = _proj(tmp_path, "minigames/jump/index.html", html,
                 {"minigames/lib/y.js": "var parentRef = 2;"})
    stat, out = _single(proj, tmp_path)
    assert not stat.get("unsupported"), stat.get("unsupported")
    assert "var parentRef = 2;" in out.read_text(encoding="utf-8")


def test_ref_escaping_root_fails_loudly(tmp_path):
    html = '<script src="../../../outside.js"></script>'
    proj = _proj(tmp_path, "minigames/jump/index.html", html)
    stat, _ = _single(proj, tmp_path)
    assert stat.get("unsupported"), "跑出作品目录的引用必须明确失败"
    assert "跑出了作品目录" in str(stat["unsupported"])


def test_module_import_graph_is_flattened(tmp_path):
    html = '<script type="module" src="main.js"></script>'
    assets = {
        "minigames/main.js": 'import { a } from "./a.js"; console.log(a);',
        "minigames/a.js": 'import { b } from "./b.js"; export const a = b + 1;',
        "minigames/b.js": "export const b = 2;",
    }
    proj = _proj(tmp_path, "minigames/board.html", html, assets)
    stat, out = _single(proj, tmp_path)
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    assert 'from "./a.js"' not in rendered, "相对 import 必须被换掉"
    assert 'from "./b.js"' not in rendered, "链式依赖也要换掉"

    text = rendered
    for _ in range(2):  # main → a → b 两层 data URI
        m = re.search(r"data:text/javascript;base64,([A-Za-z0-9+/=]+)", text)
        assert m, "模块没有摊成 data: URI"
        text = base64.b64decode(m.group(1)).decode("utf-8")
    assert "export const b = 2;" in text, "最深处那个模块也要真的在里面"


def test_module_bare_package_import_is_reported(tmp_path):
    html = '<script type="module">import * as THREE from "three";</script>'
    proj = _proj(tmp_path, "minigames/board.html", html)
    stat, _ = _single(proj, tmp_path)
    assert stat.get("unsupported"), "包名 import 不能被静默放过"
    assert "包名" in str(stat["unsupported"])


def test_module_cycle_is_reported(tmp_path):
    html = '<script type="module" src="a.js"></script>'
    assets = {
        "minigames/a.js": 'import "./b.js"; export const a = 1;',
        "minigames/b.js": 'import "./a.js"; export const b = 1;',
    }
    proj = _proj(tmp_path, "minigames/board.html", html, assets)
    stat, _ = _single(proj, tmp_path)
    assert stat.get("unsupported"), "成环模块摊不平，必须明确失败"
    assert "成环" in str(stat["unsupported"])


def test_folder_entry_works_in_single_file(tmp_path):
    html = ('<link rel="stylesheet" href="style.css">'
            '<script src="game.js"></script><img src="shot.png">')
    assets = {
        "minigames/jump/style.css": ".jump{color:#333}",
        "minigames/jump/game.js": "var jump = 3;",
        "minigames/jump/shot.png": b"\x89PNGshot",
    }
    proj = _proj(tmp_path, "minigames/jump/", html, assets)
    stat, out = _single(proj, tmp_path)
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    assert ".jump{color:#333}" in rendered
    assert "var jump = 3;" in rendered
    assert "data:image/png;base64," in rendered


def test_web_pack_copies_module_dependencies(tmp_path):
    proj = _proj(tmp_path, "minigames/board.html",
                 '<script type="module" src="main.js"></script>',
                 {"minigames/main.js": 'import "./dep/one.js";',
                  "minigames/dep/one.js": "export const one = 1;"})
    out_dir = tmp_path / "web"
    webpack.build_web(str(proj), str(out_dir), title="网页包")
    assert (out_dir / "minigames" / "main.js").is_file()
    assert (out_dir / "minigames" / "dep" / "one.js").is_file(), \
        "网页包也得把模块依赖拷全，否则 404"

