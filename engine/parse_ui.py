"""@ui 的解析（P480：ui_img 图层）。

原作 Nova 里 `ui_img` 是一个独立图层对象，写法只有三件事：
    show(ui_img, '图标_邮件_关闭', {x, y, scale}, {1, 0})
    move(ui_img, {x, y, scale}, 秒)      —— 位移/缩放补间
    hide(ui_img) / tint(ui_img, …)
它画在立绘之上、对话框之下，不吃整屏 @tint / @blur / @glow（那些只压场景层）。

所以引擎给一条 `@ui`：
    @ui 素材名 [x=设计像素] [y=设计像素] [scale=倍] [alpha=0~1] [secs=秒]
    @ui 无
坐标空间固定 1920×1080（原作分辨率），按画布宽度等比缩放，原点在左上角，
x/y 指的是这张图的**中心**（原作的 {0,0} 就是画面正中）。

单独开一个文件是为了守住 parser.py 的行数预算（它只留一行委派）。
报错文案必须与 engine/parser.js 逐字一致，改这里要同时改那边。
"""

from __future__ import annotations

import re

NUMBER = re.compile(r"-?\d+(?:\.\d+)?")

# 设计分辨率（原作 1920x1080）
UI_BASE_W = 1920
UI_BASE_H = 1080


def parse_ui(n: int, argstr: str, err) -> dict:
    """@ui 素材名 [x= y= scale= alpha= secs=] ／ @ui 无。"""
    parts = argstr.split()
    if not parts:
        raise err(n, "@ui 需要 1 个参数（UI 素材名 / 无），可追加 x= y= scale= alpha= secs=")
    name = parts[0]
    reset = name in ("无", "none")
    x, y = UI_BASE_W // 2, UI_BASE_H // 2
    scale, alpha, secs = 1.0, 1.0, 0.0
    for tok in parts[1:]:
        if "=" not in tok:
            raise err(n, f'@ui 的扩展参数要写成 key=值，实际 "{tok}"')
        key, value = tok.split("=", 1)
        if key in ("x", "y"):
            if not NUMBER.fullmatch(value):
                raise err(n, f'@ui {key} 应为数字（1920×1080 设计像素），实际为 "{value}"')
            if key == "x":
                x = float(value)
            else:
                y = float(value)
        elif key == "scale":
            if not NUMBER.fullmatch(value):
                raise err(n, f'@ui scale 应为数字（0.05~40 倍），实际为 "{value}"')
            scale = float(value)
            if not 0.05 <= scale <= 40.0:
                raise err(n, f"@ui scale 范围 0.05~40，实际为 {value}")
        elif key == "alpha":
            if not NUMBER.fullmatch(value):
                raise err(n, f'@ui alpha 应为 0~1 的数字，实际为 "{value}"')
            alpha = float(value)
            if not 0.0 <= alpha <= 1.0:
                raise err(n, f"@ui alpha 范围 0~1，实际为 {value}")
        elif key == "secs":
            if not NUMBER.fullmatch(value):
                raise err(n, f'@ui secs 应为秒数，实际为 "{value}"')
            secs = float(value)
            if secs < 0.0:
                raise err(n, f"@ui secs 不能为负，实际为 {value}")
        else:
            raise err(n, f'@ui 不认识的参数 "{key}"（只认 x / y / scale / alpha / secs）')
    if reset and len(parts) > 1:
        raise err(n, "@ui 无 不接受扩展参数")
    return {"op": "ui", "name": "无" if reset else name, "reset": reset,
            "x": x, "y": y, "scale": round(scale, 4),
            "alpha": round(alpha, 3), "secs": secs, "line": n}