# -*- coding: utf-8 -*-
"""P495：名字牌（name_chip）双端接通 + 青瓷模板取色。

这条键以前只写在配置和模板里，没有任何渲染端读它：桌面端永远只画一行字、
网页端永远画「牌底 + 竖条 + 斜胶带」，同一个工程两端名字长得不一样。
本文件锁三件事：
1. 青瓷模板的色值 = 从原作截图实测出来的那几个数，别被后来人顺手改掉；
2. 名字牌关着时一个像素都不动，开着时才落底；
3. 网页端两处名字（对话框 / 引号台词面板）走同一个函数，且都看 name_chip。
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

pytestmark = [pytest.mark.unit]

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class _Theme:
    """最小 theme 桩：draw_nameplate 只用到 theme_color。"""

    def theme_color(self, name):
        import pygame
        return {"accent": pygame.Color(15, 122, 112),
                "surface": pygame.Color(239, 243, 244)}[name]


def _player_src() -> str:
    with open(os.path.join(ROOT, "web", "myonl-player.js"), encoding="utf-8") as f:
        return f.read()


def test_青瓷模板色值与原作实测一致():
    from engine import uiskins
    patch = uiskins.get("qingci")
    dlg = patch["dialogue"]["default"]
    assert patch["label"] == "青瓷"
    assert dlg["border"] == "#007670", "青线取自原作截图 (0,115,112)"
    assert dlg["panel"] == "#eff3f4" and dlg["bg_alpha"] == 219, "半透白面板：0.86 不透明度"
    assert dlg["name_color"] == "#0c1a19" and dlg["radius"] == 6
    assert dlg["name_chip"] is False, "原作名字就是贴着上沿的一行字，不垫牌"


def test_名字牌关着时一个像素都不动():
    import pygame
    from engine import draw_nameplate

    pygame.init()
    try:
        screen = pygame.Surface((400, 80))
        screen.fill((30, 40, 44))
        before = pygame.image.tobytes(screen, "RGB")
        font = pygame.font.Font(None, 26)
        rect = draw_nameplate.draw_chip(screen, "A", (20, 10), font,
                                        {"name_chip": False, "panel": "#eff3f4"}, _Theme())
        assert rect is None
        assert pygame.image.tobytes(screen, "RGB") == before
    finally:
        pygame.quit()


def test_名字牌开着时垫底并留出竖条位置():
    import pygame
    from engine import draw_nameplate

    pygame.init()
    try:
        screen = pygame.Surface((400, 80))
        screen.fill((30, 40, 44))
        font = pygame.font.Font(None, 26)
        rect = draw_nameplate.draw_chip(screen, "A", (40, 12), font,
                                        {"name_chip": True, "panel": "#eff3f4",
                                         "border": "#007670"}, _Theme())
        assert isinstance(rect, pygame.Rect)
        assert rect.left < 40, "竖条要在字左边探出去"
        assert rect.right > 40, "牌要盖住字"
        # 牌底压在纯深底上：矩形内像素必须变了
        assert screen.get_at((rect.centerx, rect.centery))[:3] != (30, 40, 44)
        # 竖条用 border 那支青色，不是 accent
        row = [tuple(screen.get_at((x, rect.centery))[:3]) for x in range(rect.left, rect.right)]
        assert (0, 118, 112) in row, "竖条要用 border 那支青色"
    finally:
        pygame.quit()


def test_网页端两处名字共用一套画法():
    src = _player_src()
    assert "function drawNamePlate(" in src
    assert src.count("drawNamePlate(ctx, vis, say,") == 3, "一处定义 + 对话框一处 + 引号台词面板一处"
    assert "nameChip: !!dlg.name_chip" in src, "网页端要读同一条键"
    assert "if (vis.nameChip) {" in src, "牌底/竖条只在开着时画（P497 起不再画斜胶带）"


def test_配置默认里有这条键():
    from engine import config as config_mod
    dlg = config_mod.DEFAULTS["dialogue"]["default"]
    assert dlg["name_chip"] is False
