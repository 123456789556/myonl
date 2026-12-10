"""P461：@tint 全屏调色层。

语法：@tint gray=0~1 color=#rrggbb alpha=0~1 secs=秒 ／ @tint 无 [secs=秒]
约束：只作用于场景层（背景+立绘+前景），对话框与 UI 不受影响；状态进存档。
"""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from engine import parser, runtime
from engine.renderer import Renderer

pytestmark = [pytest.mark.unit]


def _parse(text, tmp_path=None):
    return parser.parse_text(text)


def test_parse_gray_only():
    prog = _parse("@tint gray=0.6\n")
    ins = prog[0]
    assert ins["op"] == "tint"
    assert ins["gray"] == 0.6
    assert ins["color"] is None
    assert ins["secs"] == 0


def test_parse_color_alpha_secs():
    ins = _parse("@tint color=#ff8000 alpha=0.4 secs=0.8\n")[0]
    assert ins["color"] == [255, 128, 0]
    assert ins["alpha"] == 0.4
    assert ins["secs"] == 0.8


def test_parse_color_alone_defaults_to_opaque():
    # 只写 color 时按不透明叠色，别静默成 0 alpha 的空操作
    ins = _parse("@tint color=#000000\n")[0]
    assert ins["color"] == [0, 0, 0]
    assert ins["alpha"] == 1.0


def test_parse_clear():
    ins = _parse("@tint 无 secs=0.5\n")[0]
    assert ins["gray"] == 0.0
    assert ins["color"] is None
    assert ins["alpha"] == 0.0
    assert ins["secs"] == 0.5


@pytest.mark.parametrize("text, msg", [
    ("@tint gray=2\n", "gray"),
    ("@tint alpha=1.5\n", "alpha"),
    ("@tint color=red\n", "#rrggbb"),
    ("@tint brightness=1\n", "不认识"),
    ("@tint gray\n", "key=值"),
    ("@tint 无 无\n", "只接受"),
    ("@tint\n", "需要参数"),
])
def test_parse_errors(text, msg):
    with pytest.raises(parser.GalSyntaxError) as ei:
        _parse(text)
    assert msg in str(ei.value)


def test_runtime_state_carries_tint(tmp_path):
    p = tmp_path / "script.gal"
    p.write_text("@tint gray=0.5 color=#102030 alpha=0.25\n@end\n", encoding="utf-8")
    rt = runtime.Runtime()
    rt.load(str(p))
    ev = rt.step()
    assert ev["type"] == "tint"
    st = rt.snapshot()
    assert st["tint"] == {"gray": 0.5, "color": [16, 32, 48], "alpha": 0.25, "secs": 0.0}


def test_runtime_clear_resets(tmp_path):
    p = tmp_path / "script.gal"
    p.write_text("@tint color=#ffffff alpha=1\n@tint 无\n@end\n", encoding="utf-8")
    rt = runtime.Runtime()
    rt.load(str(p))
    rt.step()
    rt.step()
    assert rt.snapshot()["tint"]["alpha"] == 0.0


@pytest.fixture()
def make_ren(tmp_path):
    made = []

    def _make():
        r = Renderer((320, 180), str(tmp_path))
        made.append(r)
        return r

    try:
        yield _make
    finally:
        for r in made:
            r.close()


def _paint_white(ren):
    ren._scene.fill((255, 255, 255))


def test_render_color_overlay_tints_scene(make_ren):
    ren = make_ren()
    _paint_white(ren)
    ren._apply_tint_layer({"tint": {"gray": 0.0, "color": [255, 0, 0], "alpha": 1.0,
                                    "secs": 0.0}}, 1000)
    px = tuple(ren._scene.get_at((10, 10)))[:3]
    assert px[0] > 240 and px[1] < 20 and px[2] < 20


def test_render_gray_desaturates(make_ren):
    ren = make_ren()
    ren._scene.fill((255, 0, 0))
    ren._apply_tint_layer({"tint": {"gray": 1.0, "color": None, "alpha": 0.0,
                                    "secs": 0.0}}, 1000)
    r, g, b = tuple(ren._scene.get_at((10, 10)))[:3]
    assert abs(r - g) <= 2 and abs(g - b) <= 2


def test_render_clear_leaves_scene_untouched(make_ren):
    ren = make_ren()
    ren._scene.fill((10, 200, 30))
    ren._apply_tint_layer({"tint": None}, 1000)
    assert tuple(ren._scene.get_at((5, 5)))[:3] == (10, 200, 30)


def test_render_secs_starts_from_previous_value(make_ren):
    ren = make_ren()
    ren._scene.fill((255, 255, 255))
    # 先全灰，再从灰过渡到原色：过渡刚开始仍应偏灰
    ren._apply_tint_layer({"tint": {"gray": 1.0, "color": None, "alpha": 0.0, "secs": 0.0}}, 0)
    ren._scene.fill((255, 255, 255))
    ren._apply_tint_layer({"tint": {"gray": 0.0, "color": None, "alpha": 0.0, "secs": 1.0}}, 0)
    r, g, b = tuple(ren._scene.get_at((10, 10)))[:3]
    assert abs(r - g) <= 2 and abs(g - b) <= 2, "过渡第 0 帧应还是全灰"
    ren._scene.fill((255, 255, 255))
    ren._apply_tint_layer({"tint": {"gray": 0.0, "color": None, "alpha": 0.0, "secs": 1.0}}, 2000)
    assert tuple(ren._scene.get_at((10, 10)))[:3] == (255, 255, 255)