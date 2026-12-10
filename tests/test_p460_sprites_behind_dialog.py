"""P460：立绘版式开关 sprites.behind_dialog。

默认（不写配置）立绘底边停在对话框上沿，老项目零变化；
打开后横屏把立绘摆到画面底部、由对话框压住脚（galgame 常见构图，原作《机械恋心》的摆法），
竖屏不改，脚底仍踩面板上沿。
"""
import json
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from engine.config import DEFAULTS
from engine.renderer import Renderer

pytestmark = [pytest.mark.unit]


def _write_config(root, sprites=None):
    cfg = {}
    if sprites is not None:
        cfg["sprites"] = sprites
    (root / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")


@pytest.fixture()
def make_ren(tmp_path):
    img = tmp_path / "images"
    img.mkdir()
    surf = pygame.Surface((100, 200), pygame.SRCALPHA)
    surf.fill((200, 0, 0, 255))
    pygame.image.save(surf, str(img / "玛丽_微笑.png"))
    made = []

    def _make(size=(1280, 720), sprites=None):
        _write_config(tmp_path, sprites)
        r = Renderer(size, str(tmp_path))
        made.append(r)
        return r

    try:
        yield _make
    finally:
        for r in made:
            r.close()


SPRITE = {"char": "玛丽", "expr": "微笑", "pos": "中"}


def test_default_key_is_off():
    assert DEFAULTS["sprites"]["behind_dialog"] is False


def test_default_rect_stops_above_dialog(make_ren):
    ren = make_ren()
    rect = ren._sprite_rect((100, 200), SPRITE, 0, 1)
    assert rect.bottom == ren._dialog_top()


def test_landscape_behind_dialog_uses_full_height(make_ren):
    ren = make_ren(sprites={"behind_dialog": True})
    rect = ren._sprite_rect((100, 200), SPRITE, 0, 1)
    assert rect.bottom == 720
    assert rect.bottom > ren._dialog_top()


def test_portrait_keeps_panel_top(make_ren):
    # 竖屏 720×1280：开关打开也只到对话框上沿，免得手机上半屏全被立绘吃掉
    ren = make_ren(size=(720, 1280), sprites={"behind_dialog": True})
    rect = ren._sprite_rect((100, 200), SPRITE, 0, 1)
    assert rect.bottom == ren._dialog_top()


def test_pixels_land_below_dialog_top_when_on(make_ren):
    ren = make_ren(sprites={"behind_dialog": True})
    state = {"bg": None, "sprites": [SPRITE], "history": [], "pending_choice": None,
             "characters": {}, "gallery": []}
    ren.render(state)
    # 立绘底边在画面最底，对话框把下半截盖住；取立绘中线靠上的位置，应当是立绘的红
    rect = ren._sprite_rect((100, 200), SPRITE, 0, 1)
    px = tuple(ren._screen.get_at((rect.centerx, rect.centery)))[:3]
    assert px[0] > 150 and px[1] < 60