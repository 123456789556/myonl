"""P300：小游戏能读档了 —— 演到 @minigame 时把那时的数字变量发给它。

以前小游戏一律从零开始：第二轮的猜数字、带分数的关卡都没有局面可继承。
这里定了三件事，都钉成可回归的契约：
1. 纯函数白名单：只发「剧本里真有的、当前是数字的、名字合法的、≤32 个」；
2. 播放器是**等 iframe load 完再发**（立刻发会丢，srcdoc 尤其明显）；
3. 文档写明协议名，别人写小游戏不用猜。
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]


def _init(vars_obj, extra=None):
    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过 JS 内核实跑")
    payload = json.dumps(vars_obj, ensure_ascii=False)
    code = ("const C=require('./web/myonl-core.js');"
            "const v=JSON.parse(process.argv[1]);"
            "process.stdout.write(JSON.stringify(C.minigameInitVars(v)));")
    out = subprocess.run(["node", "-e", code, payload], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_only_legal_vars_are_sent():
    # P302 起字符串也发（长度 ≤64），数组/对象仍然不发
    got = _init({"分数": 3, "名字": "阿", "坏 名": 1, "翻倍": 2.5, "列表": [1]})
    assert got == {"分数": 3, "名字": "阿", "翻倍": 2.5}, "数组和非法名字不发"


def test_proto_keys_and_huge_values_are_skipped():
    got = _init({"__proto__": 1, "constructor": 2, "prototype": 3,
                 "正常": 7, "太大": 1e10})
    assert got == {"正常": 7}


def test_at_most_32_vars():
    many = {f"v{i}": i for i in range(40)}
    got = _init(many)
    assert len(got) == 32, "多了按顺序截断，不静默改名"
    assert got["v0"] == 0 and got["v31"] == 31


def test_player_sends_init_only_after_load():
    src = (ROOT / "web" / "myonl-player.js").read_text(encoding="utf-8")
    assert 'myonl-minigame-init' in src
    # 触发点必须是 load 回调，不能是 mgBody.appendChild 之后立刻 post
    i_load = src.index('mgFrame.addEventListener("load"')
    i_init = src.index('"myonl-minigame-init"')
    assert i_load < i_init, "init 必须挂在 load 里"
    assert "minigameInitVars" in src


def test_spec_documents_init_message():
    spec = (ROOT / "docs" / "engine_spec.md").read_text(encoding="utf-8")
    assert "myonl-minigame-init" in spec


def test_long_press_gives_haptic():
    """长按进多选要有那一下震动 —— 手感靠它告诉手指「按住了」。"""
    src = (ROOT / "editor" / "mobile" / "editor_home.js").read_text(encoding="utf-8")
    i = src.index("pressTimer = setTimeout")
    seg = src[i:src.index("setSel(true, b.dataset.folder)", i)]
    assert "navigator.vibrate" in seg, "震动要在长按触发的那一支里，不是随便找个地方"
