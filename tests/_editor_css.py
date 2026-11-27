# -*- coding: utf-8 -*-
"""P286 拆文件后：旧测试读「整份编辑器根样式」的口径不变。

`editor.css` 按职责切成两段：`editor.css`（变量 / 基础 / 桌面端壳与面板）+
`mobile.css`（移动端 / h5 / 横屏适配），link 加载顺序与拆分前 editor.css 内部顺序一致。
这里把两段按原顺序拼回来，文本等价于拆分前的整份 editor.css。

补丁层（strip / ui-fix / perf）与 mobile/ 区样式（home.css / ui-layout.css）
本来就有各自的读取测试，不并入这里。
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "editor"

# 拆分出来的两段，顺序 = 原 editor.css 内部先后。
_SPLIT_FILES = ("editor.css", "mobile.css")


def editor_css_text() -> str:
    """两段根样式按原顺序拼接的全文（字节等价于拆分前的 editor.css）。"""
    return "".join((EDITOR / name).read_text(encoding="utf-8") for name in _SPLIT_FILES)
