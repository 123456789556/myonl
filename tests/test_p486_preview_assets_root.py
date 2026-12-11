# -*- coding: utf-8 -*-
"""P486：编辑器预览的配置/素材根必须落在作品根，而不是剧本子目录。

复刻工程的结构是「作品根/config.json + 作品根/images/ + 作品根/剧本/ch1_1.gal」。
预览为了让 @include 找对文件，把临时剧本写在 剧本/ 里；但以前连素材根也一起
用了 剧本/，于是 Renderer 读到的是「没有 config.json」和「没有 images/」——
右侧预览永远是深色空画面，跟游戏里跑出来的白底面板不是一回事。
"""

from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.unit]


def _fake_renderer(seen: dict, png_path: str):
    class _Ren:
        def __init__(self, size=None, assets_root=".", *, clock=None, now_ms=None):
            seen["assets_root"] = assets_root
            seen["size"] = size

        def render(self, state):
            seen["rendered"] = seen.get("rendered", 0) + 1

        def reveal_all(self):
            pass

        def play_sfx(self, name):
            pass

        def screenshot(self):
            return png_path

        def close(self):
            pass

    return _Ren


def _fake_runtime():
    class _Rt:
        def load(self, *a, **k):
            pass

        def snapshot(self, *a, **k):
            return {"finished": True}

        def step(self, *a, **k):
            return {"type": "wait"}

        def choose(self, *a, **k):
            pass

    return _Rt()


def _run(monkeypatch, tmp_path, **kwargs):
    from engine import editor_preview as ep
    import engine.renderer as renderer_mod

    png = tmp_path / "shot.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")
    seen: dict = {}
    monkeypatch.setattr(renderer_mod, "Renderer", _fake_renderer(seen, str(png)))
    monkeypatch.setattr(ep, "_preview_png_helper", None, raising=False)

    import engine.runtime as runtime_mod
    monkeypatch.setattr(runtime_mod, "Runtime", _fake_runtime)

    script = tmp_path / "作品" / "剧本" / "ch1_1.gal"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("@ 一句旁白\n", encoding="utf-8")

    ep._preview_png(str(script), str(script.parent), max_frames=1, **kwargs)
    return seen


def test_给作品根时配置与素材都读作品根(monkeypatch, tmp_path):
    root = tmp_path / "作品"
    root.mkdir()
    seen = _run(monkeypatch, tmp_path, cfg_root=str(root))
    assert os.path.realpath(seen["assets_root"]) == os.path.realpath(str(root))


def test_不给作品根时仍用剧本目录_老行为不破(monkeypatch, tmp_path):
    seen = _run(monkeypatch, tmp_path)
    expect = tmp_path / "作品" / "剧本"
    assert os.path.realpath(seen["assets_root"]) == os.path.realpath(str(expect))


def test_缓存键把作品根算进去(tmp_path):
    from engine.editor_preview import _preview_cache_key

    a = _preview_cache_key("@ 一\n", str(tmp_path / "剧本"), str(tmp_path / "A"), 30)
    b = _preview_cache_key("@ 一\n", str(tmp_path / "剧本"), str(tmp_path / "B"), 30)
    assert a != b, "换作品根必须换缓存键，否则会拿到上一个作品的预览图"


def test_预览接口把作品根传给渲染(tmp_path):
    src = open(
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "engine", "editor_preview_api.py"),
        encoding="utf-8",
    ).read()
    assert "cfg_root=proj_root" in src
    assert "_preview_cache_key(text, base_dir, proj_root, frames, size)" in src