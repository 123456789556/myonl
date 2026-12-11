"""P509：界面里两条回归线（点一次就中招的那种）。

1. 角色库「角色」按钮以前是 `addEventListener("click", open)`，而
   `open(name)` 的第一个参数会被当成「要选中的角色名」写进角色表。
   点一下按钮，event 就变成名字，列表里立刻多出一个
   `[object PointerEvent]` 空角色 —— 用户再点一次「保存」，这份垃圾
   就落进 characters.json。桌面/手机、工具条/场景页头/素材面板三个入口都有。

2. 素材卡缩略图以前 `height:auto + max-height:172px`：背景图 16:9 只有 67px 高，
   立绘 1:2 顶到 172px，同一个网格里卡高差一倍，立绘那行右边空一大片。

两条都靠源码契约锁住，改回去就红。
"""
import re

import pytest

pytestmark = [pytest.mark.unit]

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
CHARS = ROOT / "editor" / "editor_characters.js"
WORKBENCH = ROOT / "editor" / "css" / "10-workbench.css"


def test_角色库入口不把事件对象当名字():
    src = CHARS.read_text(encoding="utf-8")
    # 裸绑 quit 掉：任何 addEventListener("click", open) 都会把 PointerEvent 塞进 open()
    assert not re.search(r'addEventListener\("click",\s*open\)', src)
    # open() 自己也得挡：调用方哪天又写成裸绑，也不能污染数据
    assert 'typeof name !== "string"' in src
    assert 'typeof nm !== "string"' in src


def test_素材卡缩略框固定等高():
    css = WORKBENCH.read_text(encoding="utf-8")
    line = next((l for l in css.splitlines() if l.startswith(".asset-card img {")), "")
    assert line, "找不到 .asset-card img 规则"
    assert "height: 118px" in line
    assert "max-height" not in line
    assert "height: auto" not in line


def test_素材卡占位框也是固定高():
    css = WORKBENCH.read_text(encoding="utf-8")
    line = next((l for l in css.splitlines() if l.startswith(".asset-card .ph {")), "")
    assert line, "找不到 .asset-card .ph 规则"
    assert "height: 118px" in line
    assert "aspect-ratio" not in line
