# -*- coding: utf-8 -*-
"""P286 拆文件后，P352 再拆到组件层：旧测试读「整份编辑器根样式」的口径不变。

`editor.css` / `mobile.css` 现在是入口，只写 `@import`；真实规则按职责放在
`editor/css/` 与 `editor/css/mobile/`。这里按 `@import` 顺序递归展开，
文本等价于拆分前的整份根样式（不含入口注释与 import 行）。

补丁层（strip / ui-fix / perf）与 mobile/ 区样式（home.css / ui-layout.css）
本来就有各自的读取测试，不并入这里。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "editor"

# 拆分出来的两段，顺序 = index.html 里的 link 顺序。
_SPLIT_FILES = ("editor.css", "mobile.css")

_IMPORT_RE = re.compile(r'@import\s+url\("([^"]+)"\)\s*;')


def _read_with_imports(path: Path, seen: set[Path] | None = None) -> str:
    """递归展开本地 @import；查询串只用于破缓存，落盘路径要丢掉。"""
    seen = seen if seen is not None else set()
    resolved = path.resolve()
    if resolved in seen:
        return ""
    seen.add(resolved)
    text = path.read_text(encoding="utf-8")
    out: list[str] = []
    for line in text.splitlines(keepends=True):
        m = _IMPORT_RE.search(line)
        if not m:
            out.append(line)
            continue
        url = m.group(1).split("?", 1)[0]
        target = EDITOR / url.lstrip("/")
        out.append(_read_with_imports(target, seen))
    return "".join(out)


def editor_css_text() -> str:
    """根样式按 index.html 的 link 顺序拼接、并展开组件 import 后的全文。"""
    return "".join(_read_with_imports(EDITOR / name) for name in _SPLIT_FILES)
