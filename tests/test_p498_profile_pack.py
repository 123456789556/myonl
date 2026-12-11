# -*- coding: utf-8 -*-
"""P498：按目标设备降边——包可以大，但不该带用不上的像素。

背景：原作的背景是 4096×2048，一张解到内存 33 MB；桌面画布 1280×720、
手机 390 CSS 宽。原图直接拷进包，等于让玩家设备去扛永远显示不出来的像素。

本文件锁四件事：
1. profile 名换成像素上限的映射是明确的（空=不降边）；
2. 手机档真的把大图缩到 1600 并落成 webp，manifest 跟着改，省下的字节有记录；
3. 默认档（不传 profile）原样拷贝，扩展名和字节都不动——不许偷偷改老行为；
4. share --profile both 真出两包（电脑 / 手机），且各自带自己的 zip。
"""
from __future__ import annotations

import json
import os
import sys

import pytest

pytestmark = [pytest.mark.unit]

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _big_png(path: str, size=(4096, 2048)) -> None:
    """一张「像背景」的大图：平滑渐变放大，PNG 压得动、缩边也压得动。

    别用噪点图造用例：噪点 PNG 本身就很胖，缩到 2560 的 WebP 反而更大，
    压缩器会正确地拒绝，用例就会假失败（写入磁盘的那种真实素材同理）。
    """
    from PIL import Image, ImageDraw
    small = Image.new("RGB", (256, 128))
    d = ImageDraw.Draw(small)
    for i in range(256):
        d.line([(i, 0), (i, 128)], fill=(i, 255 - i, (i * 3) % 255))
    small.resize(size, Image.Resampling.BICUBIC).save(path)


def _project(tmp_path, size=(4096, 2048)):
    proj = tmp_path / "proj"
    (proj / "images").mkdir(parents=True)
    (proj / "剧本").mkdir(parents=True)
    _big_png(str(proj / "images" / "bg_大图.png"), size)
    (proj / "剧本" / "main.gal").write_text(
        "@bg bg_大图\n@label 起\n@[旁白] 一\n@end\n", encoding="utf-8")
    cfg = {"window_title": "降边用例", "canvas_size": [1280, 720],
           "script": "剧本/main.gal"}
    (proj / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    return proj


def test_profile映射():
    from engine import pack_images
    assert pack_images.edge_for("") == 0
    assert pack_images.edge_for("auto") == 0
    assert pack_images.edge_for("desktop") == 2560
    assert pack_images.edge_for("mobile") == 1600
    assert pack_images.edge_for("MOBILE") == 1600
    assert pack_images.edge_for("不认识") == 0


def test_手机档把大图缩到1600并存webp(tmp_path):
    from PIL import Image
    from engine import webpack
    proj = _project(tmp_path)
    out = tmp_path / "web"
    stat = webpack.build_web(str(proj), str(out), profile="mobile")
    assert stat["max_edge"] == 1600
    assert stat["saved_bytes"] > 0
    pack = json.loads((out / "pack.json").read_text(encoding="utf-8"))
    rel = pack["assets"]["bg_大图"]
    assert rel.endswith(".webp"), rel
    with Image.open(out / rel) as im:
        assert max(im.size) == 1600


def test_默认档原样拷贝不动字节(tmp_path):
    from engine import webpack
    proj = _project(tmp_path)
    out = tmp_path / "web"
    stat = webpack.build_web(str(proj), str(out))
    assert stat["max_edge"] == 0 and stat["saved_bytes"] == 0
    pack = json.loads((out / "pack.json").read_text(encoding="utf-8"))
    assert pack["assets"]["bg_大图"].endswith(".png")
    src = os.path.getsize(str(proj / "images" / "bg_大图.png"))
    dst = os.path.getsize(str(out / pack["assets"]["bg_大图"]))
    assert src == dst


def test_旁白不画null名字牌():
    """旁白句（say.char 为 null）以前会在面板左上角画出一个「null」牌。

    真身是 drawDialogue 里无条件调 drawNamePlate：measureText(null) 把 null
    当字符串量宽、fillText(null) 直接把 null 写出去。现在必须被 nameH 挡住。
    """
    src = _src("web", "myonl-player.js")
    assert "if (nameH) drawNamePlate(ctx, vis, say, tx0" in src
    # 老的直调形态不许再出现（那是漏网的写法）
    assert "\n       drawNamePlate(ctx, vis, say, tx0" not in src


def _src(*parts) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_分享出两包电脑与手机(tmp_path):
    from engine import share
    proj = _project(tmp_path)
    out = tmp_path / "分享"
    info = share.run(str(proj), str(out), title="双包", profile="both")
    names = [p["profile"] for p in info["packs"]]
    assert names == ["desktop", "mobile"]
    assert (out / "网页包-电脑" / "pack.json").is_file()
    assert (out / "网页包-手机" / "pack.json").is_file()
    assert (out / "双包-网页包-电脑.zip").is_file()
    assert (out / "双包-网页包-手机.zip").is_file()
    desk = json.loads((out / "网页包-电脑" / "pack.json").read_text(encoding="utf-8"))
    mob = json.loads((out / "网页包-手机" / "pack.json").read_text(encoding="utf-8"))
    assert desk["assets"]["bg_大图"].endswith(".webp")
    assert mob["assets"]["bg_大图"].endswith(".webp")
