"""MYONL 解析层 · 音频指令的扩展参数（P496 从 parser.py 拆出，parser 行数只许降）。

@music / @sfx 的 fadein / fadeout / dur 是秒（≥0），vol 是 0~1 的倍率。
vol 用倍率而不是绝对音量：它乘在玩家设置的总音量上，静音档仍然一键全哑。

错误一律交回 parser 的 error()，保持「第几行、哪个参数、可用什么」的口径不变。
"""


def _num(text: str):
    v = float(text)
    return int(v) if v.is_integer() else v


def audio_ext(line: int, cmd: str, parts: list, ins: dict, allowed: tuple, error) -> None:
    """把 `名字 key=值 ...` 的剩余片段校验后写进 ins（原地修改）。"""
    tip = " / ".join(p + ("=0~1" if p == "vol" else "=秒") for p in allowed)
    for part in parts:
        if "=" not in part:
            raise error(line, f'@{cmd} 的扩展参数应为 {tip}，实际为 "{part}"')
        name, value = part.split("=", 1)
        if name not in allowed:
            raise error(line, f'@{cmd} 不支持参数 "{name}="：可用 {tip}')
        try:
            num = float(value)
        except ValueError:
            raise error(line, f"{name} 应为数字，实际为 \"{value}\"")
        if name == "vol":
            if not (0.0 <= num <= 1.0):
                raise error(line, f"vol 范围 0~1，实际为 {value}")
            ins["vol"] = _num(value)
            continue
        if num < 0:
            raise error(line, f"{name} 不能为负数，实际为 {value}")
        if num > 0:  # fade/dur = 0 等同不写（无渐变）
            ins[name] = _num(value)
