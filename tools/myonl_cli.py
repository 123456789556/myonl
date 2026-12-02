#!/usr/bin/env python3
"""MYONL 的机器接入口（P306）：给 AI / 脚本用，不给人点。

设计目标只有三条：
1. **token 少**：`inspect` 只给摘要（场景名、句数、字数、变量、角色、小游戏），
   要看正文就 `scene text --scene X` 只取一幕，不把整部剧本倒出来。
2. **改得准**：`line set/insert/delete` 按「幕 + 幕内第几行」改，不重写全文；
   每次返回被改的那一行前后文，AI 不用再读一遍文件。
3. **可失败**：所有错误是 `{"ok":false,"code":...,"msg":...}` + 退出码 1，
   AI 一次就能改对，不用猜中文。

默认输出 JSON；人类调试加 `--human`。项目是目录（script.gal + config.json + images/audio/videos），
手机作品库（`myonl-作品库.json`）能 `library list` 看、`unpack` 解成电脑工程、`pack` 编回去 ——
手机上作品在 localStorage/IndexedDB 里，没有可写文件系统，所以只能靠这份 JSON 搬运，这是载体边界。
"""
from __future__ import annotations

import argparse
import base64
import difflib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
# 打包器 import pygame 时会往 stdout 打一行支持提示，机器读 JSON 会被这行污染
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

_LABEL_RE = re.compile(r"^@label\s+(\S+)(?:\s+#.*)?\s*$")
_CHAR_RE = re.compile(r"^@character\s+(\S+)")
_SPEAKER_RE = re.compile(r"^@\s+(\S+)")
_BRACKET_RE = re.compile(r"^@\[([^\[\]]+)\]")  # @[名字]；@[[整屏旁白]] 不算角色
_SET_RE = re.compile(r"^@set\s+([^\s=+\-]+)")
_ASSET_RE = re.compile(r"^@(bg|music|sound|video)\s+(\S+)")
_COMMENT_RE = re.compile(r"^\s*#")
from engine.asset_refs import scene_gaps as _scene_gaps  # noqa: E402（先补 sys.path 再 import）


class CliError(Exception):
    def __init__(self, code: str, msg: str, **extra):
        super().__init__(msg)
        self.code, self.msg, self.extra = code, msg, extra


def _project(path: str) -> Path:
    p = Path(path).expanduser().resolve()
    if not p.is_dir():
        raise CliError("PROJECT_NOT_FOUND", f"不是一个目录：{path}")
    if not (p / "script.gal").is_file():
        raise CliError("SCRIPT_NOT_FOUND", f"目录里没有 script.gal：{p}")
    return p


def _read_script(p: Path) -> tuple[str, list[str]]:
    text = (p / "script.gal").read_text(encoding="utf-8")
    return text, text.splitlines()


def _write_script(p: Path, lines: list[str]) -> None:
    (p / "script.gal").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _scene_end(lines: list[str], start: int, limit: int) -> int:
    """一幕到下一幕之前为止；遇到 `@end` 就当场收尾（后面的注释是文件尾巴，不是剧情）。"""
    for i in range(start, limit):
        if re.match(r"^@end\b", lines[i]):
            return i + 1
    return limit


def _scenes(lines: list[str]) -> list[dict]:
    marks = [i for i, ln in enumerate(lines) if _LABEL_RE.match(ln)]
    out = []
    for k, i in enumerate(marks):
        limit = marks[k + 1] if k + 1 < len(marks) else len(lines)
        end = _scene_end(lines, i + 1, limit)
        label = _LABEL_RE.match(lines[i]).group(1)  # type: ignore[union-attr]
        body = lines[i + 1:end]
        out.append({
            "label": label,
            "start": i + 1,          # 剧本里从 1 开始的绝对行号，给人/给 AI 对照
            "lines": len(body),
            "dialogue": sum(1 for x in body if _is_dialogue(x)),
        })
    return out


def _is_dialogue(line: str) -> bool:
    s = line.strip()
    if not s or _COMMENT_RE.match(s):
        return False
    return s.startswith("@ ") or not s.startswith("@")


