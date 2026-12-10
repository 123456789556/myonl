"""P470：@box hide/show —— 对话框显隐（对应原作 box_hide_show）。

三处一起验：
1. 解析器认 `@box hide secs=2` / `@box show`，坏输入给中文报错；
2. runtime 在剧本里走出 box 事件（带 hidden / secs）；
3. 桌面 Renderer 的 play_box 真的把对话框藏起来，带 secs 的到点自己回来。
"""

from __future__ import annotations

import os

import pygame
import pytest
from engine import parser
from engine import runtime as runtime_mod
from engine.renderer import Renderer

pytestmark = [pytest.mark.unit]


@pytest.fixture(scope="module", autouse=True)
def _headless() -> None:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    yield


# ─────────────────────────── 1. 解析 ───────────────────────────


def test_parse_box_hide_with_secs():
    ins = parser.parse_text("@box hide secs=2.5\n@end\n", "x.gal")
    assert ins[0]["op"] == "box"
    assert ins[0]["hidden"] is True
    assert ins[0]["secs"] == 2.5


def test_parse_box_hide_without_secs():
    ins = parser.parse_text("@box hide\n@end\n", "x.gal")
    assert ins[0]["hidden"] is True
    assert ins[0]["secs"] == 0.0


def test_parse_box_show():
    ins = parser.parse_text("@box show\n@end\n", "x.gal")
    assert ins[0]["hidden"] is False


@pytest.mark.parametrize("bad", ["@box\n", "@box 收起\n", "@box hide secs=abc\n", "@box show 2\n"])
def test_parse_box_rejects_bad(bad: str):
    with pytest.raises(parser.GalSyntaxError) as ei:
        parser.parse_text(bad + "@end\n", "x.gal")
    assert "@box" in str(ei.value)


# ─────────────────────────── 2. runtime ───────────────────────────


def _run(tmp_path, script: str, steps: int = 1):
    p = tmp_path / "box.gal"
    p.write_text(script, encoding="utf-8")
    rt = runtime_mod.Runtime()
    rt.load(str(p))
    evs = [rt.step() for _ in range(steps)]
    return rt, evs


def test_runtime_emits_box_event(tmp_path):
    _, evs = _run(tmp_path, "@box show\n@ 旁白。\n@end\n")
    assert evs[0]["type"] == "box"
    assert evs[0]["hidden"] is False


def test_runtime_hide_with_secs_does_not_block(tmp_path):
    """原作那几秒里玩家仍能推进；这里挂 pending_wait 会变成"点了没反应"。"""
    rt, evs = _run(tmp_path, "@box hide secs=2\n@end\n")
    assert evs[0]["type"] == "box"
    assert evs[0]["hidden"] is True
    assert evs[0]["secs"] == 2
    assert not rt._state.get("pending_wait")


def test_runtime_hide_without_secs_does_not_wait(tmp_path):
    rt, _ = _run(tmp_path, "@box hide\n@end\n")
    assert not rt._state.get("pending_wait")


# ─────────────────────────── 3. 桌面渲染 ───────────────────────────


def test_renderer_hides_dialog_until_shown(tmp_path):
    ren = Renderer(size=(640, 360), assets_root=str(tmp_path))
    ren.play_box(True, None)
    assert ren._box_hidden_now() is True
    ren.play_box(False, None)
    assert ren._box_hidden_now() is False


def test_renderer_hide_with_secs_expires(tmp_path):
    ren = Renderer(size=(640, 360), assets_root=str(tmp_path))
    ren.play_box(True, 0.05)
    assert ren._box_hidden_now() is True
    ren._box_hide_until = ren._now_ms() - 1  # 把到点时刻拨到过去
    assert ren._box_hidden_now() is False
    assert ren._box_hide_until is None