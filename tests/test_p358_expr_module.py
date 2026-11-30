"""P358：表达式求值器从 core 拆出后，四条链路必须都还认它。"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "web" / "myonl-core.js"
EXPR = ROOT / "web" / "myonl-expr.js"

pytestmark = [pytest.mark.unit]


def test_core_only_calls_expr_module() -> None:
    core = CORE.read_text(encoding="utf-8")
    assert 'require("./myonl-expr")' in core
    assert "root.MYONLExpr" in core
    assert "function evalExpr" not in core
    assert "function exprTokens" not in core


def test_expr_module_evals_without_eval() -> None:
    src = EXPR.read_text(encoding="utf-8")
    assert "function evalExpr" in src
    assert "eval(" not in src
    assert "new Function" not in src


@pytest.mark.skipif(not shutil.which("node"), reason="本机没有 node")
def test_expr_module_node_roundtrip() -> None:
    node = shutil.which("node")
    code = (
        "const E=require('./web/myonl-expr.js');"
        "const ok=[E.evalExpr('1+2*3',{})===7,"
        "E.evalExpr('name==\"雨\" and score>=2',{score:2,name:'雨'})===true,"
        "E.evalExpr('a+b',{a:'雨',b:'声'})==='雨声'];"
        "if(!ok.every(Boolean)){console.error(ok);process.exit(1)}"
    )
    r = subprocess.run([node, "-e", code], cwd=str(ROOT), capture_output=True,
                       text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr


def test_webpack_loads_expr_before_core() -> None:
    from engine import webpack

    html = webpack._TEMPLATE if hasattr(webpack, "_TEMPLATE") else ""
    if not html:
        src = (ROOT / "engine" / "webpack.py").read_text(encoding="utf-8")
        html = src
    assert 'src="myonl-expr.js"' in html
    assert html.index('src="myonl-expr.js"') < html.index('src="myonl-core.js"')
