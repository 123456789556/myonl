# -*- coding: utf-8 -*-
"""核对 README 的版本面与真源一致（五段补零新版本线）。

背景：README 的徽章一度停在旧号、而 Release 已经发到另一个号，中间十几个版本
没人改那一行。徽章是静态 markdown，没法自动取真源，所以发版时跑一次本脚本核对。

新版本线下：
  - README 的 release 徽章是**静态**的，不含版本号；
  - 旧 Release 已清空，`releases/download/` 直链要等下一版发布后才补回；
  - 本脚本守两件事：
      1. README 不残留带版本号的旧徽章 / 直链（404 死链）；
      2. 一旦出现直链，它的版本号必须与 `engine/_version.py` 的 VERSION 一致。

用法：
    py -3 tools/sync_readme_version.py --check  # 只检查，不一致返回 1
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
README = ROOT / "README.md"

# 带版本号的旧徽章（release-v1.2.81-blue 这类），新版本线不许再出现。
_BADGE_VERSIONED = re.compile(r"img\.shields\.io/badge/release-v[0-9.]+")
# 直链：releases/download/<tag>/MYONL-<版本>.apk（五段，文件名不带 v）。
_DL = re.compile(
    r"releases/download/(v[0-9]{3}\.[0-9]{3}\.[0-9]{3}\.[0-9]{3}\.[0-9]{3})/"
    r"MYONL-[0-9]{3}\.[0-9]{3}\.[0-9]{3}\.[0-9]{3}\.[0-9]{3}\.apk"
)


def real_version() -> str:
    text = (ROOT / "engine" / "_version.py").read_text(encoding="utf-8")
    m = re.search(r'^VERSION\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        raise SystemExit("读不出 engine/_version.py 的 VERSION")
    return m.group(1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="核对 README 版本面与真源一致")
    ap.add_argument("--check", action="store_true", help="只检查不改写")
    args = ap.parse_args(argv)

    ver = real_version()
    text = README.read_text(encoding="utf-8")

    if _BADGE_VERSIONED.search(text):
        print("README 还留着带版本号的旧徽章，新版本线徽章必须是静态的", file=sys.stderr)
        return 1

    dl = _DL.search(text)
    if dl:
        tag = dl.group(1)
        expect = "v" + ver
        if tag != expect:
            print(f"README 直链指向 {tag}，真源是 {expect}", file=sys.stderr)
            return 1
        print(f"README 直链与真源一致：{tag}")
    else:
        print(f"README 暂无下载直链（旧 Release 已清空）；当前真源版本 {ver}，下一版发布后补回")
    return 0


if __name__ == "__main__":
    sys.exit(main())

