# -*- coding: utf-8 -*-
"""P520 验收：外壳配色从作品主色派生。

问题不是"某个蓝色不好看"，是同一套外壳里各写各的蓝：标题页 `#0e639c`、引导芯片 `#8fb4ff`、
设置选中块直接用 `theme.primary` 原色。换个作品（青瓷是青、暖色项目是金）就各打各的。
这一轮统一成三支派生色，并用纯函数 + 文本契约钉住。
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
eval(fn('_rgbOf') + '\n' + fn('_hslOf') + '\n' + fn('_hslCss') + '\n' + fn('accentFaces'));
function l(c) { return _hslOf(c)[2]; }
function s(c) { return _hslOf(c)[1]; }
const dark = accentFaces('#4f8cff', false);
const pale = accentFaces('#007670', true);
console.log(JSON.stringify({
  dark: dark, pale: pale,
  l: [l(dark.fill), l(dark.ink), l(pale.fill), l(pale.ink)],
  s: [s(dark.fill), s(pale.fill)],
}));
"""


def _src() -> str:
    return PLAYER.read_text(encoding="utf-8")


def test_主色派生三支且不再用原色铺面():
    """面要压饱和压亮度，字要提亮（深皮）/压深（浅皮），饱和不能被原色带满。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("没装 node，跳过 JS 侧自检")
    proc = subprocess.run([node, "-e", NODE_CHECK, str(PLAYER)],
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert proc.returncode == 0, proc.stderr
    got = json.loads(proc.stdout)
    lf, li, pf, pi = got["l"]
    assert lf < 0.5 and li > 0.6, "深皮：面压暗、字提亮"
    assert pf < 0.45 and pi < 0.35, "浅皮：面和字都要压深，白底上才读得清"
    assert got["s"][0] <= 0.50 + 1e-6 and got["s"][1] <= 0.60 + 1e-6, "面的饱和度要有上限"
    assert got["dark"]["fill"] != "rgb(79,140,255)", "不许把原色直接当面色"


def test_外壳三处都走派生色():
    src = _src()
    assert "#8fb4ff" not in src, "引导芯片里写死的蓝已经删掉"
    assert '"rgba(14,99,156,.96)"' not in src, "标题页主按钮不再写死默认蓝"
    title = src[src.index("function drawTitle("):]
    title = title[:title.index("\n  function ", 1)]
    assert "vis.accentFill" in title, "标题页主按钮/品牌条走派生面"
    log = src[src.index("function drawLog("):]
    log = log[:log.index("\n  function ", 1)]
    assert "vis.accentInk" in log, "回顾里的角色名走派生的字色"
    settings = src[src.index("function drawSettings("):]
    settings = settings[:settings.index("\n  function ", 1)]
    assert "vis.accentSoft" in settings and "vis.accentInk" in settings


def test_常驻列不再和主入口一样大():
    src = _src()
    orbit = src[src.index("function orbitRect("):]
    orbit = orbit[:orbit.index("\n  function ", 1)]
    assert "Math.round(44 / Math.max(0.2, L.scale))" in orbit, "视觉尺寸上限 44 CSS"
    assert "Math.min(menuBtnSize()" in orbit, "手机上仍按原尺寸，不变大"
