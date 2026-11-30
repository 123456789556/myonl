# P355：手机端数字/首屏/命中区的“同一份剧本只报一个数”守卫。
# 这里不测像素，只测三件事：
# 1) 计口径函数对示范案例必须 16 句 / 185 字 / 25 条指令；
# 2) 首页、场景页头、预览、检查状态不许再各自发明“行/句/字”；
# 3) 保存键、横屏素材页、页头的硬编码旧值不许回来。
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "editor"
pytestmark = [pytest.mark.unit]


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("node") is None, reason="需要 node 复核 offline_refs.js 的计口径")
def test_示范案例同一口径_16句185字25指令():
    refs = EDITOR / "offline_refs.js"
    script = ROOT / "games" / "newbie_demo" / "script.gal"
    js = """
const fs = require('fs');
global.window = {};
eval(fs.readFileSync(process.env.MYONL_REFS, 'utf8'));
const t = fs.readFileSync(process.env.MYONL_SCRIPT, 'utf8');
process.stdout.write(JSON.stringify({
  says: window.MYONLRefs.countSays(t),
  chars: window.MYONLRefs.countChars(t),
  ins: window.MYONLRefs.countIns(t),
  directives: window.MYONLRefs.countDirectives(t)
}));
"""
    env = dict(os.environ, MYONL_REFS=str(refs), MYONL_SCRIPT=str(script))
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got == {"says": 16, "chars": 185, "ins": 25, "directives": 30}, got


def test_服务端工作台与前端同一口径():
    from engine.script_stats import stats
    text = (ROOT / "games" / "newbie_demo" / "script.gal").read_text(encoding="utf-8")
    assert stats(text) == {"says": 16, "chars": 185, "ins": 25}


def test_首页作品卡用真台词数而不是指令数():
    home = _read(EDITOR / "mobile" / "editor_home.js")
    assert "(p.says == null ? p.ins : p.says)" in home
    switch = _read(EDITOR / "editor_switch.js")
    assert "(p.says == null ? p.ins : p.says)" in switch


def test_场景页头按本幕数正文字数():
    scene = _read(EDITOR / "editor_scene.js")
    assert "lines.slice(sc.start, sc.end).join" in scene
    assert "updateChars(model.lines.join" in scene
    # 字数口径只许走 MYONLRefs.countChars；旧实现一见行首 @ 就整行跳过，台词全漏
    assert "MYONLRefs.countChars" in scene


def test_预览写第N句不再把指令序号当行号():
    polish = _read(EDITOR / "mobile" / "ui_polish.js")
    assert '" 句 · 共 "' in polish
    assert "line: i + 1, n: says.length + 1" in polish
    assert '" 指令"' in polish
    assert '" 行"' not in polish


def test_保存键用主色实心白字_不再用旧亮蓝():
    css = _read(EDITOR / "css" / "mobile" / "30-export.css")
    assert "background: var(--blue) !important" in css
    assert "color: #fff !important" in css
    all_css = "\n".join(_read(p) for p in (EDITOR / "css").rglob("*.css"))
    all_css += "\n" + _read(EDITOR / "mobile" / "ui-layout.css")
    assert "rgba(79, 140, 255" not in all_css, "P296 的 token 迁移只做了 JS，CSS 里还留着旧亮蓝"


def test_横屏素材页从0起_不再给竖排tab留60px():
    css = _read(EDITOR / "css" / "mobile" / "30-export.css")
    head = css.split("/* ===== P78b", 1)[0]
    assert "left: 60px !important" not in head
    assert "width: 100% !important" in head


def test_页头和返回键按44命中区算():
    css = _read(EDITOR / "css" / "mobile" / "10-editor.css")
    assert "height: 56px !important" in css
    assert "min-height: 56px !important" in css
    assert ".cp-head #cpClose { min-width: 44px !important; height: 44px !important;" in css


def test_首屏优先选第一张有台词的场景():
    mob = _read(EDITOR / "mobile" / "editor_mobile.js")
    assert 'getAttribute("data-say") === "1"' in mob
    assert "Array.prototype.filter.call(items" in mob
    scene = _read(EDITOR / "editor_scene.js")
    assert "data-say=" in scene


def test_手机检查不再把没挂工程报成剧本损坏():
    main = _read(EDITOR / "editor_main.js")
    assert "没有正在编辑的作品" in main
    assert "throw e" in main


def test_素材空态不再讲实现细节_底部不再重复提示():
    gal = _read(EDITOR / "gal_offline.js")
    empty = gal.split('var t1 = document.createElement("div");', 1)[1]
    assert "240 边小图" not in empty
    assert "WAV 转成 webm" not in empty
    html = _read(EDITOR / "index.html")
    assert re.search(r'<div class="asset-hint" id="assetHint"></div>', html)
