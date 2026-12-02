# -*- coding: utf-8 -*-
"""P337：AI/CLI 后续扩展 —— MCP 薄壳、check 建议、diff 改稿、作品库增量。"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

REPO = Path(__file__).resolve().parents[1]
CLI = REPO / "tools" / "myonl_cli.py"
MCP = REPO / "tools" / "myonl_mcp.py"


def _run(*args: str, stdin: str | None = None,
         env: dict[str, str] | None = None) -> tuple[dict, int, str]:
    proc = subprocess.run(
        [sys.executable, str(CLI), *args], input=stdin, capture_output=True,
        text=True, encoding="utf-8", cwd=str(REPO),
        env={**os.environ, **(env or {})})
    out = proc.stdout.strip()
    return (json.loads(out) if out else {}), proc.returncode, proc.stdout + proc.stderr


SCRIPT = """@label 教室
@bg 教室
@ 林晚 第一句。
@ 林晚 第二句。
@jump 结局

@label 结局
@ 林晚 完。
@end
"""


def _project(tmp_path: Path) -> Path:
    p = tmp_path / "demo"
    p.mkdir()
    (p / "script.gal").write_text(SCRIPT, encoding="utf-8")
    return p


def test_check_gives_closest_asset_for_each_gap(tmp_path):
    p = _project(tmp_path)
    (p / "images").mkdir()
    (p / "images" / "教室夜色.png").write_bytes(b"x")
    data, code, _ = _run("check", "--project", str(p))
    assert code == 0 and data["ok"]
    assert data["suggestions"][0]["scene"] == "教室"
    assert data["suggestions"][0]["line"] == 1
    assert data["suggestions"][0]["need"] == "images/教室.png"
    assert data["suggestions"][0]["closest"] == ["images/教室夜色.png"]
    assert "教室夜色" in data["suggestions"][0]["hint"]


def test_scene_patch_applies_unified_diff_within_one_scene(tmp_path):
    p = _project(tmp_path)
    diff = ("@@ -2,2 +2,3 @@\n"
            " @ 林晚 第一句。\n"
            "+@ 林晚 中间插入。\n"
            " @ 林晚 第二句。\n")
    data, code, _ = _run("scene", "patch", "--project", str(p), "--scene", "教室",
                         "--stdin", stdin=diff,
                         env={"PYTHONIOENCODING": "cp1252"})
    assert code == 0 and data["ok"] and data["added"] == 3 and data["removed"] == 2
    text = (p / "script.gal").read_text(encoding="utf-8")
    assert "中间插入" in text
    assert text.count("@label 结局") == 1, "不许把后面的幕也重写掉"


def test_scene_patch_multi_hunk_offsets_are_cumulative(tmp_path):
    p = _project(tmp_path)
    diff = ("@@ -2,1 +2,2 @@\n"
            "-@ 林晚 第一句。\n"
            "+@ 林晚 新一。\n"
            "+@ 林晚 新二。\n"
            "@@ -4,1 +5,1 @@\n"
            "-@jump 结局\n"
            "+@jump 新结局\n")
    data, code, _ = _run("scene", "patch", "--project", str(p), "--scene", "教室",
                         "--stdin", stdin=diff)
    assert code == 0 and data["hunks"] == 2
    text = (p / "script.gal").read_text(encoding="utf-8")
    assert "新一" in text and "新二" in text and "@jump 新结局" in text


def test_scene_patch_reports_empty_and_bad_hunks(tmp_path):
    p = _project(tmp_path)
    data, code, _ = _run("scene", "patch", "--project", str(p), "--scene", "教室",
                         "--stdin", stdin="not a diff\n")
    assert code == 1 and data["code"] == "PATCH_EMPTY"
    bad = "@@ -2,9 +2,1 @@\n-@ 林晚 第一句。\n+@ 林晚 改。\n"
    data, code, _ = _run("scene", "patch", "--project", str(p), "--scene", "教室",
                         "--stdin", stdin=bad)
    assert code == 1 and data["code"] == "PATCH_BAD_HUNK"


def test_scene_patch_conflict_is_a_machine_error(tmp_path):
    p = _project(tmp_path)
    diff = ("@@ -2,1 +2,1 @@\n"
            "-@ 林晚 不存在。\n"
            "+@ 林晚 改。\n")
    data, code, _ = _run("scene", "patch", "--project", str(p), "--scene", "教室",
                         "--stdin", stdin=diff)
    assert code == 1 and data["code"] == "PATCH_CONFLICT"
    assert data["actual"] == ["@ 林晚 第一句。"]


def test_library_pack_base_only_sends_changed_project_and_assets(tmp_path):
    png_old = base64.b64encode(b"old").decode()
    png_new = base64.b64encode(b"new").decode()
    base = {"myonl": "lib", "v": 3, "current": "demo",
            "projects": [
                {"name": "别的作品", "text": "@label a\n@end\n"},
                {"name": "demo", "text": "@label 开场\n@ 林晚 旧。\n@end\n", "mg": {"x": 1}},
            ],
            "assets": {"bg_旧": "data:image/png;base64," + png_old},
            "audio": {}, "movies": {}, "kinds": {"bg_旧": "image"}}
    b = tmp_path / "base.json"
    b.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    p = tmp_path / "demo"
    (p / "images").mkdir(parents=True)
    (p / "script.gal").write_text("@label 开场\n@ 林晚 改过。\n@end\n", encoding="utf-8")
    (p / "images" / "bg_旧.png").write_bytes(b"old")
    (p / "images" / "bg_新.png").write_bytes(b"new")
    out = tmp_path / "delta.json"
    data, code, _ = _run("library", "pack", "--project", str(p), "--out", str(out),
                         "--name", "demo", "--base", str(b))
    assert code == 0 and data["ok"] and data["delta"] is True
    assert data["project_changed"] is True
    delta = json.loads(out.read_text(encoding="utf-8"))
    assert delta["myonl"] == "lib-delta"
    assert [x["name"] for x in delta["projects"]] == ["demo"]
    assert set(delta["assets"]) == {"bg_新"}
    assert delta["meta"]["unchanged_assets"] == 1
    assert png_new in delta["assets"]["bg_新"]


def test_library_pack_base_unchanged_sends_no_project(tmp_path):
    text = "@label 开场\n@ 林晚 同一句。\n@end\n"
    png = base64.b64encode(b"x").decode()
    base = {"myonl": "lib", "v": 3, "current": "demo",
            "projects": [{"name": "demo", "text": text}],
            "assets": {"bg_教室": "data:image/png;base64," + png},
            "audio": {}, "movies": {}, "kinds": {"bg_教室": "image"}}
    b = tmp_path / "base.json"
    b.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    p = tmp_path / "demo"
    (p / "images").mkdir(parents=True)
    (p / "script.gal").write_text(text, encoding="utf-8")
    (p / "images" / "bg_教室.png").write_bytes(b"x")
    out = tmp_path / "delta.json"
    data, code, _ = _run("library", "pack", "--project", str(p), "--out", str(out),
                         "--name", "demo", "--base", str(b))
    assert code == 0 and data["project_changed"] is False
    assert json.loads(out.read_text(encoding="utf-8"))["projects"] == []


def test_mobile_import_merges_delta_instead_of_replacing_library():
    js = (REPO / "editor" / "gal_offline.js").read_text(encoding="utf-8")
    assert 'lib.myonl === "lib-delta"' in js
    assert "Object.assign({}, merged[hit], p)" in js
    assert "writeLib({ projects: merged" in js
    assert "增量包没有改动" in js


def test_mobile_import_runtime_keeps_untouched_projects(tmp_path):
    harness = r"""
