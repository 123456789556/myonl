"""P495 角色名那一行的牌子（名字牌）。

这条键 `dialogue.<类>.name_chip` 以前只写在配置里，没有任何渲染端读它：
网页端永远画「牌底 + 竖条 + 左上斜胶带」，桌面端永远只画一行字——两端的名字
长得不一样。现在改成两端都按这条键走：

- 关（默认）：不画牌，名字就是一行字，贴在对话框左上（原作就是这个样子）；
- 开：字后面垫一块圆角淡底，左边一条强调色竖条，像贴上去的名牌。

单独成文件：render_dialog.py 已经顶到 730 行预算，新绘制逻辑一律放新文件。
文字本身仍由调用方用带阴影的方式画（模块只管底和条，不碰字形）。
"""
from __future__ import annotations

import pygame

CHIP_PAD = 0.62   # 名字右侧留白 = 字高 × 这个系数
CHIP_LEAD = 0.30  # 竖条左边距 = 字高 × 这个系数（负值向左探）
CHIP_BAR = 0.105  # 竖条粗 = 字高 × 这个系数，至少 2px
CHIP_TOP = 0.16   # 牌比字高上下各多出一点
CHIP_R = 0.30     # 圆角 = 牌高 × 这个系数


def _panel_luma(config, dlg) -> int:
    """面板底色亮度：浅底上牌用黑薄层，深底上用白薄层（和网页端同一判断）。"""
    rgb = None
    panel = dlg.get("panel")
    if isinstance(panel, str) and len(panel.strip()) == 7:
        try:
            rgb = pygame.Color(panel.strip())
        except ValueError:
            rgb = None
    if rgb is None:
        try:
            rgb = config.theme_color("surface")
        except Exception:  # 配置缺项时按浅底处理，不因皮肤写坏而中断整帧
            rgb = pygame.Color(240, 240, 240)
    return (rgb.r * 299 + rgb.g * 587 + rgb.b * 114) // 1000


def draw_chip(screen, text: str, pos, font, dlg, config) -> pygame.Rect | None:
    """名字牌开着就在 pos（文字左上角）后面垫一块底，返回那块底的矩形。

    name_chip 关 / 没有字时什么都不画，返回 None。
    """
    if not dlg.get("name_chip") or not text:
        return None
    ch = max(8, int(font.get_height()))
    tw = int(font.size(text)[0])
    bar_w = max(2, int(round(ch * CHIP_BAR)))
    lead = int(round(ch * CHIP_LEAD))
    left = int(pos[0]) - lead
    rect = pygame.Rect(left, int(pos[1]) - int(round(ch * CHIP_TOP)),
                       (int(pos[0]) - left) + tw + int(round(ch * CHIP_PAD)),
                       ch + int(round(ch * CHIP_TOP)) * 2)
    radius = max(1, int(round(rect.height * CHIP_R)))
    pale = _panel_luma(config, dlg) > 140
    layer = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    pygame.draw.rect(layer, (0, 0, 0, 14) if pale else (255, 255, 255, 19),
                     layer.get_rect(), border_radius=radius)
    screen.blit(layer, rect.topleft)
    bar = pygame.Rect(left + int(round(ch * 0.28)), rect.top + int(round(rect.h * 0.20)),
                      bar_w, rect.h - int(round(rect.h * 0.40)))
    accent = dlg.get("border") or ""
    try:
        color = pygame.Color(str(accent)) if accent else config.theme_color("accent")
    except ValueError:
        color = config.theme_color("accent")
    pygame.draw.rect(screen, color, bar, border_radius=2)
    return rect
