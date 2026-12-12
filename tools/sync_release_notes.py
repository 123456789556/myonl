#!/usr/bin/env python3
"""把 docs/CHANGELOG.md 的发版条目生成为 App 内的更新日志数据。

手机端离线，不能去 GitHub 拉日志；页面必须随安装包走。这里只保留
现行版本线（VERSION 的第一段），按 CHANGELOG 顶部的版本顺序生成。

CHANGELOG 的每个现行版本必须用 `<!-- app-log:start -->` 和
`<!-- app-log:end -->` 圈出「下载后能感觉到的改动」。标记外可以写验收数字、
已知上限和内部说明，生成器不会带进安装包。缺标记、括号不配对、条目为空、
版本倒序错、版本线与 VERSION 不一致，都会直接失败，不静默出半份日志。

用法：
    py -3 tools/sync_release_notes.py            # 重写 editor/release_notes.js
    py -3 tools/sync_release_notes.py --check    # 只校验，过期返回 1
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "docs" / "CHANGELOG.md"
VERSION_FILE = ROOT / "engine" / "_version.py"
OUT = ROOT / "editor" / "release_notes.js"

SCHEMA_VERSION = 1
MARK_START = "<!-- app-log:start -->"
MARK_END = "<!-- app-log:end -->"

_HEAD = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})\s+·\s+v([0-9]+(?:\.[0-9]+)+)\s*$")
_SUB = re.compile(r"^###\s+(.+?)\s*$")
_ITEM = re.compile(r"^(?:(\d+)\.|[-*])\s+(.*)$")
_BOLD = re.compile(r"^\*\*(.+?)\*\*$")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_VERSION_PART = re.compile(r"^\d{3}\.\d{3}\.\d{3}\.\d{3}\.\d{3}$")
_STOP = re.compile(r"^\*\*(?:验收数字|已知上限|已知问题)")


def _clean(text: str) -> str:
    text = _LINK.sub(r"\1", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return re.sub(r"\s+", " ", text.replace("**", "")).strip()


def _split_item(text: str) -> dict:
    """“标题。正文”拆成两段；拆不出来就整句放正文。"""
    m = re.match(r"^([^。]{2,40})。\s+(.+)$", text)
    if m:
        return {"title": m.group(1).strip(), "detail": m.group(2).strip()}
    return {"title": "", "detail": text}


def current_version() -> str:
    if not VERSION_FILE.is_file():
        raise SystemExit("找不到 engine/_version.py，无法确定当前版本")
    m = re.search(r'^VERSION\s*=\s*"([^"]+)"', VERSION_FILE.read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit("engine/_version.py 里没有 VERSION = \"...\"")
    version = m.group(1)
    if not _VERSION_PART.match(version):
        raise SystemExit("版本号不是五段补零制：%s" % version)
    return version


def _line_of(version: str) -> str:
    return version.split(".", 1)[0]


def _version_key(version: str) -> tuple:
    return tuple(int(part) for part in version.split("."))


def _sections(text: str) -> list:
    sections = []
    current = None
    for line in text.splitlines():
        m = _HEAD.match(line.strip())
        if m:
            if current:
                sections.append(current)
            current = {"date": m.group(1), "version": m.group(2), "lines": []}
        elif current is not None:
            current["lines"].append(line)
    if current:
        sections.append(current)
    return sections


def _summary(lines: list, start: int) -> str:
    for raw in lines[:start]:
        line = raw.strip()
        if not line:
            continue
        m = _BOLD.match(line)
        if m and not _STOP.match(line):
            return _clean(m.group(1))
    return ""


def _block(section: dict) -> tuple:
    lines = section["lines"]
    starts = [i for i, line in enumerate(lines) if line.strip() == MARK_START]
    ends = [i for i, line in enumerate(lines) if line.strip() == MARK_END]
    where = "CHANGELOG v%s" % section["version"]
    if len(starts) != 1 or len(ends) != 1:
        raise SystemExit(
            "%s 的 app-log 标记不完整：要一开一合，实际 start=%d, end=%d"
            % (where, len(starts), len(ends))
        )
    start, end = starts[0], ends[0]
    if end <= start:
        raise SystemExit("%s 的 app-log 标记顺序反了" % where)
    return lines[start + 1:end], start


def _parse_block(section: dict) -> dict:
    block, start = _block(section)
    summary = _summary(section["lines"], start)
    groups = [{"title": "", "items": []}]
    for raw in block:
        line = raw.strip()
        if not line:
            continue
        m = _SUB.match(line)
        if m:
            title = _clean(m.group(1))
            if not title:
                raise SystemExit("CHANGELOG v%s 有小标题但没字" % section["version"])
            groups.append({"title": title, "items": []})
            continue
        m = _BOLD.match(line)
        if m:
            if _STOP.match(line):
                raise SystemExit(
                    "CHANGELOG v%s 把「%s」圈进了 app-log；验收/上限必须留在标记外"
                    % (section["version"], _clean(m.group(1)))
                )
            title = _clean(m.group(1))
            if not title:
                raise SystemExit("CHANGELOG v%s 有分组标题但没字" % section["version"])
            groups.append({"title": title, "items": []})
            continue
        m = _ITEM.match(line)
        if not m:
            raise SystemExit(
                "CHANGELOG v%s 的 app-log 区间有无法归类的内容：%s"
                % (section["version"], line[:60])
            )
        body = _clean(m.group(2))
        if not body:
            raise SystemExit("CHANGELOG v%s 有空改动点" % section["version"])
        groups[-1]["items"].append(_split_item(body))
    groups = [{"title": g["title"], "items": g["items"]} for g in groups if g["items"]]
    count = sum(len(g["items"]) for g in groups)
    if not count:
        raise SystemExit("CHANGELOG v%s 的 app-log 区间没有改动点" % section["version"])
    return {"summary": summary, "sections": groups, "item_count": count}


def build_payload() -> dict:
    version = current_version()
    line = _line_of(version)
    notes = []
    for section in _sections(CHANGELOG.read_text(encoding="utf-8")):
        if not section["version"].startswith(line + "."):
            continue
        if not _VERSION_PART.match(section["version"]):
            raise SystemExit(
                "CHANGELOG v%s 不是五段补零制；现行版本线只收 %s.*"
                % (section["version"], line)
            )
        item = _parse_block(section)
        notes.append({
            "version": section["version"],
            "date": section["date"],
            "summary": item["summary"],
            "item_count": item["item_count"],
            "sections": item["sections"],
            "current": section["version"] == version,
        })

    if not notes:
        raise SystemExit("CHANGELOG 里没有现行版本线（%s.*）的发版条目" % line)
    versions = [n["version"] for n in notes]
    if len(versions) != len(set(versions)):
        raise SystemExit("CHANGELOG 里现行版本线有重复版本号")
    if versions != sorted(versions, key=_version_key, reverse=True):
        raise SystemExit("CHANGELOG 的现行版本线没有按版本倒序排")
    for n in notes:
        try:
            parsed = dt.date.fromisoformat(n["date"])
        except ValueError:
            raise SystemExit("CHANGELOG v%s 的日期不是 YYYY-MM-DD" % n["version"])
        if parsed.isoformat() != n["date"]:
            raise SystemExit("CHANGELOG v%s 的日期不是 YYYY-MM-DD" % n["version"])
        if n["item_count"] != sum(len(s["items"]) for s in n["sections"]):
            raise SystemExit("CHANGELOG v%s 的改动点数对不上" % n["version"])
    if notes[0]["version"] != version:
        raise SystemExit(
            "CHANGELOG 顶部是 v%s，engine/_version.py 是 v%s；先对齐再生成"
            % (notes[0]["version"], version)
        )
    if sum(1 for n in notes if n["current"]) != 1:
        raise SystemExit("当前版本必须在现行版本线里出现且只出现一次")

    return {
        "schema_version": SCHEMA_VERSION,
        "line": line,
        "current_version": version,
        "releases": notes,
    }


def render_js(payload: dict) -> str:
    data = json.dumps(payload, ensure_ascii=False, indent=2)
    return (
        "/* 由 tools/sync_release_notes.py 从 docs/CHANGELOG.md 生成；"
        "schema=%d，别手改。 */\n"
        "window.MYONL_RELEASE_DATA = %s;\n" % (SCHEMA_VERSION, data)
    )


def main(argv: list[str] | None = None) -> int:
    argv = list(argv if argv is not None else sys.argv[1:])
    payload = build_payload()
    text = render_js(payload)
    current = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
    if "--check" in argv:
        if current != text:
            print("release_notes.js 已过期；先跑 py -3 tools/sync_release_notes.py")
            return 1
        print("release_notes.js 与 CHANGELOG 一致：%d 个版本，最新 v%s"
              % (len(payload["releases"]), payload["current_version"]))
        return 0
    if argv:
        raise SystemExit("未知参数：%s" % " ".join(argv))
    if current == text:
        print("release_notes.js 未变化：%d 个版本，最新 v%s"
              % (len(payload["releases"]), payload["current_version"]))
        return 0
    OUT.write_text(text, encoding="utf-8")
    print("写入 %s：%d 个版本，最新 v%s"
          % (OUT.relative_to(ROOT), len(payload["releases"]), payload["current_version"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
