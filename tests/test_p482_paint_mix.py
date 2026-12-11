"""P482：@paint 的加法 / 混合 / 持续时间（原作 color 着色器 _ColorMul + _ColorAdd）。

这一批解决三件事：
1. 原作 `vfx(obj,'color',…)` 是「先乘 _ColorMul 再叠 _ColorAdd」两步，只做一步都对不上；
2. P481 把 _ColorAdd 当乘法＋半透明，人物会发白变淡；
3. 原作第三参数是持续时间，到点特效自动结束，不是永久挂着。
"""
from __future__ import annotations

import pygame
import pytest

from engine import renderer as renderer_api
from engine.parser import GalSyntaxError, dump_text, parse_text
from engine.runtime import Runtime

pytestmark = [pytest.mark.unit]

W, H = 320, 180
PROJ = "."


# ---------- 解析 ----------

def test_解析加法档():
    cmd = parse_text("@paint 杰西卡 #887454 a=1 mode=add\n")[0]
    assert cmd["op"] == "paint" and cmd["mode"] == "add"
    assert cmd["color"] == [0x88, 0x74, 0x54] and cmd["alpha"] == 1.0


def test_解析混合档带乘色():
    cmd = parse_text("@paint 杰西卡 #887454 a=1 mode=mix mul=#e6e6e6 hold=1\n")[0]
    assert cmd["mode"] == "mix" and cmd["mul"] == [0xE6, 0xE6, 0xE6]
    assert cmd["hold"] == 1.0


def test_不写mode就是老行为():
    cmd = parse_text("@paint bg #cccccc a=0.5\n")[0]
    assert cmd["mode"] == "mul" and cmd["mul"] is None and cmd["hold"] == 0.0


def test_坏参数要报():
    for bad in ("@paint 杰西卡 #887454 mode=light\n",
                "@paint 杰西卡 #887454 mode=mix\n",           # 缺 mul=
                "@paint 杰西卡 #887454 mul=#12\n",
                "@paint 杰西卡 #887454 hold=-1\n",
                "@paint 杰西卡 #887454 hold=abc\n"):
        with pytest.raises(GalSyntaxError):
            parse_text(bad)


def test_能原样写回():
    src = ("@paint 杰西卡 #887454 a=1 mode=mix mul=#e6e6e6 hold=1\n"
           "@paint 伊万 #57754c a=1 mode=add\n"
           "@paint bg #cccccc a=0.5\n"
           "@paint 杰西卡 无\n")
    out = dump_text(parse_text(src))
    assert "@paint 杰西卡 #887454 a=1 mode=mix mul=#e6e6e6 hold=1" in out
    assert "@paint 伊万 #57754c a=1 mode=add" in out
    assert "@paint bg #cccccc a=0.5" in out
    assert "@paint 杰西卡 无" in out
    # 往返再解析不能炸（_dump 早先压根没有 @paint 分支，一存盘就抛「未知指令类型」）
    assert len(parse_text(out)) == 4


# ---------- 状态 ----------

def test_进状态并存档可读(tmp_path):
    script = tmp_path / "x.gal"
    script.write_text("@paint 杰西卡 #887454 a=1 mode=mix mul=#e6e6e6 hold=1\n@ 旁白\n"
                      "@label x\n@end\n", encoding="utf-8")
    rt = Runtime()
    rt.load(str(script))
    rt.step()
    spec = rt.snapshot()["paints"]["杰西卡"]
    assert spec["mode"] == "mix" and spec["mul"] == [0xE6, 0xE6, 0xE6]
    assert spec["hold"] == 1.0


def test_无_会删掉这个对象(tmp_path):
    script = tmp_path / "y.gal"
    script.write_text("@paint 杰西卡 #887454 a=1 mode=add\n@paint 杰西卡 无\n@ 旁白\n"
                      "@label x\n@end\n", encoding="utf-8")
    rt = Runtime()
    rt.load(str(script))
    rt.step()
    rt.step()
    assert "杰西卡" not in (rt.snapshot().get("paints") or {})


# ---------- 渲染 ----------

def _state(paints):
    return {"bg": None, "sprites": [], "fg": None, "cg": None, "say": None,
            "history": [], "pending_choice": None, "tint": None, "blur": None,
            "glow": None, "ui": None, "vfx": None, "paints": paints,
            "chapter": None, "ending": None, "transition": None, "camera_zoom": 1.0}


def test_加法档只加不减():
    """一块中灰：加法光之后每个通道都变大，且不会变暗。"""
    box = [1000]
    r = renderer_api.Renderer((W, H), PROJ, now_ms=lambda: box[0])
    r._present = lambda: None
    surf = pygame.Surface((W, H))
    surf.fill((90, 90, 90))
    r._paints_state = {"t": {"color": [40, 20, 10], "alpha": 1.0, "mode": "add"}}
    out = r._painted(surf, "t")
    px = out.get_at((10, 10))
    assert (px.r, px.g, px.b) == (130, 110, 100)


def test_混合档先乘后加():
    box = [1000]
    r = renderer_api.Renderer((W, H), PROJ, now_ms=lambda: box[0])
    r._present = lambda: None
    surf = pygame.Surface((W, H))
    surf.fill((100, 100, 100))
    r._paints_state = {"t": {"color": [10, 20, 30], "alpha": 1.0, "mode": "mix",
                             "mul": [128, 128, 128]}}
    out = r._painted(surf, "t")
    px = out.get_at((10, 10))
    # 100×128/255 ≈ 50，再各加 10/20/30
    assert abs(px.r - 60) <= 2 and abs(px.g - 70) <= 2 and abs(px.b - 80) <= 2


def test_乘法档仍然是老样子():
    box = [1000]
    r = renderer_api.Renderer((W, H), PROJ, now_ms=lambda: box[0])
    r._present = lambda: None
    surf = pygame.Surface((W, H))
    surf.fill((200, 200, 200))
    r._paints_state = {"t": {"color": [128, 128, 128], "alpha": 1.0, "mode": "mul"}}
    out = r._painted(surf, "t")
    px = out.get_at((10, 10))
    assert abs(px.r - 100) <= 2 and abs(px.g - 100) <= 2


def test_hold到点自动恢复():
    """hold=1：同一档特效在 t0+0.2s 还画，t0+1.2s 就当没着色。"""
    box = [1000]
    r = renderer_api.Renderer((W, H), PROJ, now_ms=lambda: box[0])
    r._present = lambda: None
    surf = pygame.Surface((W, H))
    surf.fill((60, 60, 60))
    r._paints_state = {"t": {"color": [100, 100, 100], "alpha": 1.0,
                             "mode": "add", "hold": 1.0}}
    box[0] = 1200
    assert r._painted(surf, "t").get_at((10, 10)).r > 100
    box[0] = 2300          # 距第一次看到这档 1.1 秒 > hold
    out = r._painted(surf, "t")
    assert (out.get_at((10, 10)).r, out.get_at((10, 10)).g) == (60, 60)


def test_hold为0就一直挂着():
    box = [1000]
    r = renderer_api.Renderer((W, H), PROJ, now_ms=lambda: box[0])
    r._present = lambda: None
    surf = pygame.Surface((W, H))
    surf.fill((60, 60, 60))
    r._paints_state = {"t": {"color": [100, 100, 100], "alpha": 1.0, "mode": "add"}}
    box[0] = 99000
    assert r._painted(surf, "t").get_at((10, 10)).r > 100

