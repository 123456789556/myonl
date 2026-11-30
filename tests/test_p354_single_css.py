# -*- coding: utf-8 -*-
"""P354：单文件打包必须递归展开 CSS @import。

P352 把 editor.css / mobile.css 拆成 @import 组件后，打包器只内联了入口那 7 行
@import，生成的 editor-single.html 打开是裸 HTML。构建命令退出 0 只证明文件写出来了，
不证明样式在文件里。这里守两件事：
  1) 入口 CSS 展开后不再有 @import；
  2) 构建出的单文件真的带着主题变量和手机底栏样式。
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "build_editor_single.py"
EDITOR = ROOT / "editor"


def _build_mod():
    spec = importlib.util.spec_from_file_location("build_editor_single_p354", TOOL)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_entry_css_has_no_unexpanded_import() -> None:
    mod = _build_mod()
    for name in ("editor.css", "mobile.css"):
        body = mod._expand_css(EDITOR / name)
        assert "@import" not in body.lower(), "%s 展开后还有 @import" % name
        assert "/* ==== css/" in body, "%s 没有展开出任何组件" % name


def test_single_file_carries_real_css(tmp_path: Path) -> None:
    mod = _build_mod()
    out = tmp_path / "editor-single.html"
    info = mod.build(out)
    html = out.read_text(encoding="utf-8")
    assert info["bytes"] > 1_500_000, "单文件只有 %d 字节，样式多半没进来" % info["bytes"]
    assert not re.search(r"@import\s+(?:url\s*\(\s*)?['\"]", html), "单文件里还留着 @import，离线打开会 404"
    assert "--blue:" in html, "主题变量没进单文件"
    assert "html.m-shell" in html, "移动端壳层规则没进单文件"
    assert ".m-tabbar" in html, "手机底栏规则没进单文件"


def test_single_file_syncs_runtime_scripts(tmp_path: Path) -> None:
    """P357：HTML 同级的 expr/core/layout/player 必须跟 web/ 源同步，不能留上一次构建的旧内核。"""
    mod = _build_mod()
    out = tmp_path / "editor-single.html"
    info = mod.build(out)
    assert info["runtime"] == ["myonl-expr.js", "myonl-core.js", "myonl-layout.js", "myonl-player.js"]
    for name in info["runtime"]:
        copied = tmp_path / name
        assert copied.is_file(), "单文件目录少了运行时脚本 %s" % name
        assert copied.read_bytes() == (ROOT / "web" / name).read_bytes(), \
            "%s 还是旧版，离线包会拿旧内核跑" % name
    assert "function evalExpr" in (tmp_path / "myonl-expr.js").read_text(encoding="utf-8")
    assert "function evalExpr" not in (tmp_path / "myonl-core.js").read_text(encoding="utf-8")
