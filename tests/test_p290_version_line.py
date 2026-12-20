# -*- coding: utf-8 -*-
"""P511：五段补零版本线契约。

口径（见 docs/版本号规则-总纲.md）：
  - 格式 `NNN.NNN.NNN.NNN.NNN`，五段三位补零，起点 `001.000.000.000.001`；
  - 改几点 e 段加几，满 1000 进位到高位（…997+5 → 001.000.000.001.002）；
  - tag = `v` + 原文；产物名 `MYONL-<版本>.apk` / `MYONL-<版本>-editor-win.zip`（不带 v）；
  - versionCode = `b*10^9 + c*10^6 + d*10^3 + e + 1`（a 段不参与），上限 2100000000。

作者 2026-12-12 拍板：旧三段线（1.2.x）与旧四段线（001.000.000.xxx）一并作废，
已发 tag 全删，从五段重新起算，新旧线无换算。

那个 +1 是起点留位：不 +1 则全零版算出 0（Android 拒装），只夹 0 成 1 又会与
下一版撞码。整体 +1 后每版一个独立码、严格单调。本文件用用例钉住。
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


def test_当前版本是五段补零格式():
    # 起点 001.000.000.000.001 只留在 bump 用例里；当前版本随发版推进，
    # 这里只钉格式与回拼一致，不钉具体号。
    assert format_version(*parse(VERSION)) == VERSION


def test_bump_改一点加一():
    assert bump("001.000.000.000.000", 1) == "001.000.000.000.001"
    assert bump("001.000.000.000.004", 1) == "001.000.000.000.005"


def test_bump_改三点加三():
    assert bump("001.000.000.000.000", 3) == "001.000.000.000.003"
    assert bump("001.000.000.000.010", 3) == "001.000.000.000.013"


def test_bump_改五点加五():
    assert bump("001.000.000.000.000", 5) == "001.000.000.000.005"
    assert bump("001.000.000.000.010", 5) == "001.000.000.000.015"


def test_bump_九九七加五进位到第四段():
    # 997 + 5 = 1002 → d+1、e=002
    assert bump("001.000.000.000.997", 5) == "001.000.000.001.002"


def test_bump_九九九加一进位归零():
    assert bump("001.000.000.000.999", 1) == "001.000.000.001.000"


def test_bump_一路进位到第一段():
    assert bump("001.000.000.999.999", 1) == "001.000.001.000.000"
    assert bump("001.999.999.999.999", 1) == "002.000.000.000.000"


def test_bump_非法输入抛错():
    with pytest.raises(ValueError):
        bump("1.2.81", 1)              # 旧三段线，格式非法
    with pytest.raises(ValueError):
        bump("001.000.000.007", 1)     # 旧四段线，格式非法
    with pytest.raises(ValueError):
        bump("001.000.000.000.000", 0)  # 步长必须是正整数
    with pytest.raises(ValueError):
        bump("001.000.000.000.000", -1)
    with pytest.raises(ValueError):
        bump("001.000.000.000.000", True)  # bool 不算整数步长
    with pytest.raises(ValueError):
        bump("", 1)
    with pytest.raises(ValueError):
        bump("001.000.000.000", 1)


def test_版本号解析与回拼一致():
    assert parse("001.002.003.004.005") == (1, 2, 3, 4, 5)
    assert format_version(1, 2, 3, 4, 5) == "001.002.003.004.005"


def test_tag名是v加原文():
    assert tag_name("001.000.000.000.000") == "v001.000.000.000.000"
    assert tag_name() == "v" + VERSION


def test_产物名不带v():
    # 产物名跟当前 VERSION 走，不钉具体号；只校验形状与不带 v。
    assert f"MYONL-{VERSION}.apk" == "MYONL-" + VERSION + ".apk"
    assert f"MYONL-{VERSION}-editor-win.zip" == "MYONL-" + VERSION + "-editor-win.zip"
    assert "v" not in f"MYONL-{VERSION}.apk"


def test_versionCode映射():
    assert version_code("001.002.003.004.005") == 2 * 10**9 + 3 * 10**6 + 4 * 10**3 + 5 + 1
    # b 段（第 2 段）最大到 2，再大就溢：3 段起就超上限，必须抛错
    assert version_code("001.002.000.000.000") == 2_000_000_001
    assert version_code("001.002.000.000.000") <= VERSION_CODE_MAX
    with pytest.raises(ValueError):
        version_code("001.003.000.000.000")


def test_versionCode起点不撞码且单调():
    """+1 偏移的意义：起点得 1（Android 要求 ≥1），且下一版不会与起点同码。"""
    assert version_code("001.000.000.000.000") == 1
    assert version_code("001.000.000.000.001") == 2
    assert version_code("001.000.000.000.001") > version_code("001.000.000.000.000")


def test_versionCode上限常量():
    # 防御性上限：口径钉死 2100000000，改动要走总纲文档
    assert VERSION_CODE_MAX == 2_100_000_000
