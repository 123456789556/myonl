"""P362：撤销栈落盘。

关页后撤销只存在内存，重开编辑器就没了。现在按「工程根 + 当前文件」把最近
20 帧写进 localStorage，重开能接着撤销；配额满/隐私模式静默降级。
"""

from pathlib import Path

import json
import shutil
import subprocess

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "editor" / "editor_undo_store.js"
STATE = ROOT / "editor" / "editor_editor_state.js"
INDEX = ROOT / "editor" / "index.html"
EDITOR = ROOT / "engine" / "editor.py"


def test_undo_store_is_loaded_before_state_and_routed() -> None:
    html = INDEX.read_text(encoding="utf-8")
    assert html.index("/editor_undo_store.js") < html.index("/editor_editor_state.js")
    py = EDITOR.read_text(encoding="utf-8")
    assert '("GET", "/editor_undo_store.js"): "_serve_js"' in py


def test_state_normalizes_absolute_path_to_relative() -> None:
    state = STATE.read_text(encoding="utf-8")
    assert "store.load()" in state and "store.save(" in state and "store.flushNow(" in state
    assert '__proCurPath' in state
    assert 'abs.indexOf(root) === 0' in state
    assert '.replace(/\\\\/g, "/")' in state
    assert 'window.addEventListener("pagehide", flushUndo)' in state


@pytest.mark.skipif(not shutil.which("node"), reason="本机没有 node")
def test_store_keeps_last_twenty_and_restores_index() -> None:
    code = r"""
global.window = {};
const mem = {};
global.localStorage = {
  getItem(k){ return k in mem ? mem[k] : null; },
  setItem(k,v){ mem[k] = String(v); },
};
require("./editor/editor_undo_store.js");
const store = window.MyonlUndoStore(() => "D:/p", () => "games/a/script.gal");
const stack = [];
for (let i = 0; i < 25; i++) stack.push({v: "line" + i, s: i, e: i});
store.save(stack, 24);
setTimeout(() => {
  const d = store.load();
  if (!d || d.stack.length !== 20 || d.idx !== 19) { console.error(JSON.stringify(d)); process.exit(1); }
  if (d.stack[0].v !== "line5" || d.stack[19].v !== "line24") process.exit(2);
  console.log(JSON.stringify({n: d.stack.length, idx: d.idx}));
}, 300);
"""
    out = subprocess.run(
        [shutil.which("node") or "node", "-e", code],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=30,
    )
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == {"n": 20, "idx": 19}
    text = STORE.read_text(encoding="utf-8")
    assert "LIMIT = 20" in text and "MAX_BYTES = 600000" in text