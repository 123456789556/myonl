"""@tint / @paint / @blur / @glow / @box / @ui 的回写（P482 从 parser.py 搬出来）。

搬家的原因不只是「parser.py 太大」：P470~P481 这几个月里，parser 的 _dump 一直
**没有这六个分支**，剧本里只要出现其中一条，编辑器一存盘就抛「未知指令类型」——
只能读、不能存。补的时候干脆整体挪到本文件，顺手把 parser 的 1210 行预算守住。

回写的格式与各自的解析器一一对应：
  @tint  gray= color=#rrggbb alpha= secs=
  @paint 目标 #rrggbb a= mode=add|mix mul=#rrggbb secs= hold=
  @blur  强度|无 secs=
  @glow  强度|无 color=#rrggbb secs=
  @box   hide|show secs=
  @ui    素材 x= y= scale= alpha= secs=（reset 时不写参数）
"""

from __future__ import annotations

FX_OPS = ("tint", "paint", "blur", "glow", "box", "ui")


def dump_fx(ins: dict, pad: str, fmt) -> str:
    """把一条状态类指令写回 .gal 文本。fmt 是 parser 的数字格式化函数（整数去掉 .0）。"""
    op = ins["op"]
    if op == "tint":
        if ins.get("color") is None and not ins.get("gray"):
            s = f"{pad}@tint 无"
        else:
            bits = [f"{pad}@tint"]
            if ins.get("gray"):
                bits.append(f'gray={fmt(ins["gray"])}')
            if ins.get("color"):
                bits.append("color=#%02x%02x%02x" % tuple(ins["color"]))
            if ins.get("alpha"):
                bits.append(f'alpha={fmt(ins["alpha"])}')
            s = " ".join(bits)
        if ins.get("secs"):
            s += f' secs={fmt(ins["secs"])}'
        return s

    if op == "paint":
        if ins.get("color") is None:
            s = f'{pad}@paint {ins["target"]} 无'
        else:
            s = f'{pad}@paint {ins["target"]} #%02x%02x%02x' % tuple(ins["color"])
            if ins.get("alpha") is not None:
                s += f' a={fmt(ins["alpha"])}'
            if ins.get("mode") in ("add", "mix"):
                s += f' mode={ins["mode"]}'
            if ins.get("mul"):
                s += " mul=#%02x%02x%02x" % tuple(ins["mul"])
        if ins.get("secs"):
            s += f' secs={fmt(ins["secs"])}'
        if ins.get("hold"):
            s += f' hold={fmt(ins["hold"])}'
        return s

    if op == "blur":
        s = (f'{pad}@blur {fmt(ins["strength"])}' if ins.get("strength")
             else f"{pad}@blur 无")
        if ins.get("secs"):
            s += f' secs={fmt(ins["secs"])}'
        return s

    if op == "glow":
        s = (f'{pad}@glow {fmt(ins["strength"])}' if ins.get("strength")
             else f"{pad}@glow 无")
        if ins.get("color"):
            s += " color=#%02x%02x%02x" % tuple(ins["color"])
        if ins.get("secs"):
            s += f' secs={fmt(ins["secs"])}'
        return s

    if op == "box":
        s = f'{pad}@box {"hide" if ins.get("hidden") else "show"}'
        if ins.get("secs"):
            s += f' secs={fmt(ins["secs"])}'
        return s

    # ui
    s = f'{pad}@ui {ins["name"]}'
    if not ins.get("reset"):
        for key in ("x", "y", "scale", "alpha", "secs"):
            val = ins.get(key)
            if val is None:
                continue
            if key == "alpha" and float(val) == 1.0:
                continue
            if key == "secs" and float(val) == 0.0:
                continue
            s += f" {key}={fmt(val)}"
    return s