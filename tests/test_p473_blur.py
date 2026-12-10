"""P473：@blur 镜头模糊（原作 vfx cam lens_blur / gaussian_blur）。

桌面端用「降采样再放大」近似高斯，网页端用 canvas filter；两端字段与过渡口径一致。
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


def test_parse_blur_with_and_without_secs():
    ins = parser.parse_text("@blur 0.6 0.4\n@label x\n@end\n", "x.gal")
    assert ins[0]["op"] == "blur" and ins[0]["strength"] == pytest.approx(0.6)
    assert ins[0]["secs"] == pytest.approx(0.4)
    ins2 = parser.parse_text("@blur 无\n@label x\n@end\n", "x.gal")
    assert ins2[0]["strength"] == 0.0 and ins2[0]["secs"] == 0.0


def test_blur_rejects_bad_args():
    for bad in ("@blur", "@blur 1.5", "@blur abc", "@blur 0.5 0.3 1"):
        with pytest.raises(parser.GalSyntaxError):
            parser.parse_text(bad + "\n@label x\n@end\n", "x.gal")


def test_blur_goes_into_state_and_clears(tmp_path):
    from engine.runtime import Runtime

    script = tmp_path / "x.gal"
    script.write_text("@blur 0.8 0.2\n@blur 无\n@label x\n@end\n", encoding="utf-8")
    rt = Runtime()
    rt.load(str(script))
    events = []
    for _ in range(12):
        ev = rt.step()
        if not ev:
            break
        events.append(ev)
    blur_evs = [e for e in events if e.get("type") == "blur"]
    assert blur_evs and blur_evs[0]["strength"] == pytest.approx(0.8)
    # 剧本走完 @blur 无 之后，快照里的模糊必须是 0（不出现在存档里就是 0 强度）
    snap = rt.snapshot().get("blur") or {"strength": 0.0}
    assert float(snap.get("strength") or 0.0) == pytest.approx(0.0)


def test_blur_layer_blurs_scene(tmp_path):
    """强度 0.8 时场景必须被糊开：画一块黑白竖条，模糊后相邻列反差明显变小。"""
    ren = Renderer(size=(640, 360), assets_root=str(tmp_path))
    ren.render({"bg": None, "history": [], "sprites": []}, {"mode": "playing"})
    scene = ren._scene
    w, h = scene.get_size()
    for i, x in enumerate(range(0, w, 20)):
        pygame.draw.rect(scene, (255, 255, 255) if i % 2 else (0, 0, 0), (x, 0, 20, h))

    def contrast() -> int:
        return sum(abs(scene.get_at((x, 120))[0] - scene.get_at((x + 20, 120))[0])
                   for x in range(0, 200, 20))

    before = contrast()
    ren._apply_blur_layer({"blur": {"strength": 0.8, "secs": 0.0}}, ren._now_ms())
    after = contrast()
    assert after < before * 0.8, (before, after)
    # 强度回到 0 之后不允许再动画面
    mid = scene.get_at((100, 120))[0]
    ren._apply_blur_layer({"blur": {"strength": 0.0, "secs": 0.0}}, ren._now_ms())
    assert scene.get_at((100, 120))[0] == mid