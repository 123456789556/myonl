"""版本号的唯一真源（四段补零制）。

为什么单独一个文件：以前有三处各自写自己的版本 ——
  `engine/__init__.py` 的 `__version__`、`tools/build_release_zip.py` 的
  `DEFAULT_VERSION`、git tag，三个数字互不校验，同一份代码在三个地方自称三个版本。

现在只有这一处是真源：`VERSION`。其余全部从这里推导：
  - `engine.__version__`（`/api/version` → 桌面状态栏「MYONL v…」）
  - `tools/build_release_zip.py` 的 DEFAULT_VERSION（exe 发行包名）
  - CI 在 tag 推送时拿 tag 与它比对，不一致直接红

## 版本线口径（四段补零）

格式：`NNN.NNN.NNN.NNN`，四段、每段三位补零；`001.000.000.000` 只是没发布的占位，
首个公开发布从 `001.000.000.001` 起算（作者 2026-11-28 拍板：这次发布算 1）。
旧 `1.2.x` 三段线已作废，与新线**无换算**（旧线历史只留在 git 与 CHANGELOG）。

段含义：
  - a 段（第 1 段）：大版本；**不参与** Android versionCode 映射；
  - b 段（第 2 段）：能力档；
  - c 段（第 3 段）：修正档；
  - d 段（第 4 段）：构建 / 改动点档。

发版口径：
  - 一次发布有几个改动点，d 段就加几（改 1 点 +1，改 3 点 +3，改 5 点 +5）；
  - 满 1000 向高位进位：`997 + 5 = 1002` → c+1、d=002，得 `001.000.001.002`；
  - 不归零、不回退。

tag 名 = `v` + 版本原文（`v001.000.000.001`）。
产物名：`MYONL-<版本>.apk` / `MYONL-<版本>-editor-win.zip`（文件名不带 v）。

Android versionCode 映射 = `b*1000000 + c*1000 + d + 1`（a 段不参与），上限 2100000000。
那个 +1 是给起点留位：`001.000.000.000` 若按原式算出 0，Android 硬要求 versionCode ≥1
会拒装；而只把 0 夹成 1 又会让 `001.000.000.000` 和 `001.000.000.001` 撞成同一个码。
所以整体 +1 偏移，保证每版一个独立码、严格单调（.000 → 1、.001 → 2…）。

改这里不需要动 `engine/editor.py`（行数预算紧张，零余量）。
"""
from __future__ import annotations

import re

# 与 tag 是「v + 原文」的关系：tag = "v" + VERSION。四段三位补零，不许带 rc/beta/dev 后缀。
VERSION = "001.000.000.007"

_SEG = r"[0-9]{3}"
_VERSION_RE = re.compile(rf"^({_SEG})\.({_SEG})\.({_SEG})\.({_SEG})$")

VERSION_CODE_MAX = 2_100_000_000


def parse(version: str) -> tuple[int, int, int, int]:
    """把四段版本号解析成 `(a, b, c, d)`；格式非法抛 `ValueError`。"""
    m = _VERSION_RE.match(str(version or "").strip())
    if not m:
        raise ValueError(f"版本号不是 NNN.NNN.NNN.NNN 四段三位格式：{version!r}")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)))


def format_version(a: int, b: int, c: int, d: int) -> str:
    """四段各自三位补零，拼回版本号原文。"""
    return f"{a:03d}.{b:03d}.{c:03d}.{d:03d}"


def bump(version: str, step: int) -> str:
    """版本号 +step：step 就是本次改动点数量，改几点加几；满 1000 向高位进位。

    step 接受任意正整数（1、2、3…），0 或负数抛 `ValueError`；版本格式非法抛 `ValueError`。
    """
    if isinstance(step, bool) or not isinstance(step, int) or step < 1:
        raise ValueError(f"bump 步长必须是正整数（本次改动点数量）：{step!r}")
    a, b, c, d = parse(version)
    d += step
    carry, d = divmod(d, 1000)
    c += carry
    carry, c = divmod(c, 1000)
    b += carry
    carry, b = divmod(b, 1000)
    a += carry
    return format_version(a, b, c, d)


def version_code(version: str) -> int:
    """Android versionCode = `b*1_000_000 + c*1_000 + d + 1`（a 段不参与）。

    +1 是起点留位：不 +1 则 `001.000.000.000` 得 0（Android 拒装），
    只把 0 夹成 1 又会与 `001.000.000.001` 撞码。超上限抛 `ValueError`。
    """
    _a, b, c, d = parse(version)
    code = b * 1_000_000 + c * 1_000 + d + 1
    if code > VERSION_CODE_MAX:
        raise ValueError(f"versionCode {code} 超过上限 {VERSION_CODE_MAX}")
    return code


def tag_name(version: str = VERSION) -> str:
    """git tag = `v` + 版本原文；先校验格式再拼。"""
    parse(version)
    return "v" + version
