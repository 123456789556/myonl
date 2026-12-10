"""P469：章节卡必须自己起黑场，不能让上一帧的对话框透出来。

背景：原来 `_draw_chapter` 直接往当前帧上盖半透明黑（alpha 232，约 91%），
淡入淡出期间 k<1，上一条台词会从卡下面透出来，看着像标题卡压着一行字。
这里把「屏幕上先有白底」当作上一帧的脏内容，验证章节卡画完之后那块是黑的。
"""

from __future__ import annotations

import os

import pygame
import pytest
from engine.renderer import Renderer

pytestmark = [pytest.mark.unit]


@pytest.fixture(scope="module", autouse=True)
def _headless() -> None:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    yield


def _chapter_ready(tmp_path, title: str = "1-2 科博会的通知") -> Renderer:
    ren = Renderer(size=(640, 360), assets_root=str(tmp_path))
    ren.play_chapter(title, 3.0)
    ren._chapter["t0"] = ren._now_ms() - 1000  # 钉在完全展开的中段（k=1）
    return ren


def test_chapter_card_wipes_previous_frame(tmp_path):
    ren = _chapter_ready(tmp_path)
    ren._screen.fill((255, 255, 255))  # 假装上一帧是亮底（台词就压在上面）
    assert ren._draw_chapter() is True
    # 四角与标题左侧的空白都不该还是白的（正中是白色标题，不参与这一条）
    for pos in ((4, 4), (636, 4), (4, 356), (636, 356), (20, 180)):
        r, g, b = ren._screen.get_at(pos)[:3]
        assert max(r, g, b) < 40, f"{pos} 仍有残影：{(r, g, b)}"


def test_chapter_card_still_draws_title(tmp_path):
    ren = _chapter_ready(tmp_path)
    ren._screen.fill((255, 255, 255))
    assert ren._draw_chapter() is True
    bright = 0
    for x in range(0, 640, 2):
        for y in range(140, 220, 2):
            r, g, b = ren._screen.get_at((x, y))[:3]
            if min(r, g, b) > 180:
                bright += 1
    assert bright > 20, "章节卡标题没画出来"