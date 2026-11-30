# -*- coding: utf-8 -*-
"""双内核对拍：随机剧本同时跑 Python 解析器 / JS 解析器、Python Runtime / JS VM。

为什么不是再加 32 条指令样例：
- 指令名单只证明「认识这个 op」，不证明字段、默认值、条件分支和执行事件一致；
- 真实作者写的是组合：台词插值、@set 表达式、if/elif、带条件的选项、@show 参数、
  @video 扩展参数、@anim、@wait/@chapter 混在一条线上。组合才会把两套实现拉开。

本工具做三件事：
1. 用固定种子生成组合剧本（不是手写名单）；
2. 两端解析后逐字段比 IR（只允许 file 源文件定位不同，数字按数值等价）；
3. 两端各跑一遍执行器，比较可见事件轨迹与结束状态（选择项按 Python 端同一索引）。

用法：
    D:\\Python313\\python.exe tools/dual_kernel_fuzz.py
    ... --count 50 --seed 7 --verbose

退出码：0 = 全部一致；1 = 有差异。
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine import parser as pyparser  # noqa: E402
from engine.runtime import Runtime  # noqa: E402

NODE_RUNNER = r"""
const fs = require("fs");
const P = require(process.argv[2]);
const C = require(process.argv[3]);
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
const out = [];

function charsOf(ins) {
  const set = {};
  for (const i of ins) if (i && i.op === "character" && i.name) set[i.name] = {name: i.name, color: i.color};
  return Object.keys(set).map(k => set[k]);
}

for (const c of cases) {
  const r = P.parseText(c.src);
  if (!r.ok) {
    out.push({ok: false, error: r.error, events: [], state: null});
    continue;
  }
  const vm = C.createVM({ins: r.instructions, characters: charsOf(r.instructions), config: {}});
  const events = [];
  let pick = 0;
  try {
    for (let guard = 0; guard < 4000; guard++) {
      const ev = vm.next();
      events.push(ev);
      if (ev.type === "choice") {
        const idx = (c.choices && c.choices[pick] !== undefined) ? c.choices[pick] : 0;
        pick++;
        vm.choose(idx);
      }
      if (ev.type === "end") break;
    }
    out.push({ok: true, error: null, instructions: r.instructions, events: events, state: {
      vars: vm.state.vars, bg: vm.state.bg, music: vm.state.music,
      camera: vm.state.cameraZoom, fg: vm.state.fg, sprites: vm.state.sprites,
    }});
  } catch (e) {
    out.push({ok: false, error: {line: 0, message: String(e && e.message || e)}, events: events, state: null});
  }
}
console.log(JSON.stringify(out));
"""


def _num(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return float(v)
    return v


def canon_ir(v):
    """去掉 Python 独有源文件定位，数字统一成 float；JS 的 file 字段也只在源定位层去掉。"""
    if isinstance(v, list):
        return [canon_ir(x) for x in v]
    if isinstance(v, dict):
        return {k: canon_ir(x) for k, x in v.items() if k != "file"}
    return _num(v)


def first_diff(a, b, where="根"):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                return f"{where}: JS 多出字段 {k}={b[k]!r}"
            if k not in b:
                return f"{where}: JS 少了字段 {k}（Python={a[k]!r}）"
            d = first_diff(a[k], b[k], f"{where}.{k}")
            if d:
                return d
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{where}: 条数不同 Python={len(a)} JS={len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_diff(x, y, f"{where}[{i}]")
            if d:
                return d
        return None
    if type(a) is not type(b):
        return f"{where}: 类型不同 Python={type(a).__name__} JS={type(b).__name__}"
    if a != b:
        return f"{where}: Python={a!r} JS={b!r}"
    return None


def gen_script(rng: random.Random, tag: int) -> str:
    """生成一份两端语法都合法的组合剧本。结构固定，执行路径由随机参数决定。"""
    lines: list[str] = [
        "@character 林晚 #aaccff",
        "@character 阿澈 #88ccff",
        "@set score = 0",
        '@set name = "雨"',
        "@set score = score + 1",
        '@set name = name + "声"',
        "@video 片头 file fps=24 loop=0 mute",
        "@if score + 1 >= 2:",
        f"    @ 旁白 第{tag}场表达式条件成立。",
        "@label start",
    ]

    def say():
        kind = rng.randrange(4)
        if kind == 0:
            lines.append(f"@ 林晚 第{tag}场，分数${{score}}，名字{{name}}。")
        elif kind == 1:
            lines.append(f"@ 旁白 夜里的{tag}号站台，${{name}}。")
        elif kind == 2:
            lines.append(f"@[林晚] 括号里的第{tag}句，${{score}}。")
        else:
            lines.append(f"@[[整屏独白：{tag}，${{name}}。]]")
        if rng.random() < 0.35:
            lines.append(f"@voice v{tag}_{rng.randrange(3)}.ogg")

    def op():
        kind = rng.randrange(14)
        if kind in (0, 1, 2):
            say()
        elif kind == 3:
            lines.append(rng.choice(["@bg bg_教室", "@bg 教室 fadein=0.4", "@cg cg_雨夜"]))
        elif kind == 4:
            lines.append("@music 主题曲 fadein=0.3")
        elif kind == 5:
            lines.append("@sfx 关门")
        elif kind == 6:
            lines.append("@show 林晚 微笑 pos=左 scale=1.2 z=1 x=5 y=-3")
            if rng.random() < 0.5:
                lines.append("@anim 林晚 x=-100~0 0.4 ease=ease_in")
        elif kind == 7:
            lines.append("@hide 林晚")
        elif kind == 8:
            lines.append(rng.choice(["@fg 前景 x=10 y=-8 alpha=0.5", "@fg 无"]))
        elif kind == 9:
            lines.append("@video 片头 file fps=24 loop=0 mute")
        elif kind == 10:
            lines.append(rng.choice(["@camera zoom 1 1.2", "@camera pan 左 0.5",
                                     "@camera reset 0.2", "@transition wipe 右 0.3"]))
        elif kind == 11:
            lines.append(rng.choice(["@wait 0.2", "@wait 300ms", "@chapter 第%02d章 夜 secs=0.3" % tag,
                                     "@chapter 第%02d章 夜" % tag]))
        elif kind == 12:
            lines.append(rng.choice(["@set score += 1", "@set score = 2",
                                     "@set score = score + 1", '@set name = "夜"',
                                     '@set name = name + "声"']))
        else:
            lines.append("@if score >= 2:")
            lines.append(f"    @ 旁白 {tag}号条件成立。")
            lines.append("    @set score -= 1")
            if rng.random() < 0.5:
                lines.append("@elif score >= 1:")
                lines.append(f"    @ 旁白 {tag}号走到 elif。")
            else:
                lines.append("@else:")
                lines.append(f"    @ 旁白 {tag}号条件不成立。")

    for _ in range(rng.randrange(3, 7)):
        op()

    # 带条件选项：第一项可能不可选；如果两端都只算 available，就不能总选 0。
    lines.append("@set score = " + str(rng.choice([0, 1, 2])))
    lines.append("@choice:")
    lines.append("    > 留下: score >= 1 -> left")
    lines.append("    > 离开 -> right")

    for label in ("left", "right"):
        lines.append(f"@label {label}")
        for _ in range(rng.randrange(1, 4)):
            op()
        lines.append("@jump end")
    lines.append("@label end")
    lines.append(f"@ 旁白 第{tag}场结束，分数${{score}}。")
    lines.append("@end")
    return "\n".join(lines) + "\n"


def canon_event(ev: dict):
    t = ev.get("type")
    if t in ("set", "jump", "if", "chosen"):
        return None
    if t == "scene":
        d = {"type": "bg", "image": ev.get("bg")}
        if ev.get("fadein"):
            d["fadein"] = _num(ev["fadein"])
        return d
    if t == "bg":
        d = {"type": "bg", "image": ev.get("image")}
        if ev.get("fadein"):
            d["fadein"] = _num(ev["fadein"])
        return d
    if t == "say":
        d = {"type": "say", "char": ev.get("char"), "text": ev.get("text")}
        if ev.get("layout"):
            d["layout"] = ev["layout"]
        if ev.get("voice"):
            d["voice"] = ev["voice"]
        return d
    if t == "show":
        s = ev.get("sprite") or ev
        d = {"type": "show", "char": s.get("char"), "expr": s.get("expr"),
             "anim": s.get("anim") or "呼吸"}
        for k in ("pos", "scale", "z", "x", "y", "layers"):
            v = s.get(k)
            if v not in (None, "", 0):
                d[k] = canon_ir(v)
        return d
    if t == "hide":
        return {"type": "hide", "char": ev.get("char")}
    if t == "music":
        d = {"type": "music", "track": ev.get("track")}
        if ev.get("fadein"):
            d["fadein"] = _num(ev["fadein"])
        if ev.get("fadeout"):
            d["fadeout"] = _num(ev["fadeout"])
        return d
    if t == "sfx":
        return {"type": "sfx", "sound": ev.get("sound")}
    if t == "voice":
        return {"type": "voice", "sound": ev.get("sound")}
    if t == "wait":
        return {"type": "wait", "seconds": _num(ev.get("seconds"))}
    if t == "chapter":
        return {"type": "chapter", "title": ev.get("title"), "secs": _num(ev.get("secs"))}
    if t == "choice":
        return {"type": "choice", "options": [
            {"text": o.get("text"), "target": o.get("target"),
             "available": bool(o.get("available", True))} for o in (ev.get("options") or [])]}
    if t == "camera":
        return {"type": "camera", "kind": ev.get("kind"), "args": canon_ir(ev.get("args") or [])}
    if t == "transition":
        return {"type": "transition", "kind": ev.get("kind"), "args": canon_ir(ev.get("args") or [])}
    if t == "video":
        return {"type": "video", "name": ev.get("name"), "fps": _num(ev.get("fps")),
                "file": bool(ev.get("file") or ev.get("movie_file")),
                "loop": bool(ev.get("loop", True)), "mute": bool(ev.get("mute", False))}
    if t == "fg":
        fg = ev.get("fg")
        if fg is None and ev.get("name") not in (None, "无", "none"):
            fg = {"name": ev.get("name"), "x": ev.get("x"), "y": ev.get("y"), "alpha": ev.get("alpha")}
        if fg and fg.get("name") in ("无", "none"):
            fg = None
        return {"type": "fg", "fg": canon_ir(fg)}
    if t == "anim":
        return {"type": "anim", "char": ev.get("char"), "param": ev.get("param"),
                "to": _num(ev.get("to")), "secs": _num(ev.get("secs")),
                "ease": ev.get("ease")}
    if t == "end":
        return {"type": "end"}
    return {"type": t}


def canon_events(raw: list[dict]) -> list[dict]:
    out: list[dict] = []
    for ev in raw:
        t = ev.get("type")
        if t == "voice" and out and out[-1].get("type") == "say" and "voice" not in out[-1]:
            out[-1]["voice"] = ev.get("sound")
            continue
        c = canon_event(ev)
        if c is not None:
            out.append(c)
    return out


def canon_sprites(sprites):
    out = []
    for s in sprites or []:
        d = {"char": s.get("char"), "expr": s.get("expr"), "anim": s.get("anim") or "呼吸"}
        for k in ("pos", "scale", "z", "x", "y", "layers"):
            v = s.get(k)
            if v not in (None, "", 0):
                d[k] = canon_ir(v)
        out.append(d)
    return out


def py_trace(src: str):
    with tempfile.NamedTemporaryFile("w", suffix=".gal", delete=False, encoding="utf-8") as tf:
        tf.write(src)
        path = Path(tf.name)
    try:
        rt = Runtime()
        rt.load(str(path))
        events: list[dict] = []
        choices: list[int] = []
        for _ in range(4000):
            snap = rt.snapshot()
            if snap.get("finished"):
                break
            if snap.get("pending_choice"):
                opts = snap["pending_choice"]["options"]
                idx = next((i for i, o in enumerate(opts) if o.get("available")), None)
                if idx is None:
                    raise RuntimeError("所有选项都不可选")
                choices.append(idx)
                rt.choose(idx)
                continue
            ev = rt.step()
            events.append(ev)
            if ev.get("type") in ("wait", "chapter"):
                secs = ev.get("seconds") if ev.get("type") == "wait" else ev.get("secs")
                rt.advance_wait(float(secs or 0))
        snap = rt.snapshot()
        return {"ok": True, "events": events, "choices": choices, "state": {
            "vars": snap.get("vars") or {}, "bg": snap.get("bg") or "",
            "music": snap.get("music") or "", "camera": snap.get("camera_zoom") or 1,
            "fg": snap.get("fg"), "sprites": snap.get("sprites") or [],
        }}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e), "events": [], "choices": [], "state": None}
    finally:
        path.unlink(missing_ok=True)


def run_node(cases):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
        tf.write(NODE_RUNNER)
        runner = Path(tf.name)
    try:
        p = subprocess.run(
            ["node", str(runner), str(ROOT / "engine" / "parser.js"), str(ROOT / "web" / "myonl-core.js")],
            input=json.dumps(cases, ensure_ascii=False), text=True, encoding="utf-8",
            capture_output=True, cwd=str(ROOT), timeout=120,
        )
    finally:
        runner.unlink(missing_ok=True)
    if p.returncode != 0:
        raise RuntimeError("node 跑挂了：" + (p.stderr or "")[-500:])
    return json.loads(p.stdout)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=100)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    scripts = [gen_script(rng, i + 1) for i in range(args.count)]
    py = []
    for i, src in enumerate(scripts, 1):
        try:
            ins = pyparser.parse_text(src, f"<fuzz-{i}>")
            py.append({"ok": True, "instructions": ins, **py_trace(src)})
        except Exception as e:  # noqa: BLE001
            py.append({"ok": False, "error": str(e), "instructions": [], "events": [],
                       "choices": [], "state": None})

    js = run_node([{"src": s, "choices": p["choices"]} for s, p in zip(scripts, py)])
    ir_bad = trace_bad = 0
    for i, (a, b) in enumerate(zip(py, js), 1):
        if not a["ok"] or not b["ok"]:
            if bool(a["ok"]) != bool(b["ok"]):
                print(f"[解析差异] case {i}: Python ok={a['ok']} JS ok={b['ok']}"
                      f"\n  Python: {a.get('error')}\n  JS: {b.get('error')}")
                ir_bad += 1
                continue
        d = first_diff(canon_ir(a["instructions"]), canon_ir(b["instructions"]), f"case {i} IR")
        if d:
            print(f"[IR 差异] {d}")
            ir_bad += 1
        ea, eb = canon_events(a["events"]), canon_events(b["events"])
        d = first_diff(ea, eb, f"case {i} trace")
        if d:
            print(f"[轨迹差异] {d}")
            trace_bad += 1
            if args.verbose:
                for j, (x, y) in enumerate(zip(ea, eb)):
                    if x != y:
                        print(f"  #{j} Python={json.dumps(x, ensure_ascii=False)}")
                        print(f"  #{j} JS    ={json.dumps(y, ensure_ascii=False)}")
                        break
        sa, sb = canon_ir(a["state"]), canon_ir(b["state"])
        if isinstance(sa, dict) and isinstance(sb, dict):
            sa["sprites"] = canon_sprites(sa.get("sprites"))
            sb["sprites"] = canon_sprites(sb.get("sprites"))
            d = first_diff(sa, sb, f"case {i} final")
            if d:
                print(f"[终态差异] {d}")
                trace_bad += 1

    print(f"\n生成 {args.count} 份组合剧本（seed={args.seed}）："
          f"IR 差异 {ir_bad} 份，轨迹/终态差异 {trace_bad} 份。")
    return 0 if ir_bad == 0 and trace_bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
