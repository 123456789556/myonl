# -*- coding: utf-8 -*-
"""P465：网页端台词富文本。

桌面端 P462 认了 `<b>…</b>`，网页端原来一个富文本解析都没有——`myonl-core.js` 里
`RICH_TAG_NAMES` 只用来让插值别把标签当变量吃，台词本身照样带着标签画到 canvas 上。
这里把 core 的解析固定下来，并与 engine/richtext.py 对拍，防止两端各说一套。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

import pytest

from engine import richtext

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")

pytestmark = [pytest.mark.unit]

CASES = [
    "<b>供电已恢复</b>",
    "{b}甲{/b}<i>乙</i>",
    '<color=#ff6666>红</color>普通',
    "<size=40>大</size>",
    "<size=200>大</size>",          # 越界按原文
    "<span>文字</span>",            # 未知名按原文
    "1 < 2 且 a<b",
    "<b>甲<i>乙</i>丙</b>",
    "<b>未闭合",
    "",                             # 空串
    "<b></b>",                      # 只有标签
]


def _run(script: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [NODE, os.path.join(ROOT, "tools", script)],
        input=stdin, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )


@pytest.mark.skipif(NODE is None, reason="这台机器没有 node")
def test_node_selftest_passes():
    r = _run("_richtext_node.js")
    assert r.returncode == 0, r.stdout[-800:] + r.stderr[-800:]
    assert "全过" in r.stdout


@pytest.mark.skipif(NODE is None, reason="这台机器没有 node")
def test_strip_matches_python():
    r = _run("_richtext_strip.js", json.dumps(CASES, ensure_ascii=False))
    assert r.returncode == 0, r.stderr[-800:]
    js = json.loads(r.stdout)
    py = [richtext.strip(c) for c in CASES]
    assert js == py, "\n".join(
        f"{c!r}: js={a!r} py={b!r}" for c, a, b in zip(CASES, js, py) if a != b)


def test_strip_used_by_player_wrap():
    """播放器折行前必须先去标签，否则标签会被算进可见字符、行宽也按标签算。"""
    src = open(os.path.join(ROOT, "web", "myonl-player.js"), encoding="utf-8").read()
    assert "wrap(CORE.stripRich(state.say.text" in src
    assert "wrap(CORE.stripRich(ev.text)" in src
    assert "CORE.richLines(say.text" in src


def test_core_exports_richtext():
    src = open(os.path.join(ROOT, "web", "myonl-core.js"), encoding="utf-8").read()
    assert "parseRich: parseRich" in src
    assert "stripRich: stripRich" in src
    assert "richLines: richLines" in src