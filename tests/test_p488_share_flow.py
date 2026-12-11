"""P488 分享全流程：一条命令把作品做成能发出去的东西。

这里不测网页播放器本身（那有别的用例），只钉住分享链的四个契约：
1. 按顺序出三样东西：网页包 / zip / 单文件；
2. 输出里带分享标记 MYONL_SHARE（播放器靠它跳过「首次设置」，直接进标题）；
3. 静态服务的根目录真的是网页包（以前写成类属性 → 服务起在引擎源码目录，打开是一屏 .py）；
4. 没指定入口剧本时能自己找到 .gal。
"""
from __future__ import annotations

import base64
import json
import os

import pytest

from engine import share

pytestmark = [pytest.mark.integration]

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def _make_project(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "images").mkdir(exist_ok=True)
    (root / "images" / "bg.png").write_bytes(PNG_1PX)
    (root / "config.json").write_text(json.dumps({
        "window_title": "分享用例",
        "dialogue": {"default": {"panel": "#f7f7f7", "fg": "#1a1a1a"}},
    }, ensure_ascii=False), encoding="utf-8")
    (root / "script.gal").write_text("@bg bg\n@ 你好，世界。\n@ 第二句。\n", encoding="utf-8")
    return root


def test_share_flow_produces_three_artifacts(tmp_path):
    proj = _make_project(tmp_path / "作品")
    out = tmp_path / "输出"
    info = share.run(str(proj), str(out), title="分享用例")

    assert os.path.isfile(os.path.join(info["web"], "index.html"))
    assert os.path.isfile(os.path.join(info["web"], "pack.json"))
    assert os.path.isfile(info["zip"])
    assert os.path.isfile(info["single"])
    assert os.path.getsize(info["single"]) > 1000
    assert isinstance(info["missing"], list)


def test_share_builds_carry_share_flag(tmp_path):
    proj = _make_project(tmp_path / "作品")
    info = share.run(str(proj), str(tmp_path / "输出"), title="分享用例")
    html = open(os.path.join(info["web"], "index.html"), encoding="utf-8").read()
    assert "window.MYONL_SHARE = 1;" in html
    single = open(info["single"], encoding="utf-8").read()
    assert "MYONL_SHARE" in single


def test_serve_uses_constructor_directory():
    """回归：directory 只能走构造参数，写成类属性会被忽略（服务跑到引擎源码目录）。"""
    import inspect
    src = inspect.getsource(share._serve)
    assert "functools.partial(_QuietHandler, directory=folder)" in src
    assert '{"directory": folder}' not in src


def test_guess_script_prefers_script_gal(tmp_path):
    proj = _make_project(tmp_path / "作品")
    assert share._guess_script(str(proj)) == "script.gal"


def test_guess_script_picks_juben_folder(tmp_path):
    proj = tmp_path / "作品"
    (proj / "剧本").mkdir(parents=True)
    (proj / "剧本" / "b.gal").write_text("@ 一\n", encoding="utf-8")
    (proj / "剧本" / "a.gal").write_text("@ 一\n", encoding="utf-8")
    assert share._guess_script(str(proj)) == os.path.join("剧本", "a.gal")