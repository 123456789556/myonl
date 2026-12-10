"""P478：@show 的进场淡入 fade= 与立绘着色 tint=/tint_a=。

对应原作 `show(obj, key, coord, color, fade)`：第四个参数是 RGBA 乘色
（parse_color：{c,a} = 灰度+透明），第五个是淡入时长。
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
    doc = P.parse_text(line, "t.gal")
    return doc.instructions[0] if hasattr(doc, "instructions") else doc[0]


def test_解析_fade_与着色():
    ins = _ins("@show 玛丽 微笑 fade=0.6 tint=#999999 tint_a=0.9")
    assert ins["fade"] == 0.6
    assert ins["tint"] == "#999999"
    assert ins["tint_a"] == 0.9


def test_着色十六进制与透明度有校验():
    with pytest.raises(Exception):
        _ins("@show 玛丽 微笑 tint=#9999")
    with pytest.raises(Exception):
        _ins("@show 玛丽 微笑 tint_a=1.5")


def test_不写参数时不产生字段():
    ins = _ins("@show 玛丽 微笑")
    assert "fade" not in ins and "tint" not in ins and "tint_a" not in ins


@pytest.fixture()
def ren_factory(tmp_path):
    (tmp_path / "images").mkdir()
    surf = pygame.Surface((200, 400), pygame.SRCALPHA)
    surf.fill((200, 200, 200, 255))
    pygame.image.save(surf, str(tmp_path / "images" / "玛丽_微笑.png"))
    (tmp_path / "config.json").write_text(json.dumps({}), encoding="utf-8")
    made = []

    def _make(now=0):
        r = Renderer((1280, 720), str(tmp_path), now_ms=lambda: now[0] if isinstance(now, list) else now)
        made.append(r)
        return r

    try:
        yield _make
    finally:
        for r in made:
            r.close()


def _px(ren, sp):
    """直接往一张空画布上排立绘：绕开版式计算，只验证着色/淡入这一层。"""
    surf = pygame.Surface((600, 700))
    surf.fill((0, 0, 0))
    ren._draw_sprites([sp], None, target=surf)
    return _mean(surf)


def _mean(surf):
    """整屏平均亮度：立绘/背景画在哪都能取到，比挑单个像素稳。"""
    data = pygame.image.tobytes(surf, "RGB")
    return sum(data) / len(data)


def test_着色会把立绘压暗(ren_factory):
    ren = ren_factory()
    plain = _px(ren, dict(SPRITE))
    tinted = _px(ren, dict(SPRITE, tint="#999999"))
    assert tinted < plain - 3


def test_淡入到达之前是半透明(ren_factory):
    clock = [0]
    ren = ren_factory(now=clock)
    sp = dict(SPRITE, fade=1.0)
    dark_first = _px(ren, sp)          # t=0，alpha≈0，几乎看不见人物
    clock[0] = 1200                    # 超过 1 秒，完全不透明
    full = _px(ren, sp)
    assert full > dark_first + 20


def test_没写_fade_的老剧本不淡入(ren_factory):
    clock = [0]
    ren = ren_factory(now=clock)
    first = _px(ren, dict(SPRITE))
    clock[0] = 50
    second = _px(ren, dict(SPRITE))
    assert first == second or abs(first - second) <= 2


