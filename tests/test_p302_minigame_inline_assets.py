"""P302：单文件成品里的小游戏入口，把引用的 css / js / 图片真正内联进去。

P294 起单文件已经把入口 html 整段塞进 srcdoc，但只是原文：html 旁边的 js/css/图片
在单文件里根本不存在，srcdoc 一加载就 404。本轮在打包器侧把三类项目内相对引用
收进 html 本身：
1. <link rel="stylesheet"> → <style>…</style>；
2. <script src> → <script>…</script>，type 属性（含 type="module"）原样保留；
3. <img src> → data:<MIME>;base64,…，扩展名不在 MIME 表里就不动。

判得保守：外链 / 协议相对 / 根路径 / 锚点 / data: / 含 .. 的路径一律留原样；
判定可内联但文件读不到 → 整条失败写进 unsupported，不静默跳过。体积按内联后
utf-8 字节数卡两道上限（单个 256 KB、合计 2048 KB）。
"""
from __future__ import annotations

import base64
import json

import pytest

from engine import webpack

pytestmark = [pytest.mark.unit]

SCRIPT = "@label start\n@minigame 小棋盘\n@ 完了。\n@end\n"


def _write_proj(tmp_path, entry, html, assets=None):
    """自建最小工程：script.gal + config.json + 入口 html，assets 是 {相对路径: 字节/文本}。"""
    proj = tmp_path / "proj"
    (proj / "minigames").mkdir(parents=True)
    (proj / "script.gal").write_text(SCRIPT, encoding="utf-8")
    (proj / "config.json").write_text(
        json.dumps({"minigames": {"小棋盘": {"entry": entry, "title": "小棋盘"}}},
                   ensure_ascii=False), encoding="utf-8")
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


def test_css_is_inlined_into_style_tag(tmp_path):
    html = ('<link rel="stylesheet" href="style.css">'
            '<body><p>hi</p></body>')
    proj = _write_proj(tmp_path, "minigames/board.html", html,
                       {"minigames/style.css": ".board{color:#222}"})
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="css 内联")
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    assert "<style>.board{color:#222}</style>" in rendered
    assert '<link rel="stylesheet"' not in rendered, "原 link 标签必须被换掉"


def test_script_is_inlined_and_module_type_kept(tmp_path):
    html = ('<script type="module" src="game.js"></script>'
            '<script src="plain.js"></script>')
    assets = {
        "minigames/game.js": "const tick = () => 1;",
        "minigames/plain.js": "var plain = 2;",
    }
    proj = _write_proj(tmp_path, "minigames/board.html", html, assets)
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="脚本内联")
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    assert "const tick = () => 1;" in rendered
    assert "var plain = 2;" in rendered
    assert 'src="game.js"' not in rendered
    assert 'src="plain.js"' not in rendered
    # 内部函数口径：type="module" 必须原样留在标签上，不许被降级成普通脚本
    new_html, _, why = webpack._inline_minigame_page(
        str(proj), "minigames/board.html", html, webpack.MINIGAME_TOTAL_BYTES)
    assert why == ""
    assert 'type="module"' in new_html, "模块脚本的 type 不许被丢掉"
    assert "const tick = () => 1;" in new_html
    assert 'src="game.js"' not in new_html


def test_image_src_becomes_data_uri(tmp_path):
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c636000000200010005a8e36a0000000049454e44ae426082")
    html = '<img src="tile.png" alt="格">'
    proj = _write_proj(tmp_path, "minigames/board.html", html,
                       {"minigames/tile.png": png})
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="图片内联")
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    assert "data:image/png;base64," in rendered
    assert base64.b64encode(png).decode("ascii") in rendered
    assert 'src="tile.png"' not in rendered


def test_external_and_dotdot_refs_are_left_alone(tmp_path):
    html = ('<link rel="stylesheet" href="https://cdn.example.com/site.css">'
            '<script src="../escape/evil.js"></script>'
            '<img src="//cdn.example.com/logo.png">'
            '<a href="#section">锚点</a>')
    proj = _write_proj(tmp_path, "minigames/board.html", html)
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="外链不动")
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    # 成品里 pack 是 JSON 转义过的，引号被转义；断言引用串本身还在即可
    assert "https://cdn.example.com/site.css" in rendered
    assert "../escape/evil.js" in rendered
    assert "//cdn.example.com/logo.png" in rendered
    assert "#section" in rendered


def test_oversize_entry_is_dropped_with_readable_reason(tmp_path):
    # 内联后正文就要超过单个 256 KB：入口里塞一个引用大 js 的 html
    big_js = "var x = 1;\n" * 40000  # 远大于 256 KB
    html = '<script src="big.js"></script>'
    proj = _write_proj(tmp_path, "minigames/board.html", html,
                       {"minigames/big.js": big_js})
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="超限")
    reasons = stat.get("unsupported", [])
    assert any("超过单文件内联上限" in r for r in reasons), reasons
    assert any("256" in r and "2048" in r for r in reasons), reasons
    rendered = out.read_text(encoding="utf-8")
    assert "big.js" not in rendered, "超限条目不该把引用留在成品里"
    assert '"entry":""' in rendered


