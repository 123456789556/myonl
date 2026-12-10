"""P471：@transition 只对紧接着的那次切景有效（3 秒过期）。

背景：原作动画常写成「转场包着一段演出」，先登记转场、几秒后才真正换景；
老的实现让 _pending_transition 一直挂着，结果几分钟后某次无关的换景
突然从侧面推进来。这里验两条：新登记的照常生效，超时的作废。
"""

from __future__ import annotations

import os

import pygame
import pytest
from engine.renderer import Renderer
from engine import parser
from engine.runtime import Runtime

pytestmark = [pytest.mark.unit]


@pytest.fixture(scope="module", autouse=True)
def _headless() -> None:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    yield


def test_play_transition_records_t0(tmp_path):
    ren = Renderer(size=(640, 360), assets_root=str(tmp_path))
    ren.play_transition("slide", ["左", 0.6])
    assert ren._pending_transition == ("slide", ["左", 0.6])
    assert ren._pending_transition_t0 is not None


def test_stale_transition_is_dropped(tmp_path):
    ren = Renderer(size=(640, 360), assets_root=str(tmp_path))
    ren.play_transition("slide", ["左", 0.6])
    ren._pending_transition_t0 -= 10_000          # 假装已过 10 秒
    ren._last_bg = "酒吧宽"
    ren._fade_t0 = ren._now_ms()
    ren._next_bg_fade = None
    ren.render({"bg": "卧室", "history": [], "sprites": []}, {"mode": "playing"})
    assert ren._trans_old is None, "超时的转场不该再触发"
    assert ren.timeline.track("transition") is None


def test_fresh_transition_fires(tmp_path):
    ren = Renderer(size=(640, 360), assets_root=str(tmp_path))
    ren._last_bg = "酒吧宽"
    ren.play_transition("slide", ["左", 0.6])
    ren.render({"bg": "卧室", "history": [], "sprites": []}, {"mode": "playing"})
    assert ren.timeline.track("transition") is not None, "新登记的转场没生效"


def test_parse_transition_slide_still_ok():
    ins = parser.parse_text("@transition slide 左 0.6\n@label x\n@end\n", "x.gal")
    assert ins[0]["op"] == "transition"
    assert ins[0]["kind"] == "slide"