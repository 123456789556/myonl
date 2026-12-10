"""P475：@glow 叠光（原作 vfx cam mix_add / glow / flare）。

原作的 mix_add 是往画面结果上做加法混合，整体提亮发暖。桌面端用 BLEND_ADD 铺一张纯色面，
网页端用 globalCompositeOperation='lighter' 铺色块；两端字段与过渡口径一致，都只压场景层。
"""

from __future__ import annotations

import os

import pygame
import pytest

from engine import parser
from engine.renderer import Renderer

pytestmark = [pytest.mark.unit]


@pytest.fixture(scope="module", autouse=True)
def _headless() -> None:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    yield


def test_parse_glow_forms():
    ins = parser.parse_text("@glow 0.4 0.6\n@label x\n@end\n", "x.gal")
    assert ins[0]["op"] == "glow" and ins[0]["strength"] == pytest.approx(0.4)
    assert ins[0]["secs"] == pytest.approx(0.6) and ins[0]["color"] is None

    kw = parser.parse_text("@glow 0.4 color=#fff4d6 secs=0.5\n@label x\n@end\n", "x.gal")
    assert kw[0]["color"] == [255, 244, 214] and kw[0]["secs"] == pytest.approx(0.5)

    off = parser.parse_text("@glow 无\n@label x\n@end\n", "x.gal")
    assert off[0]["strength"] == 0.0 and off[0]["secs"] == 0.0


def test_glow_rejects_bad_args():
    for bad in ("@glow", "@glow 1.5", "@glow abc", "@glow 0.5 color=red",
                "@glow 0.5 size=1", "@glow 0.5 0.4 0.3"):
        with pytest.raises(parser.GalSyntaxError):
            parser.parse_text(bad + "\n@label x\n@end\n", "x.gal")


def test_glow_goes_into_state_and_clears(tmp_path):
    from engine.runtime import Runtime

    script = tmp_path / "x.gal"
    script.write_text("@glow 0.7 color=#ffe9b0 0.2\n@glow 无\n@label x\n@end\n",
                      encoding="utf-8")
    rt = Runtime()
    rt.load(str(script))
    events = []
    for _ in range(12):
        ev = rt.step()
        if not ev:
            break
        events.append(ev)
    glow_evs = [e for e in events if e.get("type") == "glow"]
    assert glow_evs and glow_evs[0]["strength"] == pytest.approx(0.7)
    assert glow_evs[0]["color"] == [255, 233, 176]
    snap = rt.snapshot().get("glow") or {"strength": 0.0}
    assert float(snap.get("strength") or 0.0) == pytest.approx(0.0)


def test_glow_layer_brightens_scene(tmp_path):
    """叠光必须真的提亮画面：同一块中灰，叠 0.6 之后每个通道都得变亮。"""
    ren = Renderer(size=(320, 180), assets_root=str(tmp_path))
    ren.render({"bg": None, "history": [], "sprites": []}, {"mode": "playing"})
    scene = ren._scene
    scene.fill((90, 90, 90))
    ren._glow_cur = 0.0
    ren._apply_glow_layer({"glow": {"strength": 0.6, "color": None, "secs": 0.0}},
                          ren._now_ms())
    r, g, b = scene.get_at((160, 90))[:3]
    assert r > 90 and g > 90 and b > 90, (r, g, b)
    # 关掉之后不再继续叠加（同一帧重复调用不累积）
    ren._apply_glow_layer({"glow": None}, ren._now_ms())
    first = scene.get_at((160, 90))[:3]
    ren._apply_glow_layer({"glow": None}, ren._now_ms())
    assert scene.get_at((160, 90))[:3] == first