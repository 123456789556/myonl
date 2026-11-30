# -*- coding: utf-8 -*-
"""P292 契约：窄桌面的「列表 + 表单」必须还能读。

背景：1024×768 是笔记本/远程桌面最常见的「半屏」尺寸。实测这里横排只剩
236px 的列表 + **45px** 的表单——表单里的输入框被挤到 5px 宽，等于不能编辑。
像素基线覆盖不到它（基线只有 1280 桌面），所以坏了没人发现。

本轮做了两件事，各有一条守护：
1. `editor.css` 在 ≤1100px 的桌面壳上把 `.scene-body` 改成上下排（列表限高 38%，表单拿满整栏）；
2. `tools/ui_probe/layout_audit.py` 把「一栏多宽才算读得了」变成可跑的阈值检查
   （表单 ≥240 / 列表 ≥160 / 左右栏不重叠 / 不横向溢出）。
"""
from pathlib import Path

from tests._editor_css import editor_css_text

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parent.parent
CSS = editor_css_text()
AUDIT = ROOT / "tools" / "ui_probe" / "layout_audit.py"


def test_narrow_desktop_stacks_scene_body():
    css = CSS
    # 规则存在、且只在桌面壳生效（平板/手机走 html.m-shell，不许被这条覆盖）
    assert "@media (max-width: 1100px)" in css
    assert "html:not(.m-shell) .scene-body { flex-direction: column; }" in css
    assert "max-height: 38%" in css
    # 反面：不许有人把它写成不分端就上下排（那会把平板的两栏也拆掉）
    assert "html:not(.m-shell) .scene-body .scene-list" in css


def test_layout_audit_keeps_readable_thresholds():
    src = AUDIT.read_text(encoding="utf-8")
    assert "MIN_FORM = 240" in src
    assert "MIN_LIST = 160" in src
    assert "scrollWidth" in src          # 横向溢出也要管
    assert "(1024, 768)" in src           # 就是被这条抓出来的那一档，必须留在清单里
    assert "return 1" in src              # 红了要退出码 1，不能只打印
