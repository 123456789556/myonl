"""@tint 与 @box 的解析（P470 从 parser.py 拆出来）。

parser.py 一直挂着「行数只许降」的预算，注释里也写了「下轮再涨就拆」。
P470 加 @box 后 parser.py 又顶到上限，于是把 @tint 与 @box 这两块
「纯参数校验、不碰状态机」的代码挪到本模块，parser 只留一行委派。

报错文案必须与 engine/parser.js 逐字一致，改这里要同时改那边。
"""

from __future__ import annotations

import re

NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
HEX_COLOR = re.compile(r"#([0-9a-fA-F]{6})")


def _num(text: str):
    v = float(text)
    return int(v) if v.is_integer() else v


def parse_tint(n: int, argstr: str, err) -> dict:
    """@tint gray=0~1 color=#rrggbb alpha=0~1 secs=秒 ／ @tint 无 [secs=秒]。"""
    parts = argstr.split()
    if not parts:
        raise err(n, "@tint 需要参数（gray=/color=/alpha=/secs=）或 @tint 无")
    if parts[0] == "无":
        secs = 0.0
        if len(parts) == 2 and parts[1].startswith("secs="):
            secs = _tint_num(n, "secs", parts[1][5:], err)
        elif len(parts) > 1:
            raise err(n, "@tint 无 只接受一个 secs=秒")
        return {"op": "tint", "gray": 0.0, "color": None, "alpha": 0.0,
                "secs": secs, "line": n}
    gray, color, alpha, secs = 0.0, None, 0.0, 0.0
    for tok in parts:
        if "=" not in tok:
            raise err(n, f'@tint 参数要写成 key=值，实际 "{tok}"')
        key, value = tok.split("=", 1)
        if key == "gray":
            gray = _tint_num(n, "gray", value, err)
            if not 0.0 <= gray <= 1.0:
                raise err(n, f"@tint gray 范围 0~1，实际为 {value}")
        elif key == "alpha":
            alpha = _tint_num(n, "alpha", value, err)
            if not 0.0 <= alpha <= 1.0:
                raise err(n, f"@tint alpha 范围 0~1，实际为 {value}")
        elif key == "secs":
            secs = _tint_num(n, "secs", value, err)
        elif key == "color":
            m = HEX_COLOR.fullmatch(value)
            if not m:
                raise err(n, f'@tint color 要写成 #rrggbb，实际为 "{value}"')
            h = m.group(1)
            color = [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]
        else:
            raise err(n, f'@tint 不认识的参数 "{key}"（gray/color/alpha/secs）')
    if color is not None and alpha <= 0.0:
        alpha = 1.0  # 只写 color 时按不透明叠色，别静默成空操作
    return {"op": "tint", "gray": gray, "color": color, "alpha": alpha,
            "secs": secs, "line": n}


def _tint_num(n: int, key: str, text: str, err) -> float:
    if not NUMBER.fullmatch(text):
        raise err(n, f'@tint {key} 应为数字，实际为 "{text}"')
    value = _num(text)
    if value < 0.0:
        raise err(n, f"@tint {key} 不能为负，实际为 {text}")
    return value


def parse_box(n: int, argstr: str, err) -> dict:
    """@box hide [secs=秒] ／ @box show —— 对话框显隐。

    原作 box_hide_show(5) 是「把对话框收起来看画面」，这里 secs 只是渲染层
    自动放回用的时长，不阻塞推进（阻塞会让开场「点了没反应」）。
    """
    parts = argstr.split()
    if not parts or parts[0] not in ("hide", "show"):
        raise err(n, "@box 需要子命令(hide/show)，如 @box hide secs=2 / @box show")
    kind = parts[0]
    secs = 0.0
    if kind == "show":
        if len(parts) > 1:
            raise err(n, "@box show 不接受参数")
    else:
        for tok in parts[1:]:
            if not tok.startswith("secs="):
                raise err(n, f'@box hide 只接受 secs=秒，实际 "{tok}"')
            text = tok[5:]
            if not NUMBER.fullmatch(text):
                raise err(n, f'@box hide 的 secs 应为数字，实际 "{text}"')
            secs = _num(text)
            if secs < 0:
                raise err(n, "@box hide 的 secs 不能为负")
    return {"op": "box", "hidden": kind == "hide", "secs": secs, "line": n}