def _find_scene(lines: list[str], label: str) -> tuple[int, int]:
    marks = [i for i, ln in enumerate(lines) if _LABEL_RE.match(ln)]
    for k, i in enumerate(marks):
        got = _LABEL_RE.match(lines[i]).group(1)  # type: ignore[union-attr]
        if got == label:
            limit = marks[k + 1] if k + 1 < len(marks) else len(lines)
            return i + 1, _scene_end(lines, i + 1, limit)
    raise CliError("SCENE_NOT_FOUND", f"没有叫「{label}」的幕",
                   scenes=[_LABEL_RE.match(lines[i]).group(1) for i in marks])  # type: ignore[union-attr]


def _config(p: Path) -> dict:
    f = p / "config.json"
    if not f.is_file():
        return {}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _digest(p: Path) -> dict:
    text, lines = _read_script(p)
    cfg = _config(p)
    scenes = _scenes(lines)
    reg = {m.group(1) for ln in lines if (m := _CHAR_RE.match(ln))}
    chars = sorted(reg |
                   {m.group(1) for ln in lines if (m := _BRACKET_RE.match(ln))} |
                   {m.group(1) for ln in lines if (m := _SPEAKER_RE.match(ln)) and m.group(1) in reg})
    vars_ = sorted({m.group(1) for ln in lines if (m := _SET_RE.match(ln))})
    mg = (cfg.get("minigames") or {}) if isinstance(cfg.get("minigames"), dict) else {}
    dialogue = sum(1 for ln in lines if _is_dialogue(ln))
    gaps = []
    for sc in scenes:
        # start 是「@label 行的绝对行号(1-based)」；幕体从下一行 0-based 开始
        body_start = sc["start"]
        body_end = body_start + sc["lines"]
        g = _scene_gaps(p, lines, body_start, body_end)
        if g:
            gaps.append({"label": sc["label"], "missing": g})
    return {
        "ok": True,
        "project": p.name,
        "title": cfg.get("window_title") or p.name,
        "script_bytes": len(text.encode("utf-8")),
        "scenes": scenes,
        "dialogue_lines": dialogue,
        "characters": chars,
        "variables": vars_,
        "minigames": sorted(mg),
        "gaps": gaps,
        "labels": [s["label"] for s in scenes],
    }


def _line_entries(lines: list[str], start: int, end: int) -> list[dict]:
    rows = []
    for i in range(start, end):
        raw = lines[i]
        strip = raw.strip()
        kind = "blank" if not strip else (
            "comment" if _COMMENT_RE.match(strip) else
            ("dialogue" if strip.startswith("@ ") or not strip.startswith("@") else "directive"))
        rows.append({"n": i - start + 1, "type": kind, "text": raw.rstrip()})
    return rows


def _wrap(fn, args) -> int:
    try:
        data = fn(args)
        _emit({"ok": True, **data}, args.human)
        return 0
    except CliError as exc:
        _emit({"ok": False, "code": exc.code, "msg": exc.msg, **exc.extra}, args.human)
        return 1


def _emit(payload: dict, human: bool) -> None:
    if human:
        if not payload.get("ok"):
            print(f"[{payload['code']}] {payload['msg']}", file=sys.stderr)
            return
        for k, v in payload.items():
            if k == "ok":
                continue
            print(f"{k}: {json.dumps(v, ensure_ascii=False)}")
        return
    print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))


def cmd_inspect(args) -> dict:
    p = _project(args.project)
    return _digest(p)


def cmd_scene_list(args) -> dict:
    p = _project(args.project)
    return {"scenes": _drill(_digest(p)["scenes"])}


def _drill(scenes: list[dict]) -> list[dict]:
    return [{"label": s["label"], "start": s["start"], "lines": s["lines"],
             "dialogue": s["dialogue"]} for s in scenes]


def cmd_scene_text(args) -> dict:
    p = _project(args.project)
    _, lines = _read_script(p)
    start, end = _find_scene(lines, args.scene)
    body = "\n".join(lines[start:end]).rstrip()
    return {"scene": args.scene, "start": start, "text": body,
            "chars": len(body.encode("utf-8"))}


