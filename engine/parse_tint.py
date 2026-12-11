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


def parse_paint(n: int, argstr: str, err) -> dict:
    """@paint 对象 #rrggbb [a=0~1] [mode=add|mul] [secs=秒] ／ @paint 对象 无 [secs=秒]。

    P479：单对象着色（原作 tint(obj, color) 与 anim:tint(obj, color, duration)）。
    和 @tint 的区别：@tint 是整屏调色层，@paint 只改这一个对象
    （角色名 / bg / fg / cg / ui_img）的 RGB 与 alpha，别的元素不受影响。

    P482 补 mode：原作 `vfx(角色,'color',…)` 是**两个通道一起算**的——
      `_ColorMul = {0, 0.9}`：先把像素按通道乘一遍（红通道乘 0 = 去掉红）；
      `_ColorAdd = {226/255*0.6, …}`：再往上加一层色（暖光）。
    单做乘法人物发灰、单做加法人物洗白，只有两步都做才跟原片一致，
    所以这里给 mode 三个值：
      mul（默认）：只乘 color，老行为不变；
      add：只加 color×a，适合「往上打一层光」这类用法；
      mix：先乘 mul=#rrggbb 再叠 color×a，对应原作 color 着色器。
    """
    parts = argstr.split()
    if len(parts) < 2:
        raise err(n, "@paint 需要 2 个参数（对象 #rrggbb），可追加 a=0~1 / mode=add|mul|mix / mul=#rrggbb / secs=秒；清掉写 @paint 对象 无")
    target = parts[0]
    if not re.fullmatch(r"[\w\u4e00-\u9fff]+", target):
        raise err(n, f'@paint 的对象名不合法：只能含中英文、数字和下划线，实际 "{target}"')
    color, alpha, secs, mode, mul, hold = None, 0.0, 0.0, "mul", None, 0.0
    if parts[1] == "无":
        if len(parts) > 3:
            raise err(n, "@paint 对象 无 最多再带一个 secs=秒")
        rest = parts[2:]
    else:
        m = HEX_COLOR.fullmatch(parts[1])
        if not m:
            raise err(n, f'@paint 的颜色要写成 #rrggbb 或 无，实际 "{parts[1]}"')
        h = m.group(1)
        color = [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]
        alpha = 1.0
        rest = parts[2:]
    for tok in rest:
        if "=" not in tok:
            raise err(n, f'@paint 的扩展参数要写成 key=值，实际 "{tok}"')
        key, value = tok.split("=", 1)
        if key == "a":
            if not NUMBER.fullmatch(value):
                raise err(n, f'@paint a 应为 0~1 的数字，实际为 "{value}"')
            alpha = float(value)
            if not 0.0 <= alpha <= 1.0:
                raise err(n, f"@paint a 范围 0~1，实际为 {value}")
        elif key == "secs":
            if not NUMBER.fullmatch(value):
                raise err(n, f'@paint secs 应为秒数，实际为 "{value}"')
            secs = float(value)
            if secs < 0.0:
                raise err(n, f"@paint secs 不能为负，实际为 {value}")
        elif key == "mode":
            if value not in ("add", "mul", "mix"):
                raise err(n, f'@paint mode 只认 add / mul / mix，实际为 "{value}"')
            mode = value
        elif key == "hold":
            if not NUMBER.fullmatch(value):
                raise err(n, f'@paint hold 应为秒数，实际为 "{value}"')
            hold = float(value)
            if hold < 0.0:
                raise err(n, f"@paint hold 不能为负，实际为 {value}")
        elif key == "mul":
            m2 = HEX_COLOR.fullmatch(value)
            if not m2:
                raise err(n, f'@paint mul 要写成 #rrggbb，实际为 "{value}"')
            h2 = m2.group(1)
            mul = [int(h2[0:2], 16), int(h2[2:4], 16), int(h2[4:6], 16)]
        else:
            raise err(n, f'@paint 不认识的参数 "{key}"（只认 a / mode / mul / secs / hold）')
    if mode == "mix" and mul is None:
        raise err(n, "@paint mode=mix 还要给 mul=#rrggbb（先乘的颜色）")
    return {"op": "paint", "target": target, "color": color,
            "alpha": round(alpha, 3), "mode": mode, "mul": mul,
            "secs": secs, "hold": hold, "line": n}


def parse_blur(n: int, argstr: str, err) -> dict:
    """@blur 强度0~1 [秒数] ／ @blur 无 [秒数] —— 镜头模糊（原作 vfx cam lens_blur）。"""
    parts = argstr.split()
    if not parts:
        raise err(n, "@blur 需要一个强度 0~1（或 @blur 无）")
    if len(parts) > 2:
        raise err(n, f"@blur 最多两个参数（强度、秒数），实际 {len(parts)} 个")
    if parts[0] == "无":
        strength = 0.0
    elif NUMBER.fullmatch(parts[0]):
        strength = _num(parts[0])
        if strength > 1.0:
            raise err(n, f"@blur 强度范围 0~1，实际为 {parts[0]}")
    else:
        raise err(n, f'@blur 强度应为数字，实际为 "{parts[0]}"')
    secs = 0.0
    if len(parts) == 2:
        # P482：位置秒数之外再收 secs=秒（与 @glow / @vfx / @box 一致）。
        # 不加这条，_dump 回写出来的 `@blur 0.4 secs=0.3` 自己都读不回来。
        tok = parts[1]
        if tok.startswith("secs="):
            tok = tok[5:]
        if not NUMBER.fullmatch(tok):
            raise err(n, f'@blur 秒数应为数字，实际为 "{parts[1]}"')
        secs = _num(tok)
    return {"op": "blur", "strength": strength, "secs": secs, "line": n}


def parse_glow(n: int, argstr: str, err) -> dict:
    """@glow 强度0~1 [秒数]／@glow 强度 color=#rrggbb secs=秒／@glow 无 [秒数]。

    原作 `vfx(cam, {'mix_add' / 'glow' / 'flare', 1})` 是往画面上叠一层加法光，
    整屏发亮、发暖。这里用「叠加强度 + 叠色」表示，强度 0 就是关掉。
    """
    parts = argstr.split()
    if not parts:
        raise err(n, "@glow 需要一个强度 0~1（或 @glow 无）")
    if parts[0] == "无":
        strength = 0.0
    elif NUMBER.fullmatch(parts[0]):
        strength = _num(parts[0])
        if strength > 1.0:
            raise err(n, f"@glow 强度范围 0~1，实际为 {parts[0]}")
    else:
        raise err(n, f'@glow 强度应为数字，实际为 "{parts[0]}"')
    secs, color = 0.0, None
    seen_pos = False
    for tok in parts[1:]:
        if "=" not in tok:
            if not NUMBER.fullmatch(tok):
                raise err(n, f'@glow 第二个参数应为秒数，实际为 "{tok}"')
            if seen_pos:
                raise err(n, "@glow 只接受一个位置秒数，多了请用 secs=秒")
            seen_pos = True
            secs = _num(tok)
            continue
        key, value = tok.split("=", 1)
        if key == "secs":
            if not NUMBER.fullmatch(value):
                raise err(n, f'@glow secs 应为数字，实际为 "{value}"')
            secs = _num(value)
        elif key == "color":
            m = HEX_COLOR.fullmatch(value)
            if not m:
                raise err(n, f'@glow color 要写成 #rrggbb，实际为 "{value}"')
            h = m.group(1)
            color = [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]
        else:
            raise err(n, f'@glow 不认识的参数 "{key}"（color/secs）')
    return {"op": "glow", "strength": strength, "color": color, "secs": secs, "line": n}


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