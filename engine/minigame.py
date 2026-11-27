"""P289 小游戏注册表校验（纯函数，两端同口径）。

本轮是**最小可发布形态**：只做「注册表 + `@minigame <name>` 解析 + 缺插件时的明确报错」，
不做沙箱运行、不做 postMessage 回传、不做结果写变量（那是 P1 的大设计，见
`docs/产品演进计划书.md` 的 P1 章，本轮明确不碰）。

注册表挂在作品 config 的 `minigames` 键下（桌面 `config.json` / 手机端包内 config，
同一份形状）：

```json
{
  "minigames": {
    "密码锁": { "entry": "minigames/lock.html", "title": "密码锁" }
  }
}
```

字段只留最小集：
- `entry`：相对作品目录（桌面）或包内路径（手机）的 HTML5 入口；
- `title`：可选，展示名（缺省回退到名字本身）。

校验时机（两端同一口径）：
- 解析器本身拿不到 config（桌面 parser 是纯文本解析、手机 parser 在前端），所以
  parser 只做**语法检查**（名字字符集、参数个数），不查注册表；
- 注册表命中/未命中由加载层拿到 config 后，调 :func:`validate` 做。
- **没有 registry（`None`）时放行**：纯解析/对拍场景拿不到注册表，不能把合法行误报成错；
  真正的作品加载层一定有 config，会把解析结果再过一遍 :func:`validate`。

报错文案两端逐字对齐（JS 侧 `engine/parser.js` 内有同名规则的 JS 版），golden 对拍兜着。
"""
from __future__ import annotations

from typing import Any, Mapping

# 名字字符集：与标签名/变量名同级（中英文、数字、下划线），不含空白与标点。
# 与 parser.py 的 `_NAME`（re.UNICODE 下的 \w）保持一致。
_NAME = __import__("re").compile(r"\w+", __import__("re").UNICODE)


class MinigameError(Exception):
    """注册表校验失败。line 为 1 起始行号（语法层传 0 表示文件级）。"""

    def __init__(self, line: int, message: str):
        self.line = line
        self.message = message
        super().__init__(message)


def _registered_names(registry: Any) -> list[str]:
    """从注册表取出已注册名字列表；形状非法时按空表处理（不在这里崩，留给加载层告警）。"""
    if isinstance(registry, Mapping) and isinstance(registry.get("minigames"), Mapping):
        return [str(k) for k in registry["minigames"].keys()]
    if isinstance(registry, Mapping):  # 也允许直接传 {"名字": {...}}（测试/加载层两种喂法都收）
        return [str(k) for k in registry.keys()]
    return []


def validate(name: str, registry: Any, line: int = 0) -> str | None:
    """校验 `@minigame <name>` 的名字是否已在注册表里。

    返回 ``None`` 表示通过；否则返回一段能照着改的中文报错串（含行号、名字、已注册名单）。

    分两种失败，文案不同：
    1. 作品没有任何注册表 → 提示在 config 的 `minigames` 里加一条；
    2. 有注册表但没这个名字 → 列出已注册名字清单。

    `registry` 为 ``None`` 或空 dict 时按「没有注册表」处理。
    """
    if not name:
        return f"第 {line} 行 @minigame：缺少小游戏名字（写法如：@minigame 密码锁）"
    if not _NAME.fullmatch(name):
        return f'第 {line} 行 @minigame "{name}" 不合法：只能含中英文、数字和下划线'

    names = _registered_names(registry)
    if not names:
        return (f"第 {line} 行 @minigame {name}：作品还没注册任何小游戏"
                "（在 config.json 的 minigames 里加一条，如 "
                '"密码锁": {"entry": "minigames/lock.html", "title": "密码锁"}）')

    if name not in names:
        return (f"第 {line} 行 @minigame {name}：作品里没有注册这个小游戏"
                f"（已注册：{ '、'.join(names) }）")
    return None


def validate_instructions(instructions: list[dict], registry: Any) -> None:
    """加载层批量校验：遍历指令列表，任一 `@minigame` 未注册就抛 :class:`MinigameError`。

    供桌面/手机端「作品加载后」的一层调用；parser 本身不传 registry，不走这里。
    """
    def walk(items: list[dict]) -> None:
        for ins in items:
            if ins.get("op") == "minigame":
                err = validate(ins.get("name", ""), registry, int(ins.get("line") or 0))
                if err is not None:
                    raise MinigameError(int(ins.get("line") or 0), err)
            for key in ("body", "else_body"):
                if isinstance(ins.get(key), list):
                    walk(ins[key])
    walk(instructions)
