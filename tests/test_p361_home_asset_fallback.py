"""P361：Python/混合模式首页「素材」不再死入口。

8765 后端没有 window.MYONLAssets（那是手机端独立素材库的全局），
旧逻辑直接 toast「素材库没加载」。现在回落到当前工程的素材页：
先退出工作台，再点手机底栏「素材」；没有底栏的桌面布局才直接开抽屉。
"""

from pathlib import Path

import json
import shutil
import subprocess

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
OPS = ROOT / "editor" / "editor_card_ops.js"
MAIN = ROOT / "editor" / "editor_main.js"
TRASH = ROOT / "editor" / "mobile" / "editor_trash.js"
HOME = ROOT / "editor" / "mobile" / "editor_home.js"


def test_open_project_assets_global_and_mobile_tab() -> None:
    main = MAIN.read_text(encoding="utf-8")
    assert "window.__myonlOpenProjectAssets" in main
    assert 'm-tab[data-tab="assets"]' in main
    assert "setTimeout(() => t.click(), 0)" in main


def test_home_assets_falls_back_before_toast() -> None:
    trash = TRASH.read_text(encoding="utf-8")
    line = next(x for x in trash.splitlines() if "window.__myonlOpenProjectAssets" in x)
    assert "toast(" in line
    assert line.index("window.__myonlOpenProjectAssets") < line.index("toast(")


def test_enter_editor_is_exposed_before_home_dismiss() -> None:
    home = HOME.read_text(encoding="utf-8")
    assert "} window.__myonlEnterEditor = enterEditor;" in home


def test_touch_cover_chip_has_44_hit_target() -> None:
    css = (ROOT / "editor" / "ui-fix.css").read_text(encoding="utf-8")
    line = next(x for x in css.splitlines() if "@media (hover: none)" in x)
    assert "width:44px;height:44px" in line
    assert 'content:attr(data-cover)' in line
    ext = (ROOT / "editor" / "editor_assets_ext.js").read_text(encoding="utf-8")
    assert 'setAttribute("data-cover"' in ext
    assert 'chip.addEventListener("touchend"' in ext


@pytest.mark.skipif(not shutil.which("node"), reason="本机没有 node")
def test_voice_inserts_after_say_or_refuses() -> None:
    code = r"""
global.window={};
global.document={createElement:()=>({appendChild(){},className:"",textContent:""})};
require("./editor/editor_card_ops.js");
const ops=window.MyonlEditorCardOps({fieldRow(){},mkInput(){},mkSelect(){}});
const a=ops.insertAt([{op:"say"},{op:"cg"}],"voice");
const b=ops.insertAt([{op:"cg"}],"voice");
const c=ops.insertAt([{op:"say"}],"bg");
console.log(JSON.stringify([a,b,c]));
if (a!==1 || b!==-1 || c!==1) process.exit(1);
"""
    out = subprocess.run(
        [shutil.which("node") or "node", "-e", code],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=30,
    )
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [1, -1, 1]
    card = (ROOT / "editor" / "editor_card_view.js").read_text(encoding="utf-8")
    assert 'v !== "voice" || list.some((x) => x.op === "say")' in card
    assert "ops.insertAt(list, sel.value)" in card
