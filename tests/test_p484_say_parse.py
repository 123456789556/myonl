# -*- coding: utf-8 -*-
"""P484 验收：编辑器的台词解析与引擎同规则，纯旁白不再被误认成角色。

起因（用户原话）："可视化每次都需要先有角色再下面有文字"。
真原因是 `editor_scene.js` 老 parseSayLine 把 `@ 她在雨里站着。` 的第一个词当角色名，
可视化里就成了「角色=她在雨里站着。+ 空正文」。规则搬到 editor/editor_say.js，
这里用 node 直接跑那份纯函数，和引擎 parser.py `_say / _say_bracket` 对齐。
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tests" / "js" / "say_check.js"

pytestmark = [pytest.mark.unit]


def test_editor_say_rules_match_engine():
    node = shutil.which("node")
    if not node:
        pytest.skip("没装 node，跳过 JS 侧自检")
    proc = subprocess.run([node, str(SCRIPT)], capture_output=True, text=True,
                          encoding="utf-8", timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


def test_editor_page_loads_say_module():
    """index.html 必须先引入 editor_say.js，否则编辑器里 MYONLSay 是 undefined。"""
    html = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
    assert "/editor_say.js" in html
    assert html.index("/editor_say.js") < html.index("/editor_strip.js")


def test_scene_editor_uses_shared_module():
    src = (ROOT / "editor" / "editor_scene.js").read_text(encoding="utf-8")
    assert "MYONLSay" in src
    # 旧实现留下的痕迹不该还在（它会再把人名猜错一次）
    assert "把第一个词当角色名" not in src


def test_say_cards_can_be_narration_without_voice():
    """卡片上「旁白」选项与「不配音」入口都在，作者不用先建角色。"""
    strip = (ROOT / "editor" / "editor_strip.js").read_text(encoding="utf-8")
    assert "旁白" in strip
    assert "sf-voice" in strip
    scene = (ROOT / "editor" / "editor_scene.js").read_text(encoding="utf-8")
    assert "sayVoiceOwned" in scene
    # 新增台词默认旁白（旧实现默认取第一个角色）
    assert 'who: ""' in scene