def test_missing_referenced_file_fails_whole_entry(tmp_path):
    html = '<img src="tile.png">'
    # 只建入口 html，tile.png 故意不拷进去
    proj = _write_proj(tmp_path, "minigames/board.html", html)
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="缺文件")
    reasons = stat.get("unsupported", [])
    assert any("tile.png" in r for r in reasons), reasons
    # 内部函数同一口径：整条判失败，原 html 不换，原因里带文件名
    new_html, size, why = webpack._inline_minigame_page(
        str(proj), "minigames/board.html", html, webpack.MINIGAME_TOTAL_BYTES)
    assert why and "tile.png" in why
    assert new_html == html and size == 0


def test_inline_function_directly_skips_unknown_extension_img(tmp_path):
    """扩展名不在 MIME 表里的 img 原样不动；直接调内部函数也走同一口径。"""
    tmp_root = tmp_path / "web"
    tmp_root.mkdir()
    (tmp_root / "minigames").mkdir()
    (tmp_root / "minigames" / "board.html").write_text(
        '<img src="note.txt">', encoding="utf-8")
    (tmp_root / "minigames" / "note.txt").write_text("hi", encoding="utf-8")
    new_html, size, why = webpack._inline_minigame_page(
        str(tmp_root), "minigames/board.html", '<img src="note.txt">',
        webpack.MINIGAME_TOTAL_BYTES)
    assert why == ""
    assert 'src="note.txt"' in new_html, "不认的扩展名不转 data URI，留原样"
    assert size == len(new_html.encode("utf-8"))


def test_subdir_ref_with_dot_prefix_resolves_against_entry_dir(tmp_path):
    """子目录引用和 ./ 前缀都按入口 html 所在目录解析，不相对包根。"""
    html = ('<link rel="stylesheet" href="./css/style.css">'
            '<script src="js/game.js"></script>')
    assets = {
        "minigames/css/style.css": ".sub{display:block}",
        "minigames/js/game.js": "const sub = 9;",
    }
    proj = _write_proj(tmp_path, "minigames/board.html", html, assets)
    out = tmp_path / "one.html"
    stat = webpack.build_single(str(proj), str(out), title="子目录引用")
    assert not stat.get("unsupported"), stat.get("unsupported")
    rendered = out.read_text(encoding="utf-8")
    assert ".sub{display:block}" in rendered
    assert "const sub = 9;" in rendered


def test_link_media_attribute_survives_inlining(tmp_path):
    """media 必须跟着搬进 <style>：print 样式内联成裸 <style> 就成了全局生效，排版被改坏。"""
    html = '<link rel="stylesheet" href="print.css" media="print">'
    proj = _write_proj(tmp_path, "minigames/board.html", html,
                       {"minigames/print.css": ".p{color:#000}"})
    new_html, _, why = webpack._inline_minigame_page(
        str(proj), "minigames/board.html", html, webpack.MINIGAME_TOTAL_BYTES)
    assert why == ""
    assert '<style media="print">.p{color:#000}</style>' in new_html


def test_non_stylesheet_link_is_left_alone(tmp_path):
    """icon / preconnect 这类 link 塞进 <style> 是错的，必须原样留着。"""
    html = '<link rel="icon" href="fav.ico"><link rel="stylesheet" href="style.css">'
    proj = _write_proj(tmp_path, "minigames/board.html", html,
                       {"minigames/style.css": ".x{}"})
    new_html, _, why = webpack._inline_minigame_page(
        str(proj), "minigames/board.html", html, webpack.MINIGAME_TOTAL_BYTES)
    assert why == ""
    assert '<link rel="icon" href="fav.ico">' in new_html
    assert "<style>.x{}</style>" in new_html


def test_script_body_with_literal_close_tag_does_not_break_tag(tmp_path):
    """脚本正文里出现字面 </script> 会把外层标签截断，内联时必须挡住。"""
    html = '<script src="draw.js"></script>'
    js = 'document.write("</script>");'
    proj = _write_proj(tmp_path, "minigames/board.html", html,
                       {"minigames/draw.js": js})
    new_html, _, why = webpack._inline_minigame_page(
        str(proj), "minigames/board.html", html, webpack.MINIGAME_TOTAL_BYTES)
    assert why == ""
    # 只有内联标签自己那一个闭合标签；正文里的那个必须被改写
    assert new_html.count("</script>") == 1, new_html
    assert "<\\/script" in new_html
