# -*- coding: utf-8 -*-
"""P464：立绘高度口径统一。

原先写 pos= 时按原图像素起算再等比收进：比可用区高的图缩到刚好放下，
比可用区矮的图（剪影、低分辨率移植素材）按原始像素画，同屏两个角色能差一倍。
现在一律缩放到「可用高度 × height_ratio × scale」，只有宽度放不下才按宽度收。
"""
import json
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from engine.config import DEFAULTS
from engine.renderer import Renderer

pytestmark = [pytest.mark.unit]

SPRITE = {"char": "玛丽", "expr": "微笑", "pos": "中"}


@pytest.fixture()
def make_ren(tmp_path):
    images = tmp_path / "images"
    images.mkdir()
    surf = pygame.Surface((80, 160), pygame.SRCALPHA)
    surf.fill((200, 0, 0, 255))
    pygame.image.save(surf, str(images / "玛丽_微笑.png"))
    made = []

    def _make(sprites=None, size=(1280, 720)):
        cfg = {"sprites": sprites} if sprites is not None else {}
        (tmp_path / "config.json").write_text(
            json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        ren = Renderer(size, str(tmp_path))
        made.append(ren)
        return ren

    try:
        yield _make
    finally:
        for ren in made:
            ren.close()


def test_default_switch_is_on():
    assert DEFAULTS["sprites"].get("height_unify") is True


def test_small_and_large_sprite_get_same_height(make_ren):
    ren = make_ren()
    small = ren._sprite_rect((120, 240), SPRITE, 0, 1)
    large = ren._sprite_rect((2048, 4096), SPRITE, 0, 1)
    assert small.height == large.height


def _area_height(ren):
    """可用高度：立绘底边 - 头顶留边（横屏 2%）。从引擎读，测试不写死像素。"""
    w, h = ren.size
    top_gap = int(round(h * (0.035 if h > w else 0.02)))
    return ren._sprite_area_bottom() - top_gap


def test_height_fills_available_area(make_ren):
    ren = make_ren()
    rect = ren._sprite_rect((512, 1024), SPRITE, 0, 1)
    assert rect.bottom == ren._sprite_area_bottom()
    assert rect.height == _area_height(ren)


def test_ratio_shrinks_all_sprites_together(make_ren):
    ren = make_ren(sprites={"height_unify": True, "height_ratio": 0.5})
    rect = ren._sprite_rect((400, 800), SPRITE, 0, 1)
    assert abs(rect.height - round(_area_height(ren) * 0.5)) <= 1


def test_scale_still_multiplies(make_ren):
    ren = make_ren()
    full = ren._sprite_rect((400, 800), SPRITE, 0, 1)
    half = ren._sprite_rect((400, 800), {"char": "玛丽", "expr": "微笑",
                                        "pos": "中", "scale": 0.5}, 0, 1)
    assert abs(half.height - full.height // 2) <= 2


def test_narrow_sprite_clamped_by_width(make_ren, tmp_path):
    ren = make_ren()
    # 极窄极高：按高度算会超宽，必须按宽度收回
    margin = max(int(round(20 * ren._ui_scale)), int(round(1280 * 0.035)))  # P493：至少留屏宽 3.5%
    rect = ren._sprite_rect((300, 3000), SPRITE, 0, 1)
    assert rect.width <= 1280 - 2 * margin
    assert rect.height <= _area_height(ren)


def test_switch_off_restores_pixel_size(make_ren):
    ren = make_ren(sprites={"height_unify": False})
    rect = ren._sprite_rect((100, 200), SPRITE, 0, 1)
    assert rect.size == (100, 200)


def test_pos_left_right_keep_margin(make_ren):
    ren = make_ren()
    margin = max(int(round(20 * ren._ui_scale)), int(round(1280 * 0.035)))  # P493：至少留屏宽 3.5%
    left = ren._sprite_rect((600, 1200), {"char": "玛丽", "expr": "微笑", "pos": "左"}, 0, 1)
    right = ren._sprite_rect((600, 1200), {"char": "玛丽", "expr": "微笑", "pos": "右"}, 0, 1)
    assert left.x == margin and right.right == 1280 - margin
    assert left.height == right.height