const fs = require("fs");
const src = fs.readFileSync(process.argv[2], "utf8");
const start = src.indexOf("window.__myonlImportLib = function");
const end = src.indexOf("\n  };", start) + 4;
if (start < 0 || end < 4) throw new Error("function not found");
let saved = { projects: [{ name: "旧作品", text: "@label a\n@end\n", mg: { x: 1 } }], current: "旧作品" };
let lastToast = "";
const window = {};
function readLib() { return JSON.parse(JSON.stringify(saved)); }
function writeLib(v) { saved = v; }
function toast(msg) { lastToast = msg; }
window.MYONLAssets = { restore: () => Promise.resolve({ ok: 1, fail: [] }) };
eval(src.slice(start, end));
window.__myonlImportLib({
  myonl: "lib-delta", current: "demo",
  projects: [{ name: "demo", text: "@label b\n@end\n" }],
  assets: {}, audio: {}, movies: {}, kinds: {}
}).then(() => {
  const names = saved.projects.map(p => p.name);
  if (JSON.stringify(names) !== JSON.stringify(["旧作品", "demo"])) throw new Error("names " + names);
  if (saved.projects[0].mg.x !== 1) throw new Error("旧属性丢了");
  if (!lastToast.includes("2 个作品")) throw new Error("总数不对：" + lastToast);
  console.log("ok");
});
"""
    p = tmp_path / "harness.js"
    p.write_text(harness, encoding="utf-8")
    proc = subprocess.run(["node", str(p), str(REPO / "editor" / "gal_offline.js")],
                          capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


def test_mcp_lists_tools_and_calls_cli(tmp_path):
    lib = tmp_path / "lib.json"
    lib.write_text(json.dumps({"myonl": "lib", "v": 3, "projects": [],
                               "assets": {}, "audio": {}, "movies": {}, "kinds": {}}),
                   encoding="utf-8")
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "myonl_inspect", "arguments": {"project": "games/教程示例"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
         "params": {"name": "myonl_library_list", "arguments": {"file": str(lib)}}},
    ]
    proc = subprocess.run(
        [sys.executable, str(MCP)], input="\n".join(json.dumps(x) for x in reqs) + "\n",
        capture_output=True, text=True, encoding="utf-8", cwd=str(REPO))
    assert proc.returncode == 0, proc.stderr
    rows = [json.loads(x) for x in proc.stdout.splitlines() if x.strip()]
    assert rows[0]["result"]["serverInfo"]["name"] == "myonl-cli"
    names = [t["name"] for t in rows[1]["result"]["tools"]]
    assert "myonl_scene_patch" in names and "myonl_library_pack" in names
    assert rows[2]["result"]["isError"] is False
    assert json.loads(rows[2]["result"]["content"][0]["text"])["ok"] is True
    # _wrap 成功时会补 ok:true；这里锁住 library list 经 MCP 不被误判成失败。
    assert rows[3]["result"]["isError"] is False
    assert rows[3]["result"]["structuredContent"]["projects"] == []


def test_agent_docs_list_the_new_entry_points():
    agents = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    doc = (REPO / "docs" / "AI接入口-说明.md").read_text(encoding="utf-8")
    for text in (agents, doc):
        assert "scene patch" in text
        assert "--base" in text
        assert "myonl_mcp.py" in text
