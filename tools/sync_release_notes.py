#!/usr/bin/env python3
"""把 docs/CHANGELOG.md 的发版条目生成为 App 内的更新日志数据。

手机端离线，不能去 GitHub 拉日志；页面必须随安装包走。这里只保留
现行版本线（001.*），按 CHANGELOG 顶部的版本顺序生成，最新一版标“当前”。

用法：py -3 tools/sync_release_notes.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "docs" / "CHANGELOG.md"
VERSION_FILE = ROOT / "engine" / "_version.py"
OUT = ROOT / "editor" / "release_notes.js"

MAX_RELEASES = 5
CURRENT_LINE = "001."

_HEAD = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})\s+·\s+v([0-9.]+)\s*$")
_ITEM = re.compile(r"^(?:(\d+)\.|[-*])\s+(.*)$")
_BOLD = re.compile(r"^\*\*(.+?)\*\*$")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_STOP = re.compile(r"^\*\*(?:验收数字|已知上限|已知问题)")


def _clean(text: str) -> str:
    text = _LINK.sub(r"\1", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return re.sub(r"\s+", " ", text.replace("**", "")).strip()


def _split_item(text: str) -> dict:
    """“标题。正文”拆成两段；拆不出来就整句放正文。"""
    m = re.match(r"^([^。]{4,28})。\s+(.+)$", text)
    if m:
        return {"t": m.group(1).strip(), "d": m.group(2).strip()}
    return {"t": "", "d": text}


def parse_changelog(text: str) -> list:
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

    notes = []
    for section in sections:
        if not section["version"].startswith(CURRENT_LINE):
            continue
        items = []
        for raw in section["lines"]:
            line = raw.strip()
            if not line:
                continue
            if _STOP.match(line):
                break
            m = _ITEM.match(line)
            if not m:
                continue
            body = _clean(m.group(2))
            if not body or body.startswith("这一版没有改玩法代码"):
                continue
            items.append(_split_item(body))
        if items:
            notes.append({
                "version": section["version"],
                "date": section["date"],
                "items": items,
            })
        if len(notes) >= MAX_RELEASES:
            break
    return notes


def current_version() -> str:
    m = re.search(r'^VERSION\s*=\s*"([^"]+)"', VERSION_FILE.read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else ""


def build_notes() -> list:
    notes = parse_changelog(CHANGELOG.read_text(encoding="utf-8"))
    if not notes:
        raise SystemExit("CHANGELOG 里没有现行版本线（001.*）的发版条目")
    version = current_version()
    for n in notes:
        n["current"] = n["version"] == version
    if not notes[0]["current"]:
        raise SystemExit(
            "CHANGELOG 顶部是 v%s，engine/_version.py 是 v%s；先对齐再生成"
            % (notes[0]["version"], version)
        )
    return notes


def render_js(notes: list) -> str:
    data = json.dumps(notes, ensure_ascii=False, indent=2)
    return """/* 由 tools/sync_release_notes.py 从 docs/CHANGELOG.md 生成；每次发版后重跑，别手改。 */
(function () {
  var NOTES = %s;
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c];
    });
  }
  window.MYONL_RELEASE_NOTES = NOTES;
  window.MYONLReleaseLogHtml = function () {
    var out = '<div class="m-log-lead">按发版倒序。只列下载新版后能感觉到的变化。</div>';
    for (var i = 0; i < NOTES.length; i++) {
      var n = NOTES[i];
      out += '<div class="m-log-card"><div class="m-log-head">' +
        '<span class="m-log-v">v' + esc(n.version) + '</span>' +
        '<span class="m-log-date">' + esc(n.date) + '</span>' +
        (n.current ? '<span class="m-log-cur">当前</span>' : '') +
        '</div><ul class="m-log-list">';
      for (var j = 0; j < n.items.length; j++) {
        var it = n.items[j];
        out += '<li>' + (it.t ? '<b>' + esc(it.t) + '</b>。 ' : '') +
          esc(it.d) + '</li>';
      }
      out += '</ul></div>';
    }
    out += '<div class="m-log-foot">更早的版本留在项目的 CHANGELOG.md；安装包只带当前版本线的发版摘要。</div>';
    return out;
  };
})();
""" % data


def main() -> int:
    notes = build_notes()
    OUT.write_text(render_js(notes), encoding="utf-8")
    print("写入 %s：%d 个版本，最新 v%s" % (
        OUT.relative_to(ROOT), len(notes), notes[0]["version"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
