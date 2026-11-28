"""P305 复核补测：主用例没盖到的边界，逐条钉住当前实测行为。

本文件是独立复核轮新增，不改 tests/test_p305_minigame_deep_inline.py。
覆盖：省略扩展名模块依赖进网页包、根路径/`..` 组合穿越、CSS @import 成环、
`export * from`、UTF-8 BOM 模块、混了 data URI 的 srcset、包名 import 在列举阶段不崩。
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from engine import minigame_inline as mi
from engine import webpack

pytestmark = [pytest.mark.unit]

SCRIPT = "@label start\n@minigame 小棋盘\n@ 完了。\n@end\n"


def _proj(tmp_path, entry, html, assets=None):
    proj = tmp_path / "proj"
    (proj / "minigames").mkdir(parents=True)
    (proj / "script.gal").write_text(SCRIPT, encoding="utf-8")
    cfg = {"minigames": {"小棋盘": {"entry": entry, "title": "小棋盘"}}}
    (proj / "config.json").write_text(
        json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    entry_path = proj / entry.replace("/", "\\")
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


def test_web_pack_copies_omitted_extension_module(tmp_path):
    """拷贝阶段也要补 .js/.mjs：`import "./a"` 的 a.js 漏拷会在网页包里 404。"""
    proj = _proj(tmp_path, "minigames/board.html",
                 '<script type="module" src="main.js"></script>',
                 {"minigames/main.js": 'import "./a";',
                  "minigames/a.js": "export const a = 1;"})
    out_dir = tmp_path / "web"
    webpack.build_web(str(proj), str(out_dir), title="网页包")
    assert (out_dir / "minigames" / "main.js").is_file()
    assert (out_dir / "minigames" / "a.js").is_file(), \
        "省略扩展名的模块依赖必须按 .js 补全后拷进网页包"


def test_resolve_ref_rejects_root_and_parent_traversal():
    """根路径拼 `..`、多层 `..` 最终跑出根的，必须解析成空串（明确失败）。"""
    base = "minigames/jump/index.html"
    assert mi.resolve_ref("root", base, "/../../etc/passwd") == ""
    assert mi.resolve_ref("root", base, "/./../secret.js") == ""
    assert mi.resolve_ref("root", base, "../../../outside.js") == ""
    assert mi.resolve_ref("root", base, "..\\..\\..\\outside.js") == ""
    # 仍在根内的 `..` 允许：从 minigames/jump 回到 minigames/lib
    assert mi.resolve_ref("root", base, "../lib/y.js") == "minigames/lib/y.js"


def test_css_import_cycle_is_reported(tmp_path):
    """两张 CSS 互相 @import：单文件摊不平，必须按「成环」+ 环链明确失败，不能死循环跑完。"""
    html = '<link rel="stylesheet" href="a.css">'
    assets = {
        "minigames/a.css": '@import "b.css";\n.a{}',
        "minigames/b.css": '@import "a.css";\n.b{}',
    }
    proj = _proj(tmp_path, "minigames/board.html", html, assets)
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="CSS 成环")
    assert stat.get("unsupported"), "CSS 成环必须明确失败，不能静默塞半成品"
    why = str(stat["unsupported"])
    assert "成环" in why, why
    assert "a.css" in why and "b.css" in why


def test_export_star_from_is_flattened(tmp_path):
    """`export * from "./x.js"` 也算静态依赖，要一起摊成 data: 模块。"""
    html = '<script type="module" src="main.js"></script>'
    assets = {
        "minigames/main.js": 'export * from "./x.js";',
        "minigames/x.js": "export const x = 3;",
    }
    proj = _proj(tmp_path, "minigames/board.html", html, assets)
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="export star")
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    assert 'from "./x.js"' not in rendered
    m = __import__("re").search(r"data:text/javascript;base64,([A-Za-z0-9+/=]+)", rendered)
    assert m, "x.js 必须被摊成 data: URI"
    payload = base64.b64decode(m.group(1)).decode("utf-8")
    assert "export const x = 3;" in payload


def test_module_with_utf8_bom_bundles_without_crash(tmp_path):
    """带 UTF-8 BOM 的模块不能崩；BOM 必须剥掉，不进内联正文 / data URI。"""
    js = ("﻿var x = 1;\nexport const a = x;\n").encode("utf-8")
    html = '<script type="module" src="main.js"></script>'
    proj = _proj(tmp_path, "minigames/board.html", html,
                 {"minigames/main.js": js})
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="BOM 模块")
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    assert "var x = 1;" in rendered
    assert "﻿" not in rendered, "BOM 字符不能留在成品正文里"
    # 工程原件磁盘上的 BOM 不动
    raw = (proj / "minigames" / "main.js").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")


def test_srcset_mixed_with_data_uri_still_inlines_local(tmp_path):
    """混了手写 data URI 时，本地候选照常内联；data URI 原样保留、候选顺序不乱。"""
    png_a = b"\x89PNG\r\n\x1a\nAAA"
    png_b = b"\x89PNG\r\n\x1a\nBBB"
    html = ('<img src="a.png" '
            'srcset="a.png 1x, data:image/png;base64,AAAA 2x, b.png 3x">')
    proj = _proj(tmp_path, "minigames/board.html", html,
                 {"minigames/a.png": png_a, "minigames/b.png": png_b})
    new_html, _, why = webpack._inline_minigame_page(
        str(proj), "minigames/board.html", html, webpack.MINIGAME_TOTAL_BYTES)
    assert why == ""
    assert "data:image/png;base64,AAAA" in new_html, "手写 data URI 不能被改坏"
    # a / b 两张本地图都得进 data URI
    b64_a = base64.b64encode(png_a).decode()
    b64_b = base64.b64encode(png_b).decode()
    assert b64_a in new_html and b64_b in new_html
    assert "a.png" not in new_html and "b.png" not in new_html
    # 顺序按 srcset 属性内的候选：本地 a → 手写 data → 本地 b
    import re
    m = re.search(r'srcset="([^"]*)"', new_html)
    assert m
    cands = re.split(r",\s+", m.group(1))
    assert len(cands) == 3
    assert b64_a in cands[0]
    assert cands[1] == "data:image/png;base64,AAAA 2x"
    assert b64_b in cands[2]


def test_import_inside_string_is_not_rewritten(tmp_path):
    """字符串字面量里的 import(...) 不能被当成真依赖改写，也不能被算进 refs。"""
    html = '<script type="module" src="main.js"></script>'
    main_js = 'import "./real.js";\nconst note = "do not import(\'./a.js\')";\n'
    proj = _proj(tmp_path, "minigames/board.html", html,
                 {"minigames/main.js": main_js,
                  "minigames/real.js": "export const r = 1;",
                  "minigames/a.js": "export const a = 2;"})
    refs = mi.local_refs("minigames/board.html", html, str(proj))
    assert "minigames/a.js" not in refs, "字符串里的说明符不能算依赖"
    assert "minigames/real.js" in refs
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="字符串里的 import")
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    assert "do not import('./a.js')" in rendered, "字符串必须原样保留"
    assert "export const a = 2;" not in rendered, "a.js 不该被摊进来"
    import re
    m = re.search(r"data:text/javascript;base64,([A-Za-z0-9+/=]+)", rendered)
    assert m, "real.js 必须被摊成 data: URI"
    payload = base64.b64decode(m.group(1)).decode("utf-8")
    assert "export const r = 1;" in payload


def test_import_inside_comment_is_not_rewritten(tmp_path):
    """行注释 / 块注释里的 from "./b.js" 不改写、不列依赖。"""
    html = '<script type="module" src="main.js"></script>'
    main_js = ('// import "./b.js";\n'
               '/* from "./c.js" */\n'
               'export const v = 1;\n')
    proj = _proj(tmp_path, "minigames/board.html", html,
                 {"minigames/main.js": main_js,
                  "minigames/b.js": "export const b = 2;",
                  "minigames/c.js": "export const c = 3;"})
    refs = mi.local_refs("minigames/board.html", html, str(proj))
    assert "minigames/b.js" not in refs
    assert "minigames/c.js" not in refs
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="注释里的 import")
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    # 成品 pack 是 JSON 转义过的，引号被转义；只查说明符路径本体
    assert "./c.js" in rendered, "注释文本必须原样保留"
    assert "export const b = 2;" not in rendered
    assert "export const c = 3;" not in rendered


def test_local_refs_bare_package_does_not_raise(tmp_path):
    """列举依赖阶段遇到包名 import 不能崩；读不到文件就跳过，单文件内联阶段才报包名。"""
    html = '<script type="module" src="main.js"></script>'
    proj = _proj(tmp_path, "minigames/board.html", html,
                 {"minigames/main.js": 'import * as THREE from "three";'})
    refs = mi.local_refs(
        "minigames/board.html", html, str(proj))
    assert isinstance(refs, list)
