# -*- coding: utf-8 -*-
"""P355：工作台卡片与场景页头共用的“剧本到底有多少句/字/指令”。

以前这三样各算一套：
  - /api/home 的 ins 是指令数，卡片标签却写“句”；
  - 编辑器 countChars 看到行首 @ 就跳过，把台词全漏光；
  - 预览把指令序号当源码行号。
这里按源码行算，不按执行后的 op 树算：被 @if 包住的台词也是剧本里的台词，
解析器执行时可能不走那条分支，但作者写了的字必须算进去。
规则与 editor/offline_refs.js 的 sayOfLine / countChars 对齐。
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple


def _say_of_line(line: str) -> Optional[Tuple[str, str, bool, bool]]:
    t = (line or "").strip()
    if not t or t.startswith("#"):
        return None
    if t == "@":
        return "", "", True, False
    if t.startswith("@[["):
        close = t.find("]]", 3)
        if close > 3:
            inner = t[3:close].strip()
            rest = t[close + 2:].strip()
            if rest:
                return inner, rest, False, True
            return "", inner, False, True
        return None
    if t.startswith("@["):
        depth = 0
        close = -1
        for k in range(2, len(t)):
            ch = t[k]
            if ch == "[":
                depth += 1
            elif ch == "]":
                if depth == 0:
                    close = k
                    break
                depth -= 1
        if close > 2:
            who = t[2:close].strip()
            rest = t[close + 1:].strip()
            if who:
                return who, rest, not bool(rest), False
        return None
    if not t.startswith("@") or not re.match(r"^@\s", t):
        return None
    body = t[1:].strip()
    if not body:
        return None
    return "", body, False, False


def says_of(text: str) -> List[dict]:
    lines = (text or "").replace("\ufeff", "").split("\n")
    out: List[dict] = []
    i = 0
    while i < len(lines):
        s = _say_of_line(lines[i])
        if s:
            who, body, nxt, nvl = s
            if nxt:
                nx = lines[i + 1].strip() if i + 1 < len(lines) else ""
                if nx and not nx.startswith("@") and not nx.startswith("#"):
                    body = nx
                    i += 1
            if body:
                out.append({"who": who, "text": body, "nvl": nvl, "line": i + 1})
        i += 1
    return out


def count_says(text: str) -> int:
    return len(says_of(text))


def count_chars(text: str) -> int:
    lines = (text or "").replace("\ufeff", "").split("\n")
    n = 0
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if not s or s.startswith("#"):
            i += 1
            continue
        if s.startswith(">"):
            choice = re.sub(r"->\s*\S+\s*$", "", s).lstrip(">").strip()
            n += len(re.sub(r"\s", "", choice))
            i += 1
            continue
        said = _say_of_line(s)
        if said:
            who, body, nxt, _nvl = said
            if nxt:
                nx = lines[i + 1].strip() if i + 1 < len(lines) else ""
                if nx and not nx.startswith("@") and not nx.startswith("#"):
                    body = nx
                    i += 1
            n += len(re.sub(r"\s", "", body))
        i += 1
    return n


def count_ins(text: str) -> int:
    return sum(
        1
        for line in (text or "").split("\n")
        if (s := line.strip()).startswith("@") and not re.match(r"^@label(?:\s|$)", s)
    )


def stats(text: str) -> Dict[str, int]:
    return {"says": count_says(text), "chars": count_chars(text), "ins": count_ins(text)}
