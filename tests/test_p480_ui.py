"""P480：UI 贴图层 @ui（原作 show/hide/move(ui_img)）。

原作 ui_img 是一个独立图层对象，画在立绘之上、对话框之下，坐标是「1920×1080 设计像素」：
{0,0} 在画面正中，`show(ui_img,'电话框',{-270,400,1.25})` 就是 x=690 / y=140 / 1.25 倍。
它不吃整屏 @tint/@blur/@glow，透明与淡入由 @paint ui_img 承担。
"""
import json
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from engine import parser as P
from engine.renderer import Renderer

pytestmark = [pytest.mark.unit]


def _ins(line):
    return P.parse_text(line + "\n@label x\n@end\n", "t.gal")[0]


def test_解析默认居中():
    ins = _ins("@ui 图标_邮件")
    assert ins["op"] == "ui"
    assert ins["name"] == "图标_邮件" and ins["reset"] is False
    assert (ins["x"], ins["y"], ins["scale"], ins["alpha"], ins["secs"]) == (960, 540, 1, 1, 0)


def test_解析全部参数():
    ins = _ins("@ui 电话框 x=690 y=140 scale=1.25 alpha=0.9 secs=0.3")
    assert ins["x"] == 690 and ins["y"] == 140
    assert ins["scale"] == pytest.approx(1.25)
    assert ins["alpha"] == pytest.approx(0.9)
    assert ins["secs"] == pytest.approx(0.3)


def test_满屏缩放允许到9倍():
    # 原作 ch1_2 用 move(ui_img, {0,0,9}) 做手环光效，9 倍必须收得下
    ins = _ins("@ui 图标 x=960 y=540 scale=9")
    assert ins["scale"] == pytest.approx(9)


def test_清除():
    ins = _ins("@ui 无")
    assert ins["reset"] is True and ins["name"] == "无"


def test_参数错就报错():
    for bad in ("@ui", "@ui 图标 x=1.2.3", "@ui 图标 scale=99",
                "@ui 图标 alpha=2", "@ui 图标 secs=-1", "@ui 图标 z=1",
                "@ui 无 x=100", "@ui 图标 x"):
        with pytest.raises(P.GalSyntaxError):
            _ins(bad)


def test_进状态_并能清掉(tmp_path):
    from engine.runtime import Runtime

    script = tmp_path / "x.gal"
    script.write_text("@ui 图标_邮件 x=690 y=140 scale=0.5\n@ui 无\n@label x\n@end\n",
                      encoding="utf-8")
    rt = Runtime()
    rt.load(str(script))
    evs = []
    for _ in range(8):
        ev = rt.step()
        if not ev:
            break
        evs.append(ev)
    uis = [e for e in evs if e.get("type") == "ui"]
    assert uis and uis[0]["ui"]["name"] == "图标_邮件"
    assert uis[0]["ui"]["x"] == 690
    assert rt.snapshot().get("ui") is None


@pytest.fixture()
def ren_factory(tmp_path):
    (tmp_path / "images").mkdir()
    # 200x200 纯白 UI 图，放在设计坐标 (1920 宽) 下的中心附近
    ui = pygame.Surface((200, 200), pygame.SRCALPHA)
    ui.fill((255, 255, 255, 255))
    pygame.image.save(ui, str(tmp_path / "images" / "图标_邮件.png"))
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


def _bbox(surf):
    """非黑像素的包围盒 (x, y, w, h)；用逐像素扫，避开 get_bounding_rect 对黑底的误判。"""
    w, h = surf.get_size()
    xs, ys = [], []
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            if surf.get_at((x, y))[0] > 8:
                xs.append(x)
                ys.append(y)
    if not xs:
        return (0, 0, 0, 0)
    return (min(xs), min(ys), max(xs) - min(xs) + 2, max(ys) - min(ys) + 2)


def test_画在画面上_并且位置按设计坐标缩放(ren_factory):
    ren = ren_factory()
    ren._paints_state = {}
    ren._ui_sync({"ui": {"name": "图标_邮件", "x": 960, "y": 540, "scale": 1.0,
                         "alpha": 1.0, "secs": 0.0}})
    surf = pygame.Surface((640, 360))
    surf.fill((0, 0, 0))
    ren._draw_ui_layer(target=surf)
    # 640/1920 = 1/3 → 200px 的图变成 67px 见方，落在正中（拿包围盒量，别拿平均亮度猜）
    bx, by, bw, bh = _bbox(surf)
    assert bw == pytest.approx(67, abs=4) and bh == pytest.approx(67, abs=4)
    assert bx + bw // 2 == pytest.approx(320, abs=4)
    assert by + bh // 2 == pytest.approx(180, abs=4)


def test_清除之后什么都不画(ren_factory):
    ren = ren_factory()
    ren._paints_state = {}
    ren._ui_sync({"ui": {"name": "图标_邮件", "x": 960, "y": 540, "scale": 1.0,
                         "alpha": 1.0, "secs": 0.0}})
    ren._ui_sync({"ui": None})   # 新对象 = @ui 无
    surf = pygame.Surface((640, 360))
    surf.fill((0, 0, 0))
    ren._draw_ui_layer(target=surf)
    assert _mean(surf) == pytest.approx(0.0, abs=0.5)


def test_画布高度不吃设计高度(ren_factory):
    # 竖屏（宽 360 高 640）时按宽度缩放：x 方向等比例，y 也按同一比例，不该被拉长
    ren = ren_factory()
    ren._paints_state = {}
    ren._ui_sync({"ui": {"name": "图标_邮件", "x": 960, "y": 540, "scale": 1.0,
                         "alpha": 1.0, "secs": 0.0}})
    surf = pygame.Surface((360, 640))
    surf.fill((0, 0, 0))
    ren._draw_ui_layer(target=surf)
    bx, by, bw, bh = _bbox(surf)
    assert abs(bw - bh) <= 3                        # 方图不被拉变形
    assert bw == pytest.approx(360 * 200 / 1920, abs=4)


def test_补间中途位置在两端之间(ren_factory):
    clock = [0]
    ren = ren_factory(now=clock)
    ren._paints_state = {}
    ren._ui_sync({"ui": {"name": "图标_邮件", "x": 960, "y": 540, "scale": 1.0,
                         "alpha": 1.0, "secs": 0.0}})
    ren._ui_sync({"ui": {"name": "图标_邮件", "x": 960, "y": 490, "scale": 1.0,
                         "alpha": 1.0, "secs": 1.0}})
    clock[0] = 500
    x, y, _s, _a = ren._ui_now()
    assert 490 < y < 540
    clock[0] = 1200
    _x, y2, _s, _a = ren._ui_now()
    assert y2 == pytest.approx(490)


def test_着色只压UI不影响别的层(ren_factory):
    ren = ren_factory()
    ren._paints_state = {"ui_img": {"color": [128, 128, 128], "alpha": 1.0, "secs": 0.0}}
    ren._ui_sync({"ui": {"name": "图标_邮件", "x": 960, "y": 540, "scale": 1.0,
                         "alpha": 1.0, "secs": 0.0}})
    lit = pygame.Surface((640, 360))
    lit.fill((0, 0, 0))
    ren._paints_state = {}
    ren._draw_ui_layer(target=lit)
    dim = pygame.Surface((640, 360))
    dim.fill((0, 0, 0))
    ren._paints_state = {"ui_img": {"color": [128, 128, 128], "alpha": 1.0, "secs": 0.0}}
    ren._draw_ui_layer(target=dim)
    assert _mean(dim) < _mean(lit) * 0.7