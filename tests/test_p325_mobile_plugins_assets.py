"""P325 契约：手机端不再被 @plug / @minigame 参数 / 视频预览卡住。

1. @plug 在手机解析器里是合法指令，播放器走 JS 注册表（不是 Python 插件）；
2. @minigame 名字后可带任意参数，参数进 core 会话并随 init 消息发给小游戏；
3. 视频导入时抽一帧 240 边当预览图，游玩仍用原片；素材列表懒加载。
"""

import pytest
from pathlib import Path

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_parser_js_accepts_plug_with_args():
    js = _read("engine/parser.js")
    assert 'var UNSUPPORTED_DIRECTIVES = ["include"]' in js
    assert 'if (baseName === "plug")' in js
    assert 'op: "plug", plugin: pname, args:' in js


def test_player_has_js_plugin_registry_and_builtins():
    js = _read("web/myonl-player.js")
    assert "window.MYONLRegisterPlugin" in js
    for name in ("toast", "shake", "flash"):
        assert 'window.MYONLRegisterPlugin("' + name + '"' in js
    body = js.split('case "plug":', 1)[1].split("break;", 1)[0]
    assert "MYONLPlugins[pname]" in body
    assert "没有实现，已跳过" in body


def test_minigame_args_flow():
    py = _read("engine/parser.py")
    assert '"args": parts[1:]' in py
    core = _read("web/myonl-core.js")
    assert "args: Array.isArray(meta && meta.args)" in core
    player = _read("web/myonl-player.js")
    assert "args: s.args || []" in player


def test_video_poster_and_lazy_library():
    js = _read("editor/gal_offline.js")
    assert "function videoThumb(file)" in js
    assert "kind: \"video\", thumb: r.thumb" in js
    assert "if (v.thumb) return v.thumb;" in js
    mobile = _read("editor/mobile/editor_trash.js")
    assert 'loading="lazy" data-th=' in mobile


def test_mobile_include_expands_on_multi_file_import():
    core = _read("editor/gal_offline.js")
    assert "window.MYONLIncludes" in core
    assert "function expandOne(map, item, seen)" in core
    assert "找不到 @include 的文件" in core
    exporter = _read("editor/mobile/editor_export.js")
    assert "inp.multiple = true" in exporter
    assert "window.MYONLIncludes.expand(fl)" in exporter
