# -*- coding: utf-8 -*-
"""P290：四段补零版本线契约。

口径（见 docs/版本号规则-总纲.md）：
  - 格式 `NNN.NNN.NNN.NNN`，四段三位补零；`001.000.000.000` 是未发布占位，首个公开发布 `001.000.000.001`；
  - 改几点 d 段加几，满 1000 进位到高位（997+5 → 001.000.001.002）；
  - tag = `v` + 原文；产物名 `MYONL-<版本>.apk` / `MYONL-<版本>-editor-win.zip`（不带 v）；
  - versionCode = `b*1000000 + c*1000 + d + 1`（a 段不参与），上限 2100000000。

那个 +1 是起点留位：不 +1 则起点算出 0（Android 拒装），只夹 0 成 1 又会与
`001.000.000.001` 撞码。整体 +1 后每版一个独立码、严格单调。本文件用用例钉住。
"""
from __future__ import annotations

import pytest

from engine._version import (
    VERSION,
    VERSION_CODE_MAX,
    bump,
    format_version,
    parse,
    tag_name,
    version_code,
)

pytestmark = [pytest.mark.unit]


def test_当前版本是四段补零发版():
    assert VERSION == "001.000.000.007"
    assert format_version(*parse(VERSION)) == VERSION


def test_bump_改一点加一():
    assert bump("001.000.000.000", 1) == "001.000.000.001"
    assert bump("001.000.000.004", 1) == "001.000.000.005"


def test_bump_改三点加三():
    assert bump("001.000.000.000", 3) == "001.000.000.003"
    assert bump("001.000.000.010", 3) == "001.000.000.013"


def test_bump_改五点加五():
    assert bump("001.000.000.000", 5) == "001.000.000.005"
    assert bump("001.000.000.010", 5) == "001.000.000.015"


def test_bump_九七七加五进位到第三段():
    # 997 + 5 = 1002 → c+1、d=002
    assert bump("001.000.000.997", 5) == "001.000.001.002"


def test_bump_九九九加一进位归零():
    assert bump("001.000.000.999", 1) == "001.000.001.000"


def test_bump_非法输入抛错():
    with pytest.raises(ValueError):
        bump("1.2.81", 1)            # 旧三段线，格式非法
    with pytest.raises(ValueError):
        bump("001.000.000.000", 0)   # 步长必须是正整数
    with pytest.raises(ValueError):
        bump("001.000.000.000", -1)
    with pytest.raises(ValueError):
        bump("001.000.000.000", True)  # bool 不算整数步长
    with pytest.raises(ValueError):
        bump("", 1)
    with pytest.raises(ValueError):
        bump("001.000.000", 1)


def test_版本号解析与回拼一致():
    assert parse("001.002.003.004") == (1, 2, 3, 4)
    assert format_version(1, 2, 3, 4) == "001.002.003.004"


def test_tag名是v加原文():
    assert tag_name("001.000.000.000") == "v001.000.000.000"
    assert tag_name() == "v" + VERSION


def test_产物名不带v():
    assert f"MYONL-{VERSION}.apk" == "MYONL-001.000.000.007.apk"
    assert f"MYONL-{VERSION}-editor-win.zip" == "MYONL-001.000.000.007-editor-win.zip"


def test_versionCode映射():
    assert version_code("001.002.003.004") == 2 * 1_000_000 + 3 * 1_000 + 4 + 1
    # 合法格式内每段 ≤999，映射码最大 999*1e6+999*1000+999+1，仍在上限内
    assert version_code("999.999.999.999") == 1_000_000_000
    assert version_code("999.999.999.999") <= VERSION_CODE_MAX


def test_versionCode起点不撞码且单调():
    """+1 偏移的意义：起点得 1（Android 要求 ≥1），且下一版不会与起点同码。"""
    assert version_code("001.000.000.000") == 1
    assert version_code("001.000.000.001") == 2
    assert version_code("001.000.000.001") > version_code("001.000.000.000")


def test_versionCode上限常量():
    # 防御性上限：口径钉死 2100000000，改动要走总纲文档
    assert VERSION_CODE_MAX == 2_100_000_000
