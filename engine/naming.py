# -*- coding: utf-8 -*-
"""P287 跨端同名作品后缀统一规则（纯函数，无副作用）。

背景：#27 之前桌面工程目录撞名走 ``_2``（得过 newgame 白名单），手机作品库撞名
走全角「（2）」，同一个基名两端算出两套结果。本模块把规则收口成一处：

- :func:`safe_name`：先洗名（非法字符 → ``_``、去首尾下划线、截断、空名兜底），
  再去重；顺序不能反，否则洗完又撞。
- :func:`unique_name`：洗名后不在已占用集合里就用它；否则依次追加 ``_2``、``_3``…

手机端 JS 镜像在 ``editor/mobile/editor_export.js`` 的 P287 标记块内，契约测试
``tests/test_p287_name_suffix.py`` 把两边输出逐字符对拍。离线环境也能算，
不依赖后端接口。
"""
from __future__ import annotations

import re

# 与 engine/newgame.py 的 _NAME 白名单同一套：中文/字母/数字/下划线
_INVALID = re.compile(r"[^0-9A-Za-z_一-鿿]")
# 洗名截断到 18：留出 `_2`（2 字符）后缀位，总长不碰 newgame 的 20 字上限
_WASH_LEN = 18
_FALLBACK = "导入的作品"


def safe_name(base: object) -> str:
    """把任意输入洗成白名单内的安全基名；空名兜底 ``导入的作品``。"""
    s = str(base or "").strip()
    s = _INVALID.sub("_", s)
    s = re.sub(r"^_+|_+$", "", s)
    s = s[:_WASH_LEN]
    return s or _FALLBACK


def _key(name: object) -> str:
    """去重键：洗名 + ASCII 小写（Windows 目录不区分大小写，``A``/``a`` 算撞）。"""
    return safe_name(name).lower()


def unique_name(base: object, taken) -> str:
    """返回不与 ``taken`` 撞名的唯一名；规则与 JS 镜像逐字符一致。

    ``taken``：已占用名的可迭代集合（字符串）。基名空闲直接返回洗名结果；
    占用则 ``<基名>_2``、``<基名>_3`` 依次往上；``_2`` 被占而基名空闲时保留空档，
    不重排已有编号。
    """
    cand = safe_name(base)
    keys = {_key(t) for t in taken or ()}
    if _key(cand) not in keys:
        return cand
    i = 2
    while f"{cand}_{i}".lower() in keys:
        i += 1
    return f"{cand}_{i}"
