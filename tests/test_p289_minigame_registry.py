# -*- coding: utf-8 -*-
"""P289 契约：小游戏插件 `@minigame` 与注册表（最小可发布形态）。

本轮**只有壳**：注册表 + 解析 + 缺插件时的明确报错 + 写法文档；
不做沙箱运行、不做 postMessage 回传、不做结果写变量（那是 P1 大设计，见
`docs/产品演进计划书.md` P1 章）。

守护点：
1. Python 解析出 `{"op": "minigame", "name": ..., "line": ...}`，且能逐字还原回 `@minigame 名字`；
2. 注册表校验纯函数（`engine/minigame.py`）：命中通过；未命中报错含行号 + 名字 + 已注册名单；
   注册表缺失 → 报「作品还没注册任何小游戏」；
3. 手机端 `engine/parser.js` 的 `validateMinigame` 与 Python 同三条结论、同一段文案（golden 对拍兜底）；
4. `@minigame` 进了两端「支持清单」文案（防文案漏更新）；不在 `UNSUPPORTED_DIRECTIVES` 拒收名单里。

本机没有 node 时，JS 实跑部分跳过；源码级断言照跑。
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from engine.minigame import MinigameError, validate, validate_instructions
from engine.parser import GalSyntaxError, dump_text, parse_text

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]

REGISTRY = {"minigames": {"密码锁": {"entry": "minigames/lock.html", "title": "密码锁"},
                          "拼图": {"entry": "minigames/puzzle.html"}}}

SCRIPT = "@label start\n@minigame 密码锁\n@end\n"


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _js_call(script: str, registry, name: str | None = None, line: int = 2):
    """node 跑 parser.js：解析 + 调 validateMinigame，把结论交给 pytest 判。"""
    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过 JS 侧实跑")
    code = (
        "const P=require('./engine/parser.js');"
        "const r=P.parseText(process.argv[1]);"
        "const reg=JSON.parse(process.argv[2]);"
        "let val=null,mg=null;"
        "if(r.ok){mg=r.instructions.find(i=>i.op==='minigame')||null;"
        "const nm=process.argv[3]&&process.argv[3]!=='__auto__'?process.argv[3]:(mg?mg.name:null);"
        "val=P.validateMinigame(nm,reg," + str(line) + ");}"
        "process.stdout.write(JSON.stringify({ok:r.ok,instructions:r.instructions,error:r.error,mg:mg,val:val}));"
    )
    out = subprocess.run(
        ["node", "-e", code, script, json.dumps(registry, ensure_ascii=False),
         "__auto__" if name is None else name],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


# ---------- 1：解析与还原（Python） ----------


def test_python_parses_minigame():
    prog = parse_text(SCRIPT)
    mg = [i for i in prog if i["op"] == "minigame"]
    assert len(mg) == 1
    assert mg[0]["name"] == "密码锁"
    assert mg[0]["line"] == 2


def test_python_roundtrip_dump_text():
    prog = parse_text(SCRIPT)
    assert dump_text(prog) == SCRIPT, "还原回 .gal 必须逐字一致，否则改一句保存会把行吃掉"


def test_python_accepts_extra_args():
    prog = parse_text("@label start\n@minigame 密码锁 难度=2 时间=30\n@end\n")
    mg = [i for i in prog if i["op"] == "minigame"][0]
    assert mg["name"] == "密码锁"
    assert mg["args"] == ["难度=2", "时间=30"]
    assert dump_text(prog) == "@label start\n@minigame 密码锁 难度=2 时间=30\n@end\n"


def test_python_rejects_no_name():
    with pytest.raises(GalSyntaxError) as ei:
        parse_text("@label start\n@minigame\n@end\n")
    assert ei.value.line == 2
    assert "缺少小游戏名字" in ei.value.message


# ---------- 2：注册表校验纯函数（Python） ----------


def test_validate_hit_passes():
    assert validate("密码锁", REGISTRY, 2) is None


def test_validate_miss_reports_name_and_list():
    err = validate("不存在", REGISTRY, 3)
    assert err is not None
    assert "第 3 行" in err
    assert "不存在" in err
    assert "密码锁" in err and "拼图" in err, "要列出已注册名字清单"


def test_validate_empty_registry_says_nothing_registered():
    err = validate("密码锁", None, 4)
    assert err is not None
    assert "作品还没注册任何小游戏" in err
    assert "minigames" in err
    err2 = validate("密码锁", {}, 4)
    assert "作品还没注册任何小游戏" in err2


def test_validate_bad_charset():
    err = validate("密码 锁", REGISTRY, 5)
    assert err is not None and "不合法" in err


def test_validate_instructions_walks_blocks():
    prog = parse_text("@label start\n@if 好感 >= 1:\n    @minigame 密码锁\n@end\n")
    validate_instructions(prog, REGISTRY)  # 命中，不抛
    with pytest.raises(MinigameError) as ei:
        validate_instructions(prog, {"minigames": {"别的": {"entry": "x.html"}}})
    assert ei.value.line == 3
    assert "密码锁" in ei.value.message


# ---------- 3：JS 侧同三条结论、同一段文案 ----------


def test_js_parses_minigame_same_fields():
    got = _js_call(SCRIPT, REGISTRY)
    assert got["ok"] is True
    assert got["mg"]["op"] == "minigame"
    assert got["mg"]["name"] == "密码锁"
    assert got["mg"]["line"] == 2


def test_js_validate_hit_passes():
    got = _js_call(SCRIPT, REGISTRY, "密码锁")
    assert got["val"] is None


def test_js_validate_miss_matches_python_word_for_word():
    js = _js_call(SCRIPT, REGISTRY, "不存在")
    py = validate("不存在", REGISTRY, 2)
    assert js["val"] == py, f"两端报错文案不一致\n  JS: {js['val']}\n  PY: {py}"


def test_js_validate_empty_registry_matches_python():
    js = _js_call(SCRIPT, None, "密码锁")
    py = validate("密码锁", None, 2)
    assert js["val"] == py, f"两端报错文案不一致\n  JS: {js['val']}\n  PY: {py}"


def test_js_accepts_extra_args():
    got = _js_call("@label start\n@minigame 密码锁 难度=2 时间=30\n@end\n", REGISTRY)
    assert got["ok"] is True
    assert got["mg"]["args"] == ["难度=2", "时间=30"]


# ---------- 4：清单文案 / 拒收名单守卫 ----------


def test_support_list_mentions_minigame_on_both_sides():
    py = _read("engine/parser.py")
    js = _read("engine/parser.js")
    assert "@minigame" in py, "Python 未知指令清单没加 @minigame"
    assert "@minigame" in js, "JS 未知指令清单没加 @minigame"


def test_minigame_not_in_unsupported_list():
    js = _read("engine/parser.js")
    assert 'var UNSUPPORTED_DIRECTIVES = ["include"]' in js
    assert '"minigame"' not in js.split("UNSUPPORTED_DIRECTIVES")[1].split(";")[0]


def test_editor_pro_label_map_has_minigame():
    js = _read("editor/editor_pro.js")
    assert 'minigame: "小游戏"' in js, "卡片视图指令中文名映射缺 @minigame"
