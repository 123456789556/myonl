"""@vfx 解析（P481 起，P490 扩到五种）：画面层特效。

原作用 `vfx(bg|bgs|cam, 'noise'|{'roll_lens_blur', 1}, …)` 表达画面上的花样：
- noise：给画面撒一层会跳的颗粒，常见于"灵异 / 回忆 / 设备故障"
- roll_lens_blur：整幅画面绕中心旋转并叠加，像镜头被拧了一下
- sparkle：细碎反光点在画面里各自呼吸，用于金属 / 尘埃 / 魔法
- flare：变形镜头的光晕，横向拖一条光带
- barrel_hyper：超空间拉扯，画面从中心往外抽、四角压暗

这五类都不需要贴图，只用当前帧就能算，所以做成独立一层，跟 @blur/@glow 并列。
语法：
    @vfx noise|roll|sparkle|flare|barrel 强度0~1 [secs=秒]
    @vfx 无 [secs=秒]
强度是 0~1，不是像素；具体多糊多亮由渲染层自己换算，剧本不用关心。
"""
from __future__ import annotations

import re

NUMBER = re.compile(r"^-?\d+(?:\.\d+)?$")
KINDS = ("noise", "roll", "sparkle", "flare", "barrel")
# 原作 Lua 里写的是 barrel_hyper，剧本里用 barrel 更好敲；两个都收，落到同一个实现
ALIASES = {"barrel_hyper": "barrel", "hyper": "barrel", "star": "sparkle", "lens_flare": "flare"}


def _num(text: str) -> float:
    return float(text)


def parse_vfx(n: int, argstr: str, err) -> dict:
    """@vfx noise|roll 强度 [secs=] ／ @vfx 无 [secs=]。"""
    parts = argstr.split()
    if not parts:
        raise err(n, "@vfx 需要一个类型（noise / roll）或 无")
    head = parts[0]
    head = ALIASES.get(head, head)
    if head == "无":
        kind = None
        strength = 0.0
    elif head in KINDS:
        kind = head
        if len(parts) < 2:
            raise err(n, f"@vfx {head} 后面要跟强度 0~1")
        if not NUMBER.fullmatch(parts[1]):
            raise err(n, f'@vfx 强度应为数字，实际为 "{parts[1]}"')
        strength = _num(parts[1])
        if strength < 0 or strength > 1:
            raise err(n, f"@vfx 强度范围 0~1，实际为 {parts[1]}")
    else:
        raise err(n, f'@vfx 不认识的类型 "{head}"（noise / roll / sparkle / flare / barrel / 无）')

    secs = 0.0
    rest = parts[1:] if head == "无" else parts[2:]
    seen_pos = False
    for tok in rest:
        if "=" not in tok:
            # 允许一个位置秒数（与 @blur / @glow 一致），不要求必须写 secs=
            if not NUMBER.fullmatch(tok):
                raise err(n, f'@vfx 的第二个位置参数应为秒数，实际为 "{tok}"')
            if seen_pos:
                raise err(n, "@vfx 只接受一个位置秒数，多了请用 secs=秒")
            seen_pos = True
            secs = _num(tok)
            continue
        key, value = tok.split("=", 1)
        if key != "secs":
            raise err(n, f'@vfx 不认识的参数 "{key}"（secs）')
        if not NUMBER.fullmatch(value):
            raise err(n, f'@vfx secs 应为数字，实际为 "{value}"')
        secs = _num(value)
    if secs < 0:
        raise err(n, f"@vfx 的秒数不能为负，实际为 {secs}")
    return {"op": "vfx", "kind": kind, "strength": strength, "secs": secs, "line": n}