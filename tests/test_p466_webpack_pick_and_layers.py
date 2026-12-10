"""P466：网页打包器的三处硬缺口。

复刻工程暴露出来的真实故障，不是理论问题：

1. 根目录躺着一份转换中途的 `script.gal`，真剧本在 `剧本/` 里，
   打包器按"先 root/script.gal"静默挑走旧稿 —— 手机上玩的是半成品。
2. 分层立绘 `images/layers/角色/部位_表情.png` 桌面端能运行时合成，
   网页端只有平铺图可用，打包时全被记成"缺素材"。
3. 没转换完的 Nova 代码（`@<| jump_to 'x' |>`）被当台词收进剧本，
   网页端就卡在那一句上循环，还把它原样画出来。

对应三个函数：_pick_script / _sprite_source / _nova_leftovers。
"""
from __future__ import annotations

import json
import os

import pytest

from engine import parser as parser_mod
from engine import webpack

pytestmark = [pytest.mark.unit]


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def test_配置里的script优先于根目录旧稿(tmp_path):
    root = str(tmp_path)
    _write(os.path.join(root, "script.gal"), "@ 旧稿\n")
    _write(os.path.join(root, "剧本", "序章.gal"), "@ 正稿\n")
    _write(os.path.join(root, "config.json"),
           json.dumps({"script": "剧本/序章.gal"}, ensure_ascii=False))
    assert os.path.basename(webpack._pick_script(root)) == "序章.gal"


def test_配置里的script指向不存在的文件要报错(tmp_path):
    root = str(tmp_path)
    _write(os.path.join(root, "script.gal"), "@ 稿\n")
    _write(os.path.join(root, "config.json"),
           json.dumps({"script": "剧本/没有这个.gal"}, ensure_ascii=False))
    with pytest.raises(FileNotFoundError, match="没有这个文件"):
        webpack._pick_script(root)


def test_没有config时先找根目录script_gal(tmp_path):
    root = str(tmp_path)
    _write(os.path.join(root, "script.gal"), "@ 稿\n")
    _write(os.path.join(root, "剧本", "别的.gal"), "@ 别的\n")
    assert webpack._pick_script(root) == os.path.join(root, "script.gal")


def test_剧本目录只有一份gal就用它(tmp_path):
    root = str(tmp_path)
    _write(os.path.join(root, "剧本", "只有这份.gal"), "@ 稿\n")
    assert os.path.basename(webpack._pick_script(root)) == "只有这份.gal"


def test_剧本目录多份时选带include的合集入口(tmp_path):
    root = str(tmp_path)
    _write(os.path.join(root, "剧本", "ch1.gal"), "@ 一\n")
    _write(os.path.join(root, "剧本", "ch2.gal"), "@ 二\n")
    _write(os.path.join(root, "剧本", "全书.gal"),
           "@include ch1.gal\n@include ch2.gal\n")
    assert os.path.basename(webpack._pick_script(root)) == "全书.gal"


def test_分不出主剧本就报错而不是乱挑(tmp_path):
    root = str(tmp_path)
    _write(os.path.join(root, "剧本", "a.gal"), "@ 一\n")
    _write(os.path.join(root, "剧本", "b.gal"), "@ 二\n")
    with pytest.raises(FileNotFoundError, match="分不出主剧本"):
        webpack._pick_script(root)


def _png(path: str, size=(64, 96), color=(255, 0, 0, 255)) -> None:
    from PIL import Image

    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGBA", size, color).save(path)


def test_分层立绘在打包时拼成一张平铺图(tmp_path):
    root = str(tmp_path)
    _png(os.path.join(root, "images", "layers", "伊藤", "身体_a正常.png"))
    out = os.path.join(root, "assets")
    os.makedirs(out, exist_ok=True)
    made = webpack._sprite_source(
        root, "伊藤_a正常", ("伊藤", "a正常", {"身体": "a正常"}), out)
    assert made and os.path.isfile(made)
    from PIL import Image

    with Image.open(made) as im:
        assert im.size == (64, 96)


def test_分层表为空时按身体_表情兜底(tmp_path):
    root = str(tmp_path)
    _png(os.path.join(root, "images", "layers", "梦颜", "身体_正常.png"))
    out = os.path.join(root, "assets")
    os.makedirs(out, exist_ok=True)
    made = webpack._sprite_source(root, "梦颜_正常", ("梦颜", "正常", {}), out)
    assert made and os.path.isfile(made)


def test_一层都找不到返回None(tmp_path):
    root = str(tmp_path)
    out = os.path.join(root, "assets")
    os.makedirs(out, exist_ok=True)
    assert webpack._sprite_source(
        root, "路人_正常", ("路人", "正常", {"身体": "正常"}), out) is None


def test_扫出没转换完的Nova代码():
    prog = [
        {"op": "say", "text": "@<| jump_to 'ch1_2' |>", "file": "script.gal", "line": 110},
        {"op": "say", "text": "正常台词，不该被误判", "file": "script.gal", "line": 111},
    ]
    hits = webpack._nova_leftovers(prog)
    assert [(h[0], h[1]) for h in hits] == [("script.gal", 110)]


def test_正常剧本扫不出Nova残留(tmp_path):
    path = os.path.join(str(tmp_path), "ok.gal")
    _write(path, "@ 供电已恢复\n@[陈京] 走吧。\n")
    prog = parser_mod.parse_file(path)
    assert webpack._nova_leftovers(prog) == []