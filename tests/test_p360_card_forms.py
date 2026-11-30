# -*- coding: utf-8 -*-
"""P360：卡片视图补 5 条指令表单；小游戏打包递归展开 CSS @import。

两条都是「文档里写了半实现」的缺口，不靠界面截图，直接测生成契约：
1. `@voice/@cg/@fg/@camera/@transition` 在卡片视图能建、能改、能回写文本；
2. 小游戏文件夹里 `css/main.css` 再 `@import "sub/b.css"` 时，子 css 和
   它自己的 `url(../img/x.png)` 都要按 css 所在目录换成 data URI。
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from engine.parser import dump_text, parse_text

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
CARD = ROOT / "editor" / "editor_card_view.js"
OPS = ROOT / "editor" / "editor_card_ops.js"
UTILS = ROOT / "editor" / "editor_utils.js"
MG = ROOT / "editor" / "mg_pack.js"
INDEX = ROOT / "editor" / "index.html"


def test_card_view_has_five_more_ops() -> None:
    card = CARD.read_text(encoding="utf-8")
    ops = OPS.read_text(encoding="utf-8")
    for op in ("voice", "cg", "fg", "camera", "transition"):
        assert f'["{op}",' in card, f"ADD_TYPES 缺 {op}"
        assert f'case "{op}"' in ops, f"表单/回写缺 {op}"
    assert "window.MyonlEditorCardOps" in card and "build, apply, defaultInstr" in ops


def test_card_view_keeps_camera_args_in_sync() -> None:
    src = OPS.read_text(encoding="utf-8")
    assert 'ins.args = [g("camDir").value, num(g("camSecs").value)]' in src
    assert 'ins.args = [num(g("camFrom").value), num(g("camTo").value)]' in src
    assert 'ins.args = [num(g("camSecs").value), num(g("camAmp").value)]' in src
    assert ': [g("trDir").value, num(g("trSecs").value)];' in src


def test_card_ops_loaded_before_card_view() -> None:
    html = INDEX.read_text(encoding="utf-8")
    assert '<script src="/editor_card_ops.js?v=p360"></script>' in html
    assert html.index("/editor_card_ops.js") < html.index("/editor_card_view.js")
    route = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")
    assert '"/editor_card_ops.js"' in route


def test_summary_covers_new_ops() -> None:
    src = UTILS.read_text(encoding="utf-8")
    for op in ("voice", "cg", "fg", "camera", "transition"):
        assert f'case "{op}"' in src, f"summaryOf 缺 {op}"


def test_five_ops_roundtrip_text() -> None:
    prog = [
        {"op": "say", "char": "林晚", "text": "你好。"},
        {"op": "voice", "sound": "voice.mp3"},
        {"op": "cg", "name": "cg_01"},
        {"op": "fg", "name": "无", "x": 10, "y": -5, "alpha": 0.5},
        {"op": "camera", "kind": "zoom", "args": [1, 1.2]},
        {"op": "transition", "kind": "wipe", "args": ["左", 0.6]},
    ]
    text = dump_text(prog)
    assert "@voice voice.mp3" in text
    assert "@cg cg_01" in text
    assert "@fg 无 x=10 y=-5 alpha=0.5" in text
    assert "@camera zoom 1 1.2" in text
    assert "@transition wipe 左 0.6" in text
    back = parse_text(text)
    assert [i["op"] for i in back] == ["say", "voice", "cg", "fg", "camera", "transition"]


@pytest.mark.skipif(not shutil.which("node"), reason="本机没有 node")
def test_mg_pack_expands_css_import_and_relative_url() -> None:
    code = r"""
global.window = {};
global.FileReader = class {
  readAsText(f){ this.result = f.content; this.onload(); }
  readAsDataURL(f){ this.result = "data:text/plain;base64," +
    Buffer.from(f.content || "").toString("base64"); this.onload(); }
};
require("./editor/mg_pack.js");
const files = [
  {webkitRelativePath:"g/index.html", content:'<html><head><link rel="stylesheet" href="css/main.css"></head><body><img src="img/a.png" srcset="img/a.png 2x"></body></html>'},
  {webkitRelativePath:"g/css/main.css", content:'@import "sub/b.css"; body{background:url(../img/a.png)}'},
  {webkitRelativePath:"g/css/sub/b.css", content:'.b{background:url(../../img/b.png)}'},
  {webkitRelativePath:"g/img/a.png", content:"A"},
  {webkitRelativePath:"g/img/b.png", content:"B"}
];
window.MYONLMG.inline(files).then(function (html) {
  const ok = html.indexOf("@import") < 0 &&
             html.indexOf("url('data:text/plain;base64,QQ==") >= 0 &&
             html.indexOf("url('data:text/plain;base64,Qg==") >= 0 &&
             html.indexOf('src="data:text/plain;base64,QQ=="') >= 0 &&
             html.indexOf("srcset") < 0 &&
             window.MYONLMG.lastWarnings.some(function (w) { return w.indexOf("srcset") === 0; });
  console.log(JSON.stringify({ok: ok, html: html, warn: window.MYONLMG.lastWarnings}));
  if (!ok) process.exit(1);
}).catch(function (e) { console.error(e); process.exit(1); });
"""
    out = subprocess.run(
        [shutil.which("node") or "node", "-e", code],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=30,
    )
    assert out.returncode == 0, out.stderr
    data = json.loads(out.stdout)
    assert data["ok"] is True
    assert "css/sub/b.css" not in data["html"]