def cmd_scene_add(args) -> dict:
    p = _project(args.project)
    text, lines = _read_script(p)
    if any(_LABEL_RE.match(ln) and _LABEL_RE.match(ln).group(1) == args.label  # type: ignore[union-attr]
           for ln in lines):
        raise CliError("SCENE_EXISTS", f"已经有「{args.label}」这一幕",
                       labels=[s["label"] for s in _scenes(lines)])
    # 文件尾巴常有一大段说明注释，新幕要塞在最后一段正文之后、注释之前
    tail = len(lines)
    while tail > 0 and (not lines[tail - 1].strip() or _COMMENT_RE.match(lines[tail - 1].strip())
                        or lines[tail - 1].strip() == "@end"):
        tail -= 1
    add = ["", f"@label {args.label}"]
    add += [args.text] if args.text else ["@ 这里还没有台词。"]
    lines[tail:tail] = add
    _write_script(p, lines)
    return {"added": args.label, "at_line": tail + 2, "scenes": len(_scenes(lines)),
            "note": "新幕是独立块；要让玩家走到它，还得自己加 @jump 或选项指向它"}


_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _parse_patch(text: str) -> list[dict]:
    """解析 unified diff 的 hunk；行号按幕内正文（不含 @label）算。"""
    raw = text.splitlines()
    hunks: list[dict] = []
    i = 0
    while i < len(raw):
        m = _HUNK_RE.match(raw[i])
        if not m:
            i += 1
            continue
        old_start = int(m.group(1))
        old_count = int(m.group(2) or 1)
        new_count = int(m.group(4) or 1)
        i += 1
        old_block: list[str] = []
        new_block: list[str] = []
        while i < len(raw) and not _HUNK_RE.match(raw[i]) and not raw[i].startswith("diff --git"):
            ln = raw[i]
            tag, body = (ln[:1], ln[1:]) if ln else (" ", "")
            if tag == "\\":          # "\ No newline at end of file"
                i += 1
                continue
            if tag == "-":
                old_block.append(body)
            elif tag == "+":
                new_block.append(body)
            else:
                old_block.append(body)
                new_block.append(body)
            i += 1
        if len(old_block) != old_count or len(new_block) != new_count:
            raise CliError("PATCH_BAD_HUNK",
                           f"第 {len(hunks) + 1} 个 hunk 的行数对不上："
                           f"头写 -{old_count}/+{new_count}，实际 -{len(old_block)}/+{len(new_block)}")
        hunks.append({"old_start": old_start, "old_count": old_count,
                      "old": old_block, "new": new_block})
    if not hunks:
        raise CliError("PATCH_EMPTY", "没有找到 @@ -a,b +c,d @@ 形式的 hunk")
    return hunks


def cmd_scene_patch(args) -> dict:
    p = _project(args.project)
    if args.file:
        patch = Path(args.file).expanduser().read_text(encoding="utf-8")
    else:
        # Windows 控制台默认 cp1252 时，sys.stdin 的文本层会按 cp1252 解码。
        # 上游按 UTF-8 送进来的中文 diff 会被解成乱码，hunk 对不上。
        # 这里直接读字节再按 UTF-8 解，绕开控制台编码。
        raw = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") else sys.stdin.read()
        patch = raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw
    hunks = _parse_patch(patch)
    _, lines = _read_script(p)
    start, end = _find_scene(lines, args.scene)
    body = lines[start:end]
    added = removed = 0
    delta = 0
    for idx, h in enumerate(hunks, 1):
        pos = (h["old_start"] if h["old_count"] == 0 else h["old_start"] - 1) + delta
        if pos < 0 or pos > len(body) or body[pos:pos + len(h["old"])] != h["old"]:
            raise CliError(
                "PATCH_CONFLICT",
                f"第 {idx} 个 hunk 对不上「{args.scene}」第 {h['old_start']} 行；"
                "先用 line list 看当前原文",
                scene=args.scene, hunk=idx, at_line=h["old_start"],
                expected=h["old"], actual=body[pos:pos + len(h["old"])])
        body[pos:pos + len(h["old"])] = h["new"]
        delta += len(h["new"]) - len(h["old"])
        added += len(h["new"])
        removed += len(h["old"])
    lines[start:end] = body
    _write_script(p, lines)
    return {"scene": args.scene, "hunks": len(hunks), "added": added,
            "removed": removed, "lines": len(body)}


