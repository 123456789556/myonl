"""P481：@vfx 画面特效（噪点 / 旋转模糊）——解析、状态、桌面渲染。

渲染侧直接调 SceneMixin 的方法（_apply_vfx_layer），和 test_p480_ui 一个路子：
摆好 _scene 再渲，量像素差，不依赖开窗。
"""
from __future__ import annotations

import json

import pygame
import pytest

from engine import renderer as renderer_api
from engine.parser import GalSyntaxError, dump_text, parse_text
from engine.runtime import Runtime

pytestmark = [pytest.mark.unit]


# ---------- 解析 ----------

def test_解析噪点():
    cmd = parse_text("@vfx noise 0.5\n")[0]
    assert cmd["op"] == "vfx" and cmd["kind"] == "noise"
    assert cmd["strength"] == 0.5 and cmd["secs"] == 0.0


def test_解析旋转模糊带秒数():
    cmd = parse_text("@vfx roll 1 secs=1.2\n")[0]
    assert cmd["kind"] == "roll" and cmd["strength"] == 1.0 and cmd["secs"] == 1.2


def test_位置秒数也认():
    cmd = parse_text("@vfx roll 0.4 0.6\n")[0]
    assert cmd["strength"] == 0.4 and cmd["secs"] == 0.6


def test_解析关闭():
    cmd = parse_text("@vfx 无\n")[0]
    assert cmd["kind"] is None and cmd["strength"] == 0.0


def test_类型错误要报():
    for bad in ("@vfx 雪花 1\n", "@vfx noise\n", "@vfx noise 2\n",
                "@vfx noise 0.5 color=#ffffff\n", "@vfx roll 0.5 0.6 0.7\n"):
        with pytest.raises(GalSyntaxError):
            parse_text(bad)


def test_能原样写回():
    out = dump_text(parse_text("@vfx noise 0.4 secs=0.8\n@vfx 无 0.3\n"))
    assert "@vfx noise 0.4 secs=0.8" in out
    assert "@vfx 无 secs=0.3" in out   # 写回统一用 secs=，读进来时两种都认


# ---------- 状态 ----------

def test_进状态并存档可读(tmp_path):
    script = tmp_path / "x.gal"
    script.write_text("@vfx noise 0.6\n@ 旁白\n@label x\n@end\n", encoding="utf-8")
    rt = Runtime()
    rt.load(str(script))
    ev = rt.step()
    assert ev["type"] == "vfx" and ev["kind"] == "noise"
    assert rt.snapshot()["vfx"]["strength"] == 0.6


def test_关掉之后状态是空的(tmp_path):
    script = tmp_path / "y.gal"
    script.write_text("@vfx noise 1\n@vfx 无\n@ 旁白\n@label x\n@end\n", encoding="utf-8")
    rt = Runtime()
    rt.load(str(script))
    rt.step()
    rt.step()
    assert rt.snapshot()["vfx"] is None


# ---------- 渲染 ----------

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


def _blank(ren):
    surf = pygame.Surface((640, 360))
    surf.fill((0, 0, 0))
    ren._scene = surf
    return surf


def _mean(surf):
    data = pygame.image.tobytes(surf, "RGB")
    return sum(data) / len(data)


def test_噪点是加法_只会更亮(ren_factory):
    ren = ren_factory()
    surf = _blank(ren)
    dark = _mean(surf)
    ren._apply_vfx_layer({"vfx": {"kind": "noise", "strength": 1.0, "secs": 0}}, now=0)
    assert _mean(surf) > dark


def test_关掉之后整屏回黑(ren_factory):
    ren = ren_factory()
    surf = _blank(ren)
    ren._apply_vfx_layer({"vfx": {"kind": "noise", "strength": 1.0, "secs": 0}}, now=0)
    ren._apply_vfx_layer({"vfx": None}, now=100)
    surf.fill((0, 0, 0))
    ren._apply_vfx_layer({"vfx": None}, now=200)
    assert _mean(surf) == pytest.approx(0.0, abs=0.5)


def test_旋转模糊不改尺寸(ren_factory):
    ren = ren_factory()
    surf = _blank(ren)
    ren._apply_vfx_layer({"vfx": {"kind": "roll", "strength": 1.0, "secs": 0}}, now=0)
    assert ren._scene.get_size() == (640, 360)


def test_强度能淡变(ren_factory):
    ren = ren_factory()
    _blank(ren)
    st = {"vfx": {"kind": "noise", "strength": 1.0, "secs": 1.0}}
    ren._apply_vfx_layer(st, now=0)
    assert ren._vfx_cur == pytest.approx(0.0, abs=0.02)
    ren._apply_vfx_layer(st, now=500)
    mid = ren._vfx_cur
    assert 0.05 < mid < 0.95
    ren._apply_vfx_layer(st, now=1200)
    assert ren._vfx_cur > mid


def test_设置里关掉特效就不画(ren_factory, monkeypatch):
    ren = ren_factory()
    monkeypatch.setattr(ren, "_reduce_effects", lambda: True)
    surf = _blank(ren)
    ren._apply_vfx_layer({"vfx": {"kind": "noise", "strength": 1.0, "secs": 0}}, now=0)
    assert _mean(surf) == pytest.approx(0.0, abs=0.5)
