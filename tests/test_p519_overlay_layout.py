# -*- coding: utf-8 -*-
"""P519 验收：浮层布局收口（贴侧菜单 / 胶囊常驻列 / 全屏入口 / 浅皮面板）。

这一轮修的三件事都能用"文本契约 + 一处纯函数实跑"钉住：
  1. 浅皮面板整块变蓝 —— `colorOf()` 把皮肤色统一成 `rgb(...)` 之后，
     `hexA()` 只认 `#rrggbb`，一路掉进默认蓝兜底。纯函数用 node 实跑。
  2. 宽屏菜单要挂在右上 ☰ 下面、贴右缘；竖屏仍是底部抽屉。
  3. 常驻列从六颗散圆合成一条胶囊，并在支持全屏的设备上多一颗「全」。
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
PLAYER = ROOT / "web" / "myonl-player.js"

NODE_CHECK = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
function fn(name) {
  const i = src.indexOf('function ' + name + '(');
  if (i < 0) throw new Error('missing ' + name);
  const j = src.indexOf('\n  function ', i + 1);
  return src.slice(i, j);
}
eval(fn('colorOf') + '\n' + fn('hexA'));
const out = [
  hexA(colorOf([239, 243, 244], '#000000'), 0.97),
  hexA(colorOf('#eff3f4', '#000000'), 0.5),
  hexA('rgb(1,2,3)', 0.4),
];
console.log(JSON.stringify(out));
"""


def _src() -> str:
    return PLAYER.read_text(encoding="utf-8")


def _fn(src: str, name: str) -> str:
    start = src.index(f"function {name}(")
    nxt = src.index("\n  function ", start + 1)
    return src[start:nxt]


def test_颜色助手认三档写法():
    """皮肤色经 colorOf() 变成 rgb() 之后，hexA() 不能再回落成默认蓝。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("没装 node，跳过 JS 侧自检")
    proc = subprocess.run([node, "-e", NODE_CHECK, str(PLAYER)],
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert proc.returncode == 0, proc.stderr
    got = json.loads(proc.stdout)
    assert got[0] == "rgba(239,243,244,0.97)", "皮肤数组色要能带透明度"
    assert got[1] == "rgba(239,243,244,0.5)", "#rrggbb 也要能带透明度"
    assert got[2] == "rgba(1,2,3,0.4)", "rgb() 字符串要能带透明度"
    assert not any("14,99,156" in g for g in got), "不许再掉进默认蓝兜底"


def test_宽屏菜单挂在右上角菜单键下面():
    src = _src()
    panel = _fn(src, "menuPanel")
    assert "UI.view === \"menu\" && land" in panel, "只有菜单页走侧挂，子页仍居中"
    assert "menuRect()" in panel and "menuBtnSize()" in panel, "侧挂位置要跟 ☰ 对齐"
    assert "side ? L.viewW - w2" in panel, "侧挂贴右缘"
    assert "L.viewH - h - L.bottom" in panel, "竖屏仍是贴底抽屉（安全区）"


def test_常驻列合成一条胶囊():
    src = _src()
    orbit = _fn(src, "drawOrbit")
    assert "orbitItems()" in orbit, "有几颗由 orbitItems() 决定（全屏可多一颗）"
    assert "roundRect(px, py, pw, ph" in orbit, "整列共用一块底板"
    assert "orbitRect(i)" in orbit, "按钮几何仍按 order 排"
    # 旧画法是每颗自己画一个圆 + 一圈亮边，合列之后不该再留着
    assert "roundRect(r.x - 1, r.y - 1" not in orbit, "单颗圆底已被列底板取代"


def test_全屏入口只在支持时出现且不会误开面板():
    src = _src()
    assert "function toggleFullscreen(" in src
    assert "document.fullscreenElement" in src
    orbit = _fn(src, "orbitItems")
    assert "fsSupported()" in orbit and '["fs", "全"]' in orbit
    # 点击分派：fs 必须排在 openPanel(ctl) 前面，否则会开出一个不存在的面板
    tap = src[src.index("const ctl = gameCtrlHit(p);"):]
    tap = tap[:tap.index("if (ctl) return openPanel(ctl);")]
    assert 'ctl === "fs"' in tap and "toggleFullscreen()" in tap


def test_浮层打开时不画对话框():
    """面板再接近不透明，底下的台词仍会留 3% 灰影；暂停态干脆不画。"""
    src = _src()
    assert "!boxHiddenNow() && !UI.open) drawDialogue(vis)" in src


def test_没有截图的存档格字色跟皮肤():
    src = _src()
    card = _fn(src, "drawSlotCard")
    assert "inkMain" in card and "inkSub" in card
    assert "vis.menuText" in card and "vis.inkSoft" in card
    assert 'ctx.fillStyle = empty ? vis.inkFaint : "rgba(240,244,255,.96)";' not in card
