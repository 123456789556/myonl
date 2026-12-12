# -*- coding: utf-8 -*-
"""P510：运行日志页（手机 ⋯ 菜单里那一项）。

守的是「接线」，不是像素：文件在不在、路由注册了没有、脚本挂到 index.html 没有、
手机菜单里有没有这一项、环形缓冲有没有上限。像素由 `_tmp/m10_log.py` 的实测截图负责。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = [pytest.mark.unit]


def _read(p: str) -> str:
    return (ROOT / p).read_text(encoding="utf-8")


def test_日志脚本与页面骨架都在():
    js = _read("editor/editor_log.js")
    html = _read("editor/index.html")
    assert "var CAP = 200;" in js, "环形缓冲要有上限，日志不是账本"
    assert "window.MYLog = " in js
    # index.html 已经顶到 599 行（目标 <600），骨架由脚本 ensureDom 自己建
    assert 'm.id = "logModal";' in js and 'id="mlogList"' in js
    assert html.count("<!-- 新建章节弹窗 -->") == 1, "入口里别重复插同一段"
    assert 'src="/editor_log.js' in html


def test_脚本能被服务端服务到():
    """404 过一次：路由表不注册，文件在磁盘上也取不到。"""
    assert '"/editor_log.js"): "_serve_js"' in _read("engine/editor.py")


def test_样式挂在根样式的import链上():
    assert "/css/60-log.css" in _read("editor/editor.css")
    css = _read("editor/css/60-log.css")
    assert ".mlog .mlog-list" in css
    # 矮横屏（844×390）里弹窗只剩 300 上下，列表要跟着收
    assert "@media (max-height: 520px)" in css


def test_手机菜单里有一项运行日志():
    mob = _read("editor/mobile/editor_mobile.js")
    assert '"运行日志"' in mob
    assert "MYLog.open()" in mob


def test_日志靠观察而不是改老代码():
    """两条观察通道：dockLog（toast/运行请求都走它）与源码框的 input（打字停下就体检）。"""
    js = _read("editor/editor_log.js")
    assert "__mLogHook" in js, "包装 dockLog 要有幂等标记，重复加载不许套两层"
    assert 'getElementById("source")' in js
    assert "500" in js, "打字停下 500ms 再体检，按键过程中不跑"
