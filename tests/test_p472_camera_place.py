"""P472：@camera place 绝对机位（原作 move(cam, {x, y, z}) 的近似落点）。

口径：x/y 是画幅比例（0 = 居中），zoom 是缩放；偏移时必须自动放大，
否则画面边上会露黑。桌面与网页两端同一套算法（网页侧见 web/myonl-player.js）。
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


def test_parse_place_with_and_without_secs():
    ins = parser.parse_text("@camera place 0.25 -0.1 1.2 0.8\n@label x\n@end\n", "x.gal")
    assert ins[0]["op"] == "camera" and ins[0]["kind"] == "place"
    assert ins[0]["args"] == [0.25, -0.1, 1.2, 0.8]
    ins2 = parser.parse_text("@camera place 0 0 1\n@label x\n@end\n", "x.gal")
    assert ins2[0]["args"] == [0.0, 0.0, 1.0, 0.6]


def test_place_rejects_bad_numbers():
    with pytest.raises(parser.GalSyntaxError):
        parser.parse_text("@camera place 0 0 0\n@label x\n@end\n", "x.gal")   # 缩放必须 > 0
    with pytest.raises(parser.GalSyntaxError):
        parser.parse_text("@camera place 0 0\n@label x\n@end\n", "x.gal")      # 参数不足
    with pytest.raises(parser.GalSyntaxError):
        parser.parse_text("@camera place 0 0 1 0\n@label x\n@end\n", "x.gal")  # 秒数必须 > 0


def test_place_scales_up_when_offset(tmp_path):
    """偏移 0.5 幅要有 1+2*0.5 的放大，才能盖住边缘。"""
    ren = Renderer(size=(1280, 720), assets_root=str(tmp_path))
    ren.play_camera("place", [0.5, 0.0, 1.2, 0.1])
    for _ in range(40):
        pygame.time.wait(10)
        ren.render({"bg": "酒吧_宽", "history": [], "sprites": []}, {"mode": "playing"})
    assert ren._cam_scale == pytest.approx(1.2 * 2.0, rel=0.02), ren._cam_scale
    assert ren._cam_dx == pytest.approx(640, abs=8), ren._cam_dx