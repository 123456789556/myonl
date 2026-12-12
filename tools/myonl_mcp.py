#!/usr/bin/env python3
"""MYONL 的 MCP 薄壳（P337）：把 myonl_cli.py 包成 stdio MCP server。

没有第二套真源：每个 tool 都转成一次 CLI 调用，返回值仍是 CLI 的 JSON。
这样 Claude / Cursor 之类的 MCP 客户端不用学命令行，CLI 仍是唯一行为源。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CLI = Path(__file__).with_name("myonl_cli.py")


def _read_version() -> str:
    """别 import engine：包 __init__ 会把 pygame banner 打到 stdout，MCP 的 JSON 就被污染了。
    真源只有 engine/_version.py，这里按文件读。"""
    import re as _re
    text = (REPO / "engine" / "_version.py").read_text(encoding="utf-8")
    m = _re.search(r'^VERSION\s*=\s*"([^"]+)"', text, _re.M)
    return m.group(1) if m else "0.0.0"


VERSION = _read_version()
PROTOCOL = "2024-11-05"


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required,
            "additionalProperties": False}


def _p(desc: str) -> dict:
    return {"type": "string", "description": desc}


TOOLS = [
    {"name": "myonl_inspect", "description": "工程摘要：幕、句数、角色、变量、素材缺口；不吐正文。",
     "inputSchema": _obj({"project": _p("作品目录，默认当前目录")}, [])},
    {"name": "myonl_scene_list", "description": "列出幕。",
     "inputSchema": _obj({"project": _p("作品目录")}, ["project"])},
    {"name": "myonl_scene_text", "description": "只取一幕正文。",
     "inputSchema": _obj({"project": _p("作品目录"), "scene": _p("幕名")}, ["project", "scene"])},
    {"name": "myonl_scene_add", "description": "追加一幕。",
     "inputSchema": _obj({"project": _p("作品目录"), "label": _p("幕名"),
                           "text": _p("幕正文；空则写占位台词")}, ["project", "label"])},
    {"name": "myonl_scene_patch", "description": "按 unified diff 改一幕（行号按幕内正文算）。",
     "inputSchema": _obj({"project": _p("作品目录"), "scene": _p("幕名"),
                           "diff": _p("unified diff 文本")}, ["project", "scene", "diff"])},
    {"name": "myonl_line_list", "description": "一幕逐行（n/type/text）。",
     "inputSchema": _obj({"project": _p("作品目录"), "scene": _p("幕名")}, ["project", "scene"])},
    {"name": "myonl_line_set", "description": "改幕内第 n 行。",
     "inputSchema": _obj({"project": _p("作品目录"), "scene": _p("幕名"),
                           "n": {"type": "integer", "minimum": 1}, "text": _p("新行")},
                          ["project", "scene", "n", "text"])},
    {"name": "myonl_line_insert", "description": "在第 n 行前插入；n=行数+1 表示末尾。",
     "inputSchema": _obj({"project": _p("作品目录"), "scene": _p("幕名"),
                           "n": {"type": "integer", "minimum": 1}, "text": _p("要插入的行")},
                          ["project", "scene", "n", "text"])},
    {"name": "myonl_line_delete", "description": "删幕内第 n 行。",
     "inputSchema": _obj({"project": _p("作品目录"), "scene": _p("幕名"),
                           "n": {"type": "integer", "minimum": 1}}, ["project", "scene", "n"])},
    {"name": "myonl_check", "description": "只体检打包，不产出；missing 带最近素材建议。",
     "inputSchema": _obj({"project": _p("作品目录")}, ["project"])},
    {"name": "myonl_build", "description": "导出网页包或单文件。",
     "inputSchema": _obj({"project": _p("作品目录"), "web": _p("输出目录"),
                           "single": _p("输出 html 文件"), "title": _p("窗口标题")},
                          ["project"])},
    {"name": "myonl_library_list", "description": "查看手机作品库 JSON。",
     "inputSchema": _obj({"file": _p("作品库 JSON")}, ["file"])},
    {"name": "myonl_library_unpack", "description": "手机作品库 → 电脑工程目录。",
     "inputSchema": _obj({"file": _p("作品库 JSON"), "out": _p("输出目录"),
                           "project_name": _p("只取某个作品名")}, ["file", "out"])},
    {"name": "myonl_library_pack", "description": "电脑工程 → 手机作品库；给 base 时只回传增量。",
     "inputSchema": _obj({"project": _p("作品目录"), "out": _p("输出 JSON"),
                           "name": _p("作品名，默认目录名"), "base": _p("基线作品库 JSON")},
                          ["project", "out"])},
]


def _argv(name: str, a: dict) -> tuple[list[str], str | None]:
    project = str(a.get("project") or ".")
    if name == "myonl_inspect":
        return ["inspect", "--project", project], None
    if name == "myonl_scene_list":
        return ["scene", "list", "--project", project], None
    if name == "myonl_scene_text":
        return ["scene", "text", "--project", project, "--scene", str(a["scene"])], None
    if name == "myonl_scene_add":
        return ["scene", "add", "--project", project, "--label", str(a["label"]),
                "--text", str(a.get("text") or "")], None
    if name == "myonl_scene_patch":
        return ["scene", "patch", "--project", project, "--scene", str(a["scene"]),
                "--stdin"], str(a.get("diff") or "")
    if name == "myonl_line_list":
        return ["line", "list", "--project", project, "--scene", str(a["scene"])], None
    if name == "myonl_line_set":
        return ["line", "set", "--project", project, "--scene", str(a["scene"]),
                "--n", str(a["n"]), "--text", str(a.get("text") or "")], None
    if name == "myonl_line_insert":
        return ["line", "insert", "--project", project, "--scene", str(a["scene"]),
                "--n", str(a["n"]), "--text", str(a.get("text") or "")], None
    if name == "myonl_line_delete":
        return ["line", "delete", "--project", project, "--scene", str(a["scene"]),
                "--n", str(a["n"])], None
    if name == "myonl_check":
        return ["check", "--project", project], None
    if name == "myonl_build":
        argv = ["build", "--project", project]
        if a.get("web"):
            argv += ["--web", str(a["web"])]
        if a.get("single"):
            argv += ["--single", str(a["single"])]
        if a.get("title"):
            argv += ["--title", str(a["title"])]
        return argv, None
    if name == "myonl_library_list":
        return ["library", "list", "--file", str(a["file"])], None
    if name == "myonl_library_unpack":
        argv = ["library", "unpack", "--file", str(a["file"]), "--out", str(a["out"])]
        if a.get("project_name"):
            argv += ["--project", str(a["project_name"])]
        return argv, None
    if name == "myonl_library_pack":
        argv = ["library", "pack", "--project", project, "--out", str(a["out"])]
        if a.get("name"):
            argv += ["--name", str(a["name"])]
        if a.get("base"):
            argv += ["--base", str(a["base"])]
        return argv, None
    raise KeyError(name)


def _call(name: str, args: dict) -> dict:
    try:
        argv, stdin_text = _argv(name, args or {})
    except KeyError:
        return {"content": [{"type": "text", "text": f"unknown tool: {name}"}], "isError": True}
    env = dict(os.environ)
    env.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    proc = subprocess.run([sys.executable, str(CLI), *argv], input=stdin_text,
                          capture_output=True, text=True, encoding="utf-8",
                          cwd=str(REPO), env=env)
    out = (proc.stdout or "").strip()
    if not out and proc.stderr:
        out = proc.stderr.strip()
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        data = None
    return {"content": [{"type": "text", "text": out}],
            "isError": proc.returncode != 0 or (isinstance(data, dict) and data.get("ok") is False),
            **({"structuredContent": data} if isinstance(data, dict) else {})}


def _handle(req: dict) -> dict:
    rid = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": params.get("protocolVersion") or PROTOCOL,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "myonl-cli", "version": VERSION}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str):
            return {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32602, "message": "tools/call 缺 name"}}
        return {"jsonrpc": "2.0", "id": rid,
                "result": _call(name, params.get("arguments") or {})}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "shutdown":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    return {"jsonrpc": "2.0", "id": rid,
            "error": {"code": -32601, "message": f"unknown method: {method}"}}


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError as exc:
            print(json.dumps({"jsonrpc": "2.0", "id": None,
                              "error": {"code": -32700, "message": str(exc)}}), flush=True)
            continue
        if isinstance(msg, list):
            for item in msg:
                if isinstance(item, dict) and "id" in item:
                    print(json.dumps(_handle(item), ensure_ascii=False), flush=True)
            continue
        if not isinstance(msg, dict):
            continue
        if "id" not in msg:       # notification
            continue
        print(json.dumps(_handle(msg), ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
