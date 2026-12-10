"""P479：单对象着色 @paint（原作 tint(obj, color) / anim:tint(obj, color, duration)）。

和 P461 的 @tint 区分开：@tint 是整屏调色层，@paint 只乘一个对象
（角色名 / bg / fg / cg）的 RGB 与 alpha，别的元素不动。
"""
import json
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from engine import parser as P
from engine.renderer import Renderer

pytestmark = [pytest.mark.unit]

SPRITE = {"char": "玛丽", "expr": "微笑", "pos": "中"}


def _ins(line):
    return P.parse_text(line + "\n@label x\n@end\n", "t.gal")[0]


def test_解析单个对象着色():
    ins = _ins("@paint 玛丽 #999999 a=0.9 secs=0.4")
    assert ins["op"] == "paint"
    assert ins["target"] == "玛丽"
    assert ins["color"] == [153, 153, 153]
    assert ins["alpha"] == pytest.approx(0.9)
    assert ins["secs"] == pytest.approx(0.4)


def test_解析透明与清除():
    trans = _ins("@paint 玛丽 #ffffff a=0 secs=0.3")
    assert trans["alpha"] == pytest.approx(0.0)
    clear = _ins("@paint bg 无 secs=0.5")
    assert clear["color"] is None and clear["alpha"] == 0.0
    assert clear["secs"] == pytest.approx(0.5)


def test_参数错就报错():
    for bad in ("@paint", "@paint 玛丽", "@paint 玛丽 red",
                "@paint 玛丽 #9999", "@paint 玛丽 #999999 a=1.5",
                "@paint 玛丽 #999999 secs=-1", "@paint 玛丽 #999999 size=2",
                "@paint 玛丽 无 secs=1 多余"):
        with pytest.raises(P.GalSyntaxError):
            _ins(bad)


def test_进状态_并能删掉(tmp_path):
    from engine.runtime import Runtime

    script = tmp_path / "x.gal"
    script.write_text("@paint 玛丽 #999999 a=0.8 secs=0.4\n@paint 玛丽 无\n"
                      "@label x\n@end\n", encoding="utf-8")
    rt = Runtime()
    rt.load(str(script))
    evs = []
    for _ in range(12):
        ev = rt.step()
        if not ev:
            break
        evs.append(ev)
    paints = [e for e in evs if e.get("type") == "paint"]
    assert paints and paints[0]["target"] == "玛丽"
    assert paints[0]["color"] == [153, 153, 153]
    assert rt.snapshot().get("paints") == {}


@pytest.fixture()
def ren_factory(tmp_path):
    (tmp_path / "images").mkdir()
    surf = pygame.Surface((200, 400), pygame.SRCALPHA)
    surf.fill((200, 200, 200, 255))
    pygame.image.save(surf, str(tmp_path / "images" / "玛丽_微笑.png"))
    bg = pygame.Surface((320, 180))
    bg.fill((160, 160, 160))
    pygame.image.save(bg, str(tmp_path / "images" / "教室.png"))
    (tmp_path / "config.json").write_text(json.dumps({}), encoding="utf-8")
    made = []

    def _make(now=0):
        r = Renderer((640, 360), str(tmp_path), now_ms=lambda: now[0] if isinstance(now, list) else now)
        made.append(r)
        return r

    try:
        yield _make
    finally:
        for r in made:
            r.close()


def _mean(surf):
    data = pygame.image.tobytes(surf, "RGB")
    return sum(data) / len(data)


def test_立绘被着色压暗(ren_factory):
    ren = ren_factory()
    ren._paints_state = {}
    plain_surf = pygame.Surface((600, 700))
    plain_surf.fill((0, 0, 0))
    ren._draw_sprites([dict(SPRITE)], None, target=plain_surf)

    ren._paints_state = {"玛丽": {"color": [102, 102, 102], "alpha": 1.0, "secs": 0.0}}
    dark_surf = pygame.Surface((600, 700))
    dark_surf.fill((0, 0, 0))
    ren._draw_sprites([dict(SPRITE)], None, target=dark_surf)
    assert _mean(dark_surf) < _mean(plain_surf) - 2


def test_背景被着色压暗(ren_factory):
    ren = ren_factory()
    ren._paints_state = {}
    plain = pygame.Surface((640, 360))
    ren._draw_background("教室", None, target=plain)
    ren._paints_state = {"bg": {"color": [128, 128, 128], "alpha": 1.0, "secs": 0.0}}
    dark = pygame.Surface((640, 360))
    ren._draw_background("教室", None, target=dark)
    assert _mean(dark) < _mean(plain) - 10


def test_透明度_0_等于看不见(ren_factory):
    ren = ren_factory()
    ren._paints_state = {"玛丽": {"color": None, "alpha": 0.0, "secs": 0.0}}
    surf = pygame.Surface((600, 700))
    surf.fill((0, 0, 0))
    ren._draw_sprites([dict(SPRITE)], None, target=surf)
    assert _mean(surf) == pytest.approx(0.0, abs=0.5)


def test_淡变中途比终值浅(ren_factory):
    clock = [0]
    ren = ren_factory(now=clock)
    ren._paints_state = {"玛丽": {"color": [80, 80, 80], "alpha": 1.0, "secs": 1.0}}
    surf = pygame.Surface((600, 700))
    surf.fill((0, 0, 0))
    ren._draw_sprites([dict(SPRITE)], None, target=surf)
    start = _mean(surf)
    clock[0] = 1500          # 超过 1 秒，到终值
    end_surf = pygame.Surface((600, 700))
    end_surf.fill((0, 0, 0))
    ren._draw_sprites([dict(SPRITE)], None, target=end_surf)
    assert _mean(end_surf) < start - 3