def cmd_line_list(args) -> dict:
    p = _project(args.project)
    _, lines = _read_script(p)
    start, end = _find_scene(lines, args.scene)
    return {"scene": args.scene, "start": start, "rows": _line_entries(lines, start, end)}


def _line_pos(lines: list[str], label: str, n: int, allow_append: bool = False) -> tuple[int, int, int]:
    start, end = _find_scene(lines, label)
    count = end - start
    if n < 1 or (n > count and not allow_append) or (allow_append and n > count + 1):
        raise CliError("LINE_OUT_OF_RANGE", f"「{label}」幕内只有 {count} 行，没有第 {n} 行",
                       scene=label, lines=count)
    return start, end, start + n - 1


def cmd_line_set(args) -> dict:
    p = _project(args.project)
    _, lines = _read_script(p)
    _, _, idx = _line_pos(lines, args.scene, args.n)
    before = lines[idx]
    lines[idx] = args.text
    _write_script(p, lines)
    return {"scene": args.scene, "n": args.n, "before": before, "after": args.text}


def cmd_line_insert(args) -> dict:
    p = _project(args.project)
    _, lines = _read_script(p)
    start, end, idx = _line_pos(lines, args.scene, args.n, allow_append=True)
    lines.insert(idx, args.text)
    _write_script(p, lines)
    return {"scene": args.scene, "n": args.n, "inserted": args.text, "lines": end - start + 1}


def cmd_line_delete(args) -> dict:
    p = _project(args.project)
    _, lines = _read_script(p)
    _, _, idx = _line_pos(lines, args.scene, args.n)
    removed = lines.pop(idx)
    _write_script(p, lines)
    return {"scene": args.scene, "n": args.n, "removed": removed}


def _asset_pool(p: Path, need: str) -> list[str]:
    first = need.split(" 或 ", 1)[0]
    subs = ["images"] if first.startswith("images/") else (
        ["audio"] if first.startswith("audio/") else ["videos", "images/videos"])
    if first.startswith("images/videos/"):
        subs = ["images/videos", "videos"]
    pool: list[str] = []
    for sub in subs:
        d = p / sub
        if d.is_dir():
            pool += [x.relative_to(p).as_posix() for x in d.rglob("*") if x.is_file()]
    return pool


def _check_suggestions(p: Path, digest: dict) -> list[dict]:
    """把 inspect 的行号缺口翻成「放哪个文件、现有最近的叫什么」。"""
    out: list[dict] = []
    for gap in digest.get("gaps") or []:
        for miss in gap.get("missing") or []:
            need = str(miss.get("need") or "")
            pool = _asset_pool(p, need)
            want = Path(need.split(" 或 ", 1)[0]).stem
            by_stem = {Path(x).stem: x for x in pool}
            closest = [by_stem[n] for n in difflib.get_close_matches(
                want, list(by_stem), n=3, cutoff=0.24)]
            hint = f"把文件放到 {need}"
            if closest:
                hint += "；工程里最接近的是 " + "、".join(closest)
            out.append({"scene": gap.get("label") or "", "line": miss.get("n"),
                        "need": need, "closest": closest, "hint": hint})
    return out


def cmd_check(args) -> dict:
    p = _project(args.project)
    from engine import webpack  # 只有这里需要打包器，inspect 不背这个依赖
    with tempfile.TemporaryDirectory(prefix="myonl_check_") as tmp:
        stat = webpack.build_web(str(p), tmp)
    keep = ("missing", "unsupported", "warnings", "instructions", "images",
            "audio", "videos", "size_mb", "zip_mb")
    data = {k: stat[k] for k in keep if k in stat}
    data["suggestions"] = _check_suggestions(p, _digest(p))
    return data


