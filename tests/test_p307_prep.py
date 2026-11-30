"""P307：准备清单——作品卡「素材数」按引用算，AI 的 inspect 给出每幕缺口。

两件事都指向同一个毛病：以前工具只认「文件夹里有什么」，不认「这个作品用了什么」。
手机端更糟，卡片上的数字是全设备共享库的总数，每张卡都写同一个数。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

REPO = Path(__file__).resolve().parents[1]
CLI = REPO / "tools" / "myonl_cli.py"

SCRIPT = """@label 开场
@bg 教室
@show 林晚 微笑
@music 主题
@ 林晚 第一句带 @bg 教室 的台词不算引用。
@ 旁白 @show 谁 什么 也不算。
@end
"""


def test_引用计数只数真指令_不数台词里的字样():
    from engine.asset_refs import used_asset_names as _used_asset_names

    names = _used_asset_names(SCRIPT)
    assert names == {"教室", "林晚_微笑", "主题"}


def test_引用计数去重且忽略注释():
    from engine.asset_refs import used_asset_names as _used_asset_names

    text = "@bg 教室\n@bg 教室\n# @bg 注释\n@bg 无\n"
    assert _used_asset_names(text) == {"教室"}


def _run(*args: str) -> tuple[dict, int]:
    p = subprocess.run([sys.executable, str(CLI), *args], capture_output=True, text=True,
                       encoding="utf-8", cwd=str(REPO))
    return json.loads(p.stdout or "{}"), p.returncode


def test_inspect_给出每幕缺的素材(tmp_path):
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / "script.gal").write_text(SCRIPT, encoding="utf-8")
    data, code = _run("inspect", "--project", str(proj))
    assert code == 0 and data["ok"]
    assert data["gaps"] == [{"label": "开场", "missing": [
        {"n": 1, "need": "images/教室.png"},
        {"n": 2, "need": "images/林晚_微笑.png"},
        {"n": 3, "need": "audio/主题.ogg"},
    ]}]


def test_inspect_素材补齐后缺口消失(tmp_path):
    proj = tmp_path / "p"
    (proj / "images").mkdir(parents=True)
    (proj / "audio").mkdir()
    (proj / "script.gal").write_text(SCRIPT, encoding="utf-8")
    for f in ("images/教室.png", "images/林晚_微笑.png"):
        (proj / f).write_bytes(b"x")
    (proj / "audio" / "主题.ogg").write_bytes(b"x")
    data, code = _run("inspect", "--project", str(proj))
    assert code == 0
    assert data["gaps"] == []


def test_手机端作品卡不再用全局素材总数():
    js = (REPO / "editor" / "gal_offline.js").read_text(encoding="utf-8")
    refs = (REPO / "editor" / "offline_refs.js").read_text(encoding="utf-8")
    assert "assets: window.MYONLRefs.countRefs(p.text)" in js, "卡片素材数必须按本作品引用算"
    assert "assets: idxRead().length" not in js, "全局库总数不能再出现在卡片上"
    assert "function countRefs(text)" in refs
    assert "function coverOf(text)" in refs
    assert "if (!n && q.folder)" in js, "首页卡片传 folder 的封面请求必须认得"
    # 导出前先报缺口，不能缺图缺声也照样导
    assert "还缺 \" + miss.length + \" 个素材" in refs


def test_手机端封面走fetch_离线壳才出得来图():
    home = (REPO / "editor" / "mobile" / "editor_home.js").read_text(encoding="utf-8")
    assert "function paintThumb(el, folder)" in home
    assert 'window.fetch("/api/thumb?folder=' in home
    # 走 fetch 的那条封面路不能再用 Image()（它不经过离线壳的 /api/* 拦截）
    seg = home.split("function paintThumb")[1].split("function card(")[0]
    assert "new Image()" not in seg
