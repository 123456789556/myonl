# -*- coding: utf-8 -*-
"""P463：标题画面认工程自报的作品名 + 标题图命名兜底。

两个缺口都是移植《机械恋心》时撞出来的：
- 工程 config.json 写了 window_title「机械恋心 · 复刻序章」，标题页仍显示「未命名作品」；
- 背景是中文名（市中心.png），_title_cover 只认含 bg / 以 cg 开头的文件名，直接退成空包渐变。
"""
from __future__ import annotations

import os

import pygame
import pytest

from engine import config as cfgapi
from engine.renderer import Renderer
from engine.ui import UI

pytestmark = [pytest.mark.ui]


def test_pack_title_used_when_settings_empty():
    cfg = cfgapi.Config({"window_title": "机械恋心 · 复刻序章"})
    ui = UI(cfg)
    assert ui.view()["title"] == "机械恋心 · 复刻序章"


def test_explicit_title_key_wins_over_window_title():
    cfg = cfgapi.Config({"title": "机械恋心", "window_title": "机械恋心 · 复刻序章"})
    assert UI(cfg).view()["title"] == "机械恋心"


def test_settings_title_still_first():
    cfg = cfgapi.Config({"window_title": "工程名"})
    ui = UI(cfg)
    ui._game_title = "玩家自己起的"
    assert ui.view()["title"] == "玩家自己起的"


def test_no_pack_title_falls_back_to_unnamed():
    # 引擎内置默认 window_title="MYONL" 在 DEFAULTS 里、不在 data 里，不能冒充作品名
    assert UI(cfgapi.Config({})).view()["title"] == "未命名作品"


def test_script_title_still_second_to_last():
    ui = UI(cfgapi.Config({}))
    ui._script_title = "剧本首行注释"
    assert ui.view()["title"] == "剧本首行注释"


def _write_png(path: str, size=(60, 40), color=(90, 90, 90)) -> None:
    surf = pygame.Surface(size)
    surf.fill(color)
    pygame.image.save(surf, path)


def test_title_cover_falls_back_to_largest_image(tmp_path):
    """中文名背景（既不含 bg 也不以 cg 开头）也能当标题底图。"""
    pygame.init()
    images = tmp_path / "images"
    images.mkdir()
    _write_png(str(images / "小图.png"), (20, 20))
    _write_png(str(images / "市中心.png"), (120, 80))
    ren = Renderer((320, 180), str(tmp_path))
    surf, is_title_bg = ren._title_cover()
    ren.close()
    assert surf is not None and not is_title_bg
    assert surf.get_size() == (120, 80)


def test_title_bg_file_wins(tmp_path):
    pygame.init()
    images = tmp_path / "images"
    images.mkdir()
    _write_png(str(images / "大背景.png"), (200, 120))
    _write_png(str(images / "title_bg.png"), (50, 30))
    ren = Renderer((320, 180), str(tmp_path))
    surf, is_title_bg = ren._title_cover()
    ren.close()
    assert is_title_bg and surf.get_size() == (50, 30)


def test_cover_skips_sprite_layers_dir(tmp_path):
    pygame.init()
    images = tmp_path / "images"
    (images / "layers").mkdir(parents=True)
    _write_png(str(images / "酒吧.png"), (80, 50))
    ren = Renderer((320, 180), str(tmp_path))
    surf, _ = ren._title_cover()
    ren.close()
    assert surf is not None and surf.get_size() == (80, 50)
    assert os.path.isdir(str(images / "layers"))