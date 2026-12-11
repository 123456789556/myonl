"""P490：@vfx 再补三种 —— 星光（sparkle）、光晕（flare）、超空间（barrel）。

跟 P481 那批一个路子：解析走三条，渲染侧直接调 SceneMixin 的 _apply_vfx_layer，
摆一张已知底图，量像素差。三种都必须是「加法叠亮 + 不丢原像素」，
所以除 barrel 的四角减光外，其余位置只会更亮。
"""
from __future__ import annotations

import json

import pygame
import pytest

from engine import draw_vfx
from engine import renderer as renderer_api
from engine.parser import GalSyntaxError, dump_text, parse_text

pytestmark = [pytest.mark.unit]


# ---------- 解析 ----------

def test_三种新类型都能解析():
    for name, strength in (("sparkle", 0.3), ("flare", 0.7), ("barrel", 1.0)):
        cmd = parse_text(f"@vfx {name} {strength}\n")[0]
        assert cmd["op"] == "vfx" and cmd["kind"] == name
        assert cmd["strength"] == strength and cmd["secs"] == 0.0


def test_原作的_barrel_hyper_能写也能读():
    """原作 Lua 里是 barrel_hyper，剧本里写 barrel；别名收下，落到同一个实现。"""
    cmd = parse_text("@vfx barrel_hyper 0.8 secs=0.5\n")[0]
    assert cmd["kind"] == "barrel" and cmd["strength"] == 0.8 and cmd["secs"] == 0.5


def test_别名写回用正名():
    out = dump_text(parse_text("@vfx barrel_hyper 0.5\n"))
    assert "@vfx barrel 0.5" in out


def test_强度越界与错名字仍然报错():
    for bad in ("@vfx sparkle\n", "@vfx sparkle 1.5\n", "@vfx 星火 0.5\n"):
        with pytest.raises(GalSyntaxError):
            parse_text(bad)


# ---------- 纯函数 ----------

def _scene(w=160, h=100, color=(20, 24, 30)):
    surf = pygame.Surface((w, h))
    surf.fill(color)
    return surf


def _mean(surf):
    data = pygame.image.tobytes(surf, "RGB")
    return sum(data) / len(data)


def _max(surf):
    return max(pygame.image.tobytes(surf, "RGB"))


def test_三种特效都在分派表里():
    assert set(draw_vfx.EXTRA_KINDS) == {"sparkle", "flare", "barrel"}


def test_星光落点每次一样():
    a = draw_vfx.build_sparkles(640, 360)
    b = draw_vfx.build_sparkles(640, 360)
    assert a == b and len(a) == draw_vfx.SPARKLE_COUNT


def test_星光只会更亮而且不改尺寸():
    scene = _scene()
    before = _mean(scene)
    draw_vfx.draw_sparkle(scene, None, 1.0, now=0)
    assert scene.get_size() == (160, 100)
    assert _mean(scene) > before


def test_光晕中心比边缘亮():
    scene = _scene()
    draw_vfx.draw_flare(scene, None, 1.0, now=0)
    center = scene.get_at((80, 36))       # 光核落在 0.5w / 0.36h
    corner = scene.get_at((2, 96))
    assert sum(center[:3]) > sum(corner[:3]) + 30


def test_超空间中心更亮四角更暗():
    scene = _scene(color=(90, 90, 90))
    base = scene.get_at((80, 50))[:3]
    draw_vfx.draw_barrel(scene, None, 1.0, now=0)
    center = scene.get_at((80, 50))[:3]
    corner = scene.get_at((1, 1))[:3]
    assert sum(center) > sum(base)
    assert sum(corner) < sum(base)


def test_强度为零等于没挂特效():
    for fn in (draw_vfx.draw_sparkle, draw_vfx.draw_flare, draw_vfx.draw_barrel):
        scene = _scene()
        ref = scene.copy()
        fn(scene, None, 0.0, now=0)
        assert pygame.image.tobytes(scene, "RGB") == pygame.image.tobytes(ref, "RGB")


def test_临时表面会复用不涨尺寸():
    scene = _scene()
    surf = draw_vfx.draw_flare(scene, None, 1.0, now=0)
    again = draw_vfx.draw_flare(scene, surf, 1.0, now=0)
    assert again is surf and surf.get_size() == (160, 100)


# ---------- 渲染层 ----------

@pytest.fixture()
def ren_factory(tmp_path):
    (tmp_path / "images").mkdir()
    (tmp_path / "config.json").write_text(json.dumps({}), encoding="utf-8")
    made = []

    def _make(now=0):
        r = renderer_api.Renderer((640, 360), str(tmp_path), now_ms=now)
        r._present = lambda: None
        made.append(r)
        return r

    try:
        yield _make
    finally:
        for r in made:
            r.close()


def test_渲染层三种都能过(ren_factory):
    """三种都在真渲染路径上留下痕迹：改到的像素过千，且最亮的点更亮。

    不按「平均亮度」判是因为三种的形态不同：星光只点亮几十个点，
    超空间是整幅重采样再加四角减光，平均亮度几乎不变，只有像素真的变了才算对。
    """
    ren = ren_factory()
    for kind in ("sparkle", "flare", "barrel"):
        surf = pygame.Surface((640, 360))
        surf.fill((10, 10, 10))
        ref = pygame.image.tobytes(surf, "RGB")
        ren._scene = surf
        ren._apply_vfx_layer({"vfx": {"kind": kind, "strength": 1.0, "secs": 0}}, now=0)
        data = pygame.image.tobytes(ren._scene, "RGB")
        changed = sum(1 for a, b in zip(data, ref) if a != b)
        assert changed > 1000, f"{kind} 只改了 {changed} 个像素"
        assert max(data) >= max(ref)


def test_设置里关掉就不画(ren_factory, monkeypatch):
    ren = ren_factory()
    monkeypatch.setattr(ren, "_reduce_effects", lambda: True)
    surf = pygame.Surface((640, 360))
    surf.fill((0, 0, 0))
    ren._scene = surf
    ren._apply_vfx_layer({"vfx": {"kind": "flare", "strength": 1.0, "secs": 0}}, now=0)
    assert _mean(surf) == pytest.approx(0.0, abs=0.5)


def test_网页端三种分支都在():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "web" / "myonl-player.js").read_text(encoding="utf-8")
    for fn in ("drawSparkle", "drawFlare", "drawBarrel"):
        assert f"function {fn}(" in js
        assert f'return {fn}(s)' in js