def cmd_build(args) -> dict:
    p = _project(args.project)
    from engine import webpack
    if args.web:
        stat = webpack.build_web(str(p), args.web, title=args.title or "")
    elif args.single:
        stat = webpack.build_single(str(p), args.single, title=args.title or "")
    else:
        raise CliError("TARGET_REQUIRED", "要指定 --web 目录或 --single 文件")
    return {"target": args.web or args.single,
            **{k: stat[k] for k in ("missing", "unsupported", "warnings", "title")
               if k in stat}}


def _lib_load(path: str) -> tuple[Path, dict]:
    f = Path(path).expanduser().resolve()
    if not f.is_file():
        raise CliError("LIB_NOT_FOUND", f"没有这个文件：{path}")
    try:
        lib = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CliError("LIB_BAD_JSON", f"读不了作品库：{exc}")
    if not isinstance(lib, dict) or lib.get("myonl") not in ("lib", "lib-delta"):
        raise CliError("LIB_NOT_LIB", "不是 MYONL 作品库 JSON（缺 myonl:\"lib\" 标记）")
    return f, lib


def _lib_rows(lib: dict) -> list[dict]:
    rows = []
    for it in lib.get("projects") or []:
        if not isinstance(it, dict):
            continue
        text = str(it.get("text") or "")
        rows.append({"name": it.get("name") or "", "chars": len(text.encode("utf-8")),
                     "lines": text.count("\n") + 1})
    return rows


def cmd_library_list(args) -> dict:
    f, lib = _lib_load(args.file)
    return {"file": f.name, "v": lib.get("v"), "projects": _lib_rows(lib),
            "assets": len(lib.get("assets") or {}), "audio": len(lib.get("audio") or {}),
            "movies": len(lib.get("movies") or {})}


_MIME_EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
             "image/gif": ".gif", "audio/mpeg": ".mp3", "audio/ogg": ".ogg",
             "audio/wav": ".wav", "video/mp4": ".mp4", "video/webm": ".webm"}
_MEDIA_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp3", ".ogg", ".wav",
               ".mp4", ".webm"}


def _data_uri_parts(value: str) -> tuple[str, bytes] | None:
    """`data:image/png;base64,xxx` → (".png", bytes)；不是 data URI 返回 None。"""
    if not isinstance(value, str) or not value.startswith("data:") or "," not in value:
        return None
    head, body = value.split(",", 1)
    if ";base64" not in head:
        return None
    mime = head[5:].split(";", 1)[0].strip().lower()
    try:
        return _MIME_EXT.get(mime, ""), base64.b64decode(body, validate=False)
    except (ValueError, TypeError):
        return None


def _safe_dir_name(name: str) -> str:
    bad = '\\/:*?"<>|'
    out = "".join("_" if ch in bad or ord(ch) < 32 else ch for ch in (name or "")).strip()
    return out[:80] or "作品"


def cmd_library_unpack(args) -> dict:
    """手机导出的作品库 → 电脑上的工程目录，好让 AI 在电脑上改。"""
    f, lib = _lib_load(args.file)
    projects = [it for it in (lib.get("projects") or []) if isinstance(it, dict)]
    if not projects:
        raise CliError("LIB_EMPTY", "这份作品库里没有作品")
    if args.project:
        picked = [it for it in projects if (it.get("name") or "") == args.project]
        if not picked:
            raise CliError("SCENE_NOT_FOUND", f"作品库里没有「{args.project}」",
                           scenes=[it.get("name") or "" for it in projects])
    else:
        picked = projects
    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    roots, files = [], 0
    for it in picked:
        name = it.get("name") or "作品"
        root = out / _safe_dir_name(name)
        root.mkdir(parents=True, exist_ok=True)
        text = str(it.get("text") or "")
        (root / "script.gal").write_text(text if text.endswith("\n") else text + "\n",
                                         encoding="utf-8")
        cfg = root / "config.json"
        if not cfg.is_file():
            cfg.write_text(json.dumps({"window_title": name}, ensure_ascii=False, indent=2),
                           encoding="utf-8")
        for group, sub in (("assets", "images"), ("audio", "audio"), ("movies", "movies")):
            for key, val in (lib.get(group) or {}).items():
                parts = _data_uri_parts(val)
                if not parts:
                    continue
                ext, blob = parts
                name_key = "".join("_" if ch in '\\/:*?"<>|' or ord(ch) < 32 else ch
                                   for ch in str(key)) or "素材"
                d = root / sub
                d.mkdir(exist_ok=True)
                for existing in d.iterdir():
                    if existing.is_file() and existing.stem == name_key \
                            and existing.suffix.lower() in _MEDIA_EXTS:
                        existing.unlink()
                (d / (name_key + ext)).write_bytes(blob)
                files += 1
        roots.append(str(root))
    return {"file": f.name, "projects": [p.get("name") or "" for p in picked],
            "roots": roots, "media_files": files}


def cmd_library_pack(args) -> dict:
    """电脑上的工程目录 → 手机能导入的作品库 JSON（素材编成 data URI）。

    给 `--base` 时只回传相对这份手机作品库发生变化的作品与素材；
    手机端识别 `myonl:"lib-delta"` 后合并，不拿增量包覆盖整库。
    """
    p = _project(args.project)
    text = (p / "script.gal").read_text(encoding="utf-8")
    name = args.name or p.name
    groups: dict[str, dict] = {"assets": {}, "audio": {}, "movies": {}}
    kinds: dict[str, str] = {}
    for sub, group, kind in (("images", "assets", "image"), ("audio", "audio", "audio"),
                             ("movies", "movies", "movie")):
        d = p / sub
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir()):
            if not f.is_file() or f.suffix.lower() not in _MEDIA_EXTS:
                continue
            mime = ("image/png" if f.suffix.lower() == ".png" else
                    "image/jpeg" if f.suffix.lower() in (".jpg", ".jpeg") else
                    "image/webp" if f.suffix.lower() == ".webp" else
                    "image/gif" if f.suffix.lower() == ".gif" else
                    "audio/mpeg" if f.suffix.lower() == ".mp3" else
                    "audio/ogg" if f.suffix.lower() == ".ogg" else
                    "audio/wav" if f.suffix.lower() == ".wav" else
                    "video/mp4" if f.suffix.lower() == ".mp4" else "video/webm")
            b64 = base64.b64encode(f.read_bytes()).decode("ascii")
            groups[group][f.stem] = f"data:{mime};base64,{b64}"
            kinds[f.stem] = kind
    now = int(time.time())
    project = {"name": name, "text": text, "ctime": now, "mtime": now}
    if args.base:
        _, base = _lib_load(args.base)
        old = next((x for x in (base.get("projects") or [])
                    if isinstance(x, dict) and (x.get("name") or "") == name), None)
        changed = not old or str(old.get("text") or "") != text
        if not changed:
            project = dict(old)
        kept_groups: dict[str, dict] = {"assets": {}, "audio": {}, "movies": {}}
        skipped = 0
        for group in kept_groups:
            old_group = base.get(group) if isinstance(base.get(group), dict) else {}
            for key, val in groups[group].items():
                if old_group.get(key) == val:
                    skipped += 1
                else:
                    kept_groups[group][key] = val
        lib = {"myonl": "lib-delta", "v": 3, "current": name,
               "projects": [project] if changed else [],
               "assets": kept_groups["assets"], "audio": kept_groups["audio"],
               "movies": kept_groups["movies"],
               "kinds": {k: v for k, v in kinds.items()
                         if k in {x for g in kept_groups.values() for x in g}},
               "meta": {"base_project": name, "project_changed": changed,
                        "unchanged_assets": skipped}}
    else:
        lib = {"myonl": "lib", "v": 3, "current": name,
               "projects": [project],
               "assets": groups["assets"], "audio": groups["audio"],
               "movies": groups["movies"], "kinds": kinds}
    out = Path(args.out).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(lib, ensure_ascii=False, separators=(",", ":"))
    out.write_text(raw, encoding="utf-8")
    if args.base:
        return {"out": str(out), "bytes": len(raw.encode("utf-8")),
                "delta": True, "project_changed": bool(lib["projects"]),
                "assets": len(lib["assets"]), "audio": len(lib["audio"]),
                "movies": len(lib["movies"]),
                "unchanged_assets": lib["meta"]["unchanged_assets"],
                "note": "手机上用「导入作品库」合并这个增量；不会删掉库里没改的作品"}
    return {"out": str(out), "bytes": len(raw.encode("utf-8")),
            "assets": len(groups["assets"]), "audio": len(groups["audio"]),
            "movies": len(groups["movies"]),
            "note": "手机上用「导入作品库」选这个文件；素材是 base64，文件会偏大"}


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="myonl_cli", description="MYONL 机器接入口（JSON 输出）")
    ap.add_argument("--human", action="store_true", help="人类可读输出（默认 JSON）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def proj(sp):
        sp.add_argument("--project", "-p", default=".", help="作品目录（含 script.gal）")

    s = sub.add_parser("inspect", help="工程摘要（不吐正文）")
    proj(s); s.set_defaults(fn=cmd_inspect)

    s = sub.add_parser("scene", help="幕操作")
    sc = s.add_subparsers(dest="scene_cmd", required=True)
    a = sc.add_parser("list"); proj(a); a.set_defaults(fn=cmd_scene_list)
    a = sc.add_parser("text"); proj(a); a.add_argument("--scene", required=True); a.set_defaults(fn=cmd_scene_text)
    a = sc.add_parser("add"); proj(a); a.add_argument("--label", required=True)
    a.add_argument("--text", default=""); a.set_defaults(fn=cmd_scene_add)
    a = sc.add_parser("patch", help="按 unified diff 改一幕（--file 或 stdin）")
    proj(a); a.add_argument("--scene", required=True)
    a.add_argument("--file", default=""); a.add_argument("--stdin", action="store_true")
    a.set_defaults(fn=cmd_scene_patch)

    s = sub.add_parser("line", help="按「幕内第几行」改，不重写全文")
    ln = s.add_subparsers(dest="line_cmd", required=True)
    a = ln.add_parser("list"); proj(a); a.add_argument("--scene", required=True); a.set_defaults(fn=cmd_line_list)
    for name, fn in (("set", cmd_line_set), ("insert", cmd_line_insert), ("delete", cmd_line_delete)):
        a = ln.add_parser(name); proj(a); a.add_argument("--scene", required=True)
        a.add_argument("--n", type=int, required=True); a.add_argument("--text", default="")
        a.set_defaults(fn=fn)

    s = sub.add_parser("check", help="只体检打包，不产出")
    proj(s); s.set_defaults(fn=cmd_check)

    s = sub.add_parser("build", help="导出网页包或单文件")
    proj(s); s.add_argument("--web"); s.add_argument("--single"); s.add_argument("--title", default="")
    s.set_defaults(fn=cmd_build)

    s = sub.add_parser("library", help="手机作品库 JSON（只读查看；unpack/pack 做搬运）")
    lb = s.add_subparsers(dest="lib_cmd", required=True)
    a = lb.add_parser("list"); a.add_argument("--file", required=True)
    a.set_defaults(fn=cmd_library_list)
    a = lb.add_parser("unpack"); a.add_argument("--file", required=True)
    a.add_argument("--out", required=True); a.add_argument("--project", default="")
    a.set_defaults(fn=cmd_library_unpack)
    a = lb.add_parser("pack"); a.add_argument("--project", "-p", required=True)
    a.add_argument("--out", required=True); a.add_argument("--name", default="")
    a.add_argument("--base", default="", help="可选的手机作品库；给了就只回传改动部分")
    a.set_defaults(fn=cmd_library_pack)
    return ap


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # Windows 控制台默认 GBK，JSON 会乱
    except (AttributeError, ValueError):
        pass
    args = _parser().parse_args(argv)
    return _wrap(args.fn, args)


if __name__ == "__main__":
    raise SystemExit(main())
