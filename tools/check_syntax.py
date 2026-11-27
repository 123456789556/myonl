# -*- coding: utf-8 -*-
"""全仓静态体检：语法层三道闸（不跑逻辑，只保证「能被解析」）。

为什么有这一条：
    pytest 只覆盖 Python，pyright 只看类型；**前端那一半没有任何语法门禁**。
    历史上真发生过两件事：`mobile.css` 少一个 `}`，浏览器静默吞掉后面一整段样式，
    直到有人发现「某个块没生效」才回头查；另一次 JS 少一个括号，编辑器整屏白掉。
    这两类错都不需要读逻辑就能抓住——`node --check` 和数花括号就够。

检查三样：
    1) 每个 .js：`node --check`（本机没有 node 就跳过这一项，不假装通过）
    2) 每个 .css：`{` 与 `}` 数量必须相等（CSS 没有容错，少一个等于后面全丢）
    3) 每个 .py：`py_compile`（语法层）

跳过：dist/ node_modules/ .git/ __pycache__/ .pytest_cache/（构建产物与缓存不参与）

退出码：0 全绿；1 有语法错；2 环境缺 node（仍然完成其余两项）
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {"dist", "node_modules", ".git", "__pycache__", ".pytest_cache"}


def _walk(suffix: str) -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    for p in ROOT.rglob("*" + suffix):
        rel = p.relative_to(ROOT).as_posix()
        if any(part in SKIP_PARTS for part in p.relative_to(ROOT).parts):
            continue
        out.append((p, rel))
    return out


def main() -> int:
    bad: list[tuple[str, str, str]] = []
    node = shutil.which("node")

    if node:
        files = _walk(".js")
        for p, rel in files:
            r = subprocess.run([node, "--check", str(p)],
                               capture_output=True, text=True, encoding="utf-8")
            if r.returncode != 0:
                first = (r.stderr or "").strip().splitlines()[:2]
                bad.append(("js", rel, " / ".join(first)))
        print("js  %3d 个，语法错 %d" % (len(files), sum(1 for b in bad if b[0] == "js")))
    else:
        print("js  跳过（本机没有 node，这一项没验，不算通过）")

    css_files = _walk(".css")
    for p, rel in css_files:
        text = p.read_text(encoding="utf-8")
        op, cl = text.count("{"), text.count("}")
        if op != cl:
            bad.append(("css", rel, f"{{ {op} 个 / }} {cl} 个"))
    print("css %3d 个，括号不平衡 %d" % (len(css_files), sum(1 for b in bad if b[0] == "css")))

    py_files = _walk(".py")
    for p, rel in py_files:
        r = subprocess.run([sys.executable, "-m", "py_compile", str(p)],
                           capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            first = (r.stderr or "").strip().splitlines()[:2]
            bad.append(("py", rel, " / ".join(first)))
    print("py  %3d 个，语法错 %d" % (len(py_files), sum(1 for b in bad if b[0] == "py")))

    if bad:
        print("\n静态体检红了 %d 处：" % len(bad))
        for kind, rel, why in bad:
            print("  - [%s] %s：%s" % (kind, rel, why))
        return 1
    print("\n静态体检全绿（%d js / %d css / %d py）" % (
        len(_walk(".js")) if node else 0, len(css_files), len(py_files)))
    return 0 if node else 2


if __name__ == "__main__":
    sys.exit(main())
