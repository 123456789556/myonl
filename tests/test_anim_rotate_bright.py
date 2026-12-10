# -*- coding: utf-8 -*-
"""@anim 维度扩展验收：rotate（度）与 bright（亮度倍率）。

为什么要这一组：
- 复刻《机械恋心》时，原作立绘的表演不止"移一下/淡一下"，还有整个人歪一下、
  暗一下再回来的写法，靠 @anim 现在这 4 个维度做不出来。
- 两端行为必须一致：解析器（py / js）都认、桌面渲染（pygame）与网页播放器（canvas）
  都真按同一个方向转、同一个倍率亮。对不上就是同一行剧本两个样子。

JS 侧没有 node 时跳过实跑，源码级断言照跑。
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")  # 无头，必须在 import pygame 之前

import pygame
import pytest

from engine.parser import GalSyntaxError, dump_text, parse_text
from engine.renderer import Renderer

pytestmark = [pytest.mark.ui]

ROOT = Path(__file__).resolve().parents[1]

OK_SCRIPTS = [
    "@label start\n@anim 玛丽 rotate=-12~0 0.6 ease=ease_out\n@end",
    "@label start\n@anim 玛丽 bright=0.6~1 0.4\n@end",
    "@label start\n@anim 玛丽 rotate=0 0\n@end",
]

BAD_SCRIPTS = [
    "@label start\n@anim 玛丽 rotate=200 1\n@end",     # 角度越界
    "@label start\n@anim 玛丽 bright=2.5 1\n@end",     # 亮度越界
    "@label start\n@anim 玛丽 bright=-1 1\n@end",      # 亮度为负
]


# ==================== 1. Python 解析 ====================

@pytest.mark.parametrize("script", OK_SCRIPTS)
def test_python_accepts(script):
    ins = [i for i in parse_text(script) if i["op"] == "anim"][0]
    assert ins["param"] in ("rotate", "bright")


def test_dump_roundtrip():
    for script in OK_SCRIPTS:
        ins = [i for i in parse_text(script) if i["op"] == "anim"]
        assert dump_text(ins).strip() == script.splitlines()[1]


@pytest.mark.parametrize("script", BAD_SCRIPTS)
def test_python_rejects(script):
    with pytest.raises(GalSyntaxError):
        parse_text(script)


# ==================== 2. JS 解析对拍 ====================

JS_PROBE = r"""
const path = require("path");
const P = require(path.join(process.argv[1], "engine", "parser.js"));
const ok = JSON.parse(process.argv[2]), bad = JSON.parse(process.argv[3]);
const out = {ok: [], bad: []};
for (const s of ok) { const r = P.parseText(s); out.ok.push(r.ok ? r.instructions : {error: r.error}); }
for (const s of bad) { const r = P.parseText(s); out.bad.push(r.ok ? null : r.error); }
console.log(JSON.stringify(out));
"""


def _js_probe():
    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过 JS 侧实跑")
    out = subprocess.run(
        ["node", "-e", JS_PROBE, str(ROOT), json.dumps(OK_SCRIPTS), json.dumps(BAD_SCRIPTS)],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_js_accepts_and_matches_fields():
    data = _js_probe()
    for script, got in zip(OK_SCRIPTS, data["ok"]):
        assert isinstance(got, list), f"JS 解析失败：{script}"
        want = [{k: v for k, v in i.items() if k != "file"}
                for i in parse_text(script)]
        assert [{k: v for k, v in i.items() if k != "file"} for i in got] == want


def test_js_rejects_with_same_message():
    data = _js_probe()
    for script, got in zip(BAD_SCRIPTS, data["bad"]):
        with pytest.raises(GalSyntaxError) as ei:
            parse_text(script)
        assert got is not None, f"JS 没拦住：{script}"
        assert got["message"] == ei.value.message
        assert got["line"] == ei.value.line


# ==================== 3. 桌面渲染 ====================

@pytest.fixture()
def ren(tmp_path, monkeypatch):
    img_dir = tmp_path / "images"
    img_dir.mkdir()
    surf = pygame.Surface((100, 100), pygame.SRCALPHA)
    surf.fill((255, 0, 0, 255))
    pygame.image.save(surf, str(img_dir / "玛丽_微笑.png"))
    box = [0]
    monkeypatch.setattr(Renderer, "_now_ms", lambda self: box[0])
    r = Renderer((1280, 720), str(tmp_path))
    r.box = box
    try:
        yield r
    finally:
        r.close()


SPRITE = {"char": "玛丽", "expr": "微笑", "pos": "中"}
STATE = {"bg": None, "sprites": [SPRITE], "history": [], "pending_choice": None,
         "characters": {}, "gallery": []}


def _px(ren, x, y):
    return tuple(ren._screen.get_at((x, y)))[:3]


def test_defaults_have_new_dims():
    from engine.render_utils import SPRITE_ANIM_DEFAULTS as D
    assert D["rotate"] == 0.0 and D["bright"] == 1.0


def test_rotate_turns_the_image(ren):
    rect = ren._sprite_rect((100, 100), SPRITE, 0, 1)
    # 转 45° 后方形立绘会往上扫，取「顶边上方 3px、正对中心」那一点：不转是黑的，转了被盖住。
    # 坐标从 rect 现算，不写死像素（P464 统一高度后 rect 高度不再是原图像素）。
    x, y = rect.centerx, rect.top - 3
    ren.render(STATE)
    assert _px(ren, x, y) == (0, 0, 0)
    ren.play_anim("玛丽", "rotate", None, 45, 0)   # 秒数 0 = 直达
    ren.render(STATE)
    assert _px(ren, x, y) == (255, 0, 0)


def test_bright_halves_the_color(ren):
    ren.play_anim("玛丽", "bright", None, 0.5, 0)
    ren.render(STATE)
    r, g, b = _px(ren, 640, 490)
    assert 120 <= r <= 135 and (g, b) == (0, 0)


def test_bright_zero_is_black(ren):
    ren.play_anim("玛丽", "bright", None, 0.0, 0)
    ren.render(STATE)
    assert _px(ren, 640, 490) == (0, 0, 0)


def test_no_anim_leaves_screen_untouched(ren):
    ren.render(STATE)
    assert ren._sprite_anim == {}
    assert _px(ren, 640, 490) == (255, 0, 0)