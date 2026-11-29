# -*- coding: utf-8 -*-
"""P335：手机小游戏三条路 + 小游戏自己的存档。

1. 导出页直接有「本地 HTML」「本地文件夹」两个按钮，不再只靠外链；
2. 内联体积在 UI 和注册表两道拦：单 html 256 KB、整个工程合计 2 MB；
3. @minigame 可以带走自己的存档：done 带 save，读档/重开都还在。
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from engine.parser import parse_text

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]


def _node(pack: dict, code: str) -> dict:
    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过 JS 内核实跑")
    out = subprocess.run(
        ["node", "-e", "const C=require('./web/myonl-core.js');"
         "const pack=JSON.parse(process.argv[1]);" + code,
         json.dumps(pack, ensure_ascii=False)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _pack():
    return {"ins": parse_text("@label start\n@minigame 锁\n@ 门开了。\n@end\n"),
            "config": {"minigames": {"锁": {"entry": "", "html": "<html></html>"}}}}


def test_mobile_export_has_visible_local_entries():
    js = (ROOT / "editor" / "mobile" / "editor_export.js").read_text(encoding="utf-8")
    assert '["mgfile", "小游戏：本地 HTML"' in js
    assert '["mgdir", "小游戏：本地文件夹"' in js
    assert '["mg", "小游戏（可选）"' in js
    assert "window.MYONLMGMENU" in js


def test_mg_import_module_and_route_are_wired():
    html = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
    assert "/mg_import.js?v=p335" in html
    server = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")
    assert '("/mg_import.js")' in server or '"/mg_import.js"' in server
    js = (ROOT / "editor" / "mg_import.js").read_text(encoding="utf-8")
    assert "SINGLE_MAX = 256 * 1024" in js and "TOTAL_MAX = 2 * 1024 * 1024" in js
    assert "function pickFile" in js and "function pickDir" in js


def test_registry_has_total_inline_cap():
    js = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")
    assert "2097152" in js and "内联总量超过 2 MB" in js


def test_minigame_own_save_round_trips():
    got = _node(_pack(), """
      const vm=C.createVM(pack); let ev;
      while((ev=vm.next()) && ev.type!=='minigame'){}
      const s=C.createMinigameSession(ev); s.start();
      s.done({}, {level: 3, name: '阿明'});
      vm.applyMinigameRecord(s);
      const raw=vm.save();
      const vm2=C.createVM(pack); vm2.load(raw);
      process.stdout.write(JSON.stringify({
        event: {registered: ev.registered === true, html: ev.html || ""},
        saved: JSON.parse(raw).minigameSave,
        api: vm2.minigameSave('锁'),
        state: vm2.state.minigameSave
      }));""")
    assert got["event"]["registered"] is True and got["event"]["html"], "内联小游戏不能被当成未注册"
    assert got["saved"] == {"锁": {"level": 3, "name": "阿明"}}


def test_minigame_own_save_is_capped():
    got = _node(_pack(), """
      const vm=C.createVM(pack); let ev;
      while((ev=vm.next()) && ev.type!=='minigame'){}
      const s=C.createMinigameSession(ev); s.start();
      s.done({}, {blob: 'x'.repeat(70000)});
      process.stdout.write(JSON.stringify({save: s.resultSave}));""")
    assert got == {"save": None}


def test_player_sends_save_with_init_and_done():
    src = (ROOT / "web" / "myonl-player.js").read_text(encoding="utf-8")
    assert "save: (vm && vm.minigameSave)" in src
    assert "state.mgSave = d.save" in src and "s.done(vars, state.mgSave)" in src
