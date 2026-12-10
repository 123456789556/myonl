"""P477：缺立绘时的占位剪影可以关掉（sprites.placeholder）。

默认 true：缺图仍画深色渐变人形（内置示范包/空项目不白屏）。
复刻工程设 false：缺图就什么都不画，免得画面上凭空多一个假人。
"""
import json
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from engine.config import DEFAULTS
from engine.renderer import Renderer

pytestmark = [pytest.mark.unit]

MISSING = {"char": "路人", "expr": "正常", "pos": "右"}


def _state():
    return {"bg": None, "sprites": [MISSING], "history": [], "pending_choice": None,
            "characters": {}, "gallery": []}


@pytest.fixture()
def ren_factory(tmp_path):
    (tmp_path / "images").mkdir()
    made = []

    def _make(sprites=None):
        (tmp_path / "config.json").write_text(
            json.dumps({"sprites": sprites} if sprites else {}, ensure_ascii=False),
            encoding="utf-8")
        r = Renderer((640, 360), str(tmp_path))
        made.append(r)
        return r

    try:
        yield _make
    finally:
        for r in made:
            r.close()


def _snapshot(ren):
    return pygame.image.tobytes(ren._screen, "RGB")


def test_default_is_on():
    assert DEFAULTS["sprites"]["placeholder"] is True


def test_placeholder_draws_something_by_default(ren_factory):
    ren = ren_factory()
    empty = _state()
    empty["sprites"] = []
    ren.render(empty)
    base = _snapshot(ren)
    ren.render(_state())
    assert _snapshot(ren) != base, "默认应当画出占位剪影"


def test_placeholder_off_draws_nothing(ren_factory):
    ren = ren_factory({"placeholder": False})
    empty = _state()
    empty["sprites"] = []
    ren.render(empty)
    base = _snapshot(ren)
    ren.render(_state())
    assert _snapshot(ren) == base, "关掉占位后缺图不应在画面上留任何痕迹"