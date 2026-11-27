# -*- coding: utf-8 -*-
"""P290 契约：`@minigame` 最小运行时 + 最小沙箱。

P289 落地注册表 / 解析 / 报错；P290 先补最小运行时（停住 + 卡 + 继续 + 记录），
本轮再补**最小沙箱**：卡面两个动作「开始 / 跳过」；开始挂 sandbox iframe；
收到完成信号算玩完（记 played）；手动跳过 / 加载失败 / 超时回落都记 skipped，
两份清单不混。

守护路径（四条 + 一条 sandbox 钉死）：
1. 正常 done：postMessage 完成信号到达 → 继续；记录进 played，不进 skipped；
2. iframe 404 / error 加载失败 → 回落跳过，卡面文案含失败说明；
3. 超时 → 回落跳过，卡面文案含超时说明；
4. 手动跳过 → 直接继续，记 skipped；
5. sandbox 属性字符串必须是 `allow-scripts`，且**不含** `allow-same-origin`
   （最容易被人偷偷放开，这条必须钉死）。

纯函数口径：指令序列喂给 `web/myonl-core.js` 的 `createVM` + `createMinigameSession`
（无 DOM / 无浏览器 / 无定时器实跑），node 驱动；本机没有 node 时跳过 JS 实跑。

P294 起补了变量回传与单文件内联，见 `tests/test_p294_minigame_vars.py`；
本文件仍只守「停住 / 记录分流 / 回落文案 / sandbox 属性」这几条。
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from engine.parser import parse_text

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]

REGISTRY = {"minigames": {
    "密码锁": {"entry": "minigames/lock.html", "title": "密码锁"},
    "拼图": {"entry": "minigames/puzzle.html"},   # 没写 title：展示名回退名字本身
}}

SCRIPT = "@label start\n@[林晚] 门锁着。\n@minigame 密码锁\n@ 门开了。\n@end\n"
SCRIPT_MISSING = "@label start\n@minigame 不存在\n@ 门开了。\n@end\n"
SCRIPT_PLAIN = "@label start\n@[林晚] 普通一句。\n@ 再一句。\n@end\n"

# 与 core 常量逐字对齐（改文案必须两端一起改）
FAIL_TEXT = "小游戏加载失败，已跳过"
TIMEOUT_TEXT = "等待超时，已跳过"


def _run(script: str, registry: dict, action: str = "plain"):
    """node 直跑内核：喂指令序列 + 会话动作，回吐事件 / 会话结果 / 两份记录清单。"""
    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过 JS 内核实跑")
    instrs = parse_text(script)
    pack = {"ins": instrs,
            "config": {"minigames": (registry.get("minigames") if registry else {}) or {}}}
    code = (
        "const C=require('./web/myonl-core.js');"
        "const pack=JSON.parse(process.argv[1]);"
        "const action=process.argv[2]||'plain';"
        "const vm=C.createVM(pack);"
        "let ev, guard=0, evMg=null; const steps=[];"
        "while(guard++<50){ ev=vm.next(); if(!ev) break;"
        " steps.push({type:ev.type,name:ev.name||'',title:ev.title||'',label:ev.label||'',"
        "  registered:ev.registered,text:ev.text||'',entry:ev.entry||'',sandbox:ev.sandbox||''});"
        " if(ev.type==='minigame'){evMg=ev;break;}"
        " if(ev.type==='end') break; }"
        "let session=null, after=null;"
        "if(evMg){"
        " session=C.createMinigameSession(evMg);"
        " if(action==='done'){session.start();session.done();vm.applyMinigameRecord(session);}"
        " else if(action==='fail'){session.fail();vm.applyMinigameRecord(session);}"
        " else if(action==='timeout'){session.timeout();vm.applyMinigameRecord(session);}"
        " else if(action==='skip'){session.skip();vm.applyMinigameRecord(session);}"
        " guard=0;"
        " while(guard++<50){ev=vm.next();if(!ev)break;"
        "  after={type:ev.type||'',text:ev.text||'',name:ev.name||''};"
        "  if(ev.type==='say'||ev.type==='end'||ev.type==='choice') break; }"
        "}"
        "process.stdout.write(JSON.stringify({steps:steps,after:after,"
        " session:session?{state:session.state,reason:session.reason,note:session.note,"
        "  record:session.record}:null,"
        " skipped:vm.state.minigameSkipped||[],played:vm.state.minigamePlayed||[],"
        " sandbox:C.MINIGAME_SANDBOX,doneType:C.MINIGAME_DONE_TYPE,"
        " timeoutMs:C.MINIGAME_TIMEOUT_MS}));"
    )
    out = subprocess.run(
        ["node", "-e", code, json.dumps(pack, ensure_ascii=False), action],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _minigame_event(result: dict) -> dict:
    mg = [s for s in result["steps"] if s["type"] == "minigame"]
    assert len(mg) == 1, "演到 @minigame 必须停在该节点，只吐一条卡事件"
    return mg[0]


# ---------- 1：正常 done —— 记 played，不混进 skipped ----------


def test_done_path_records_played_not_skipped():
    r = _run(SCRIPT, REGISTRY, "done")
    ev = _minigame_event(r)
    assert ev["title"] == "密码锁"
    assert ev["registered"] is True
    assert ev["label"] == "小游戏：密码锁"

    assert r["session"]["state"] == "done"
    assert r["session"]["record"] == {"kind": "played"}
    # 玩完记 played；skipped 清单必须是空，不许混
    assert len(r["played"]) == 1
    assert r["played"][0]["kind"] == "played"
    assert r["played"][0]["name"] == "密码锁"
    assert r["played"][0]["line"] == 3
    assert r["skipped"] == []

    # 完成后走到下一句
    assert r["after"]["type"] == "say"
    assert r["after"]["text"] == "门开了。"


# ---------- 2：加载失败 —— 回落跳过 + 失败说明文案 ----------


def test_load_fail_falls_back_with_error_text():
    r = _run(SCRIPT, REGISTRY, "fail")
    _minigame_event(r)
    assert r["session"]["state"] == "failed"
    assert r["session"]["note"] == FAIL_TEXT
    assert FAIL_TEXT in r["session"]["note"]
    assert r["session"]["record"] == {"kind": "skipped", "reason": "error"}

    assert len(r["skipped"]) == 1
    rec = r["skipped"][0]
    assert rec["kind"] == "skipped"
    assert rec["reason"] == "error"
    assert rec["name"] == "密码锁"
    assert rec["registered"] is True
    assert r["played"] == []


# ---------- 3：超时 —— 回落跳过 + 超时说明文案 ----------


def test_timeout_falls_back_with_timeout_text():
    r = _run(SCRIPT, REGISTRY, "timeout")
    _minigame_event(r)
    assert r["session"]["state"] == "timeout"
    assert r["session"]["note"] == TIMEOUT_TEXT
    assert TIMEOUT_TEXT in r["session"]["note"]
    assert r["session"]["record"] == {"kind": "skipped", "reason": "timeout"}

    assert len(r["skipped"]) == 1
    assert r["skipped"][0]["reason"] == "timeout"
    assert r["played"] == []
    # 超时值写进内核常量，测试钉住 15s（别偷偷调短）
    assert r["timeoutMs"] == 15000


# ---------- 4：手动跳过 —— 直接继续 + 记 skipped ----------


def test_manual_skip_records_skipped():
    r = _run(SCRIPT, REGISTRY, "skip")
    _minigame_event(r)
    assert r["session"]["state"] == "skipped"
    assert r["session"]["reason"] == "manual"
    assert r["session"]["record"] == {"kind": "skipped", "reason": "manual"}

    assert len(r["skipped"]) == 1
    assert r["skipped"][0]["reason"] == "manual"
    assert r["played"] == []
    # 跳过也往下走一句
    assert r["after"]["type"] == "say"
    assert r["after"]["text"] == "门开了。"


# ---------- 5：sandbox 钉死：只给 allow-scripts，不给 allow-same-origin ----------


def test_sandbox_is_scripts_only():
    r = _run(SCRIPT, REGISTRY, "plain")
    ev = _minigame_event(r)
    assert r["sandbox"] == "allow-scripts"
    assert ev["sandbox"] == "allow-scripts"
    assert "allow-same-origin" not in r["sandbox"]
    assert "allow-same-origin" not in ev["sandbox"]
    # 除 allow-scripts 外不许夹带别的 allow
    assert r["sandbox"].split() == ["allow-scripts"]


# ---------- 回归：未注册 / 无 title 回退 / 普通剧本零变化 / AST ----------


def test_unregistered_card_says_so_no_throw():
    r = _run(SCRIPT_MISSING, REGISTRY, "skip")
    ev = _minigame_event(r)
    assert ev["registered"] is False
    assert ev["entry"] == ""
    assert "（未注册）" in ev["label"]
    assert ev["label"] == "小游戏：不存在（未注册）"
    assert r["session"]["state"] == "skipped"


def test_title_falls_back_to_name_when_registry_has_no_title():
    r = _run("@label start\n@minigame 拼图\n@end\n", REGISTRY, "done")
    ev = _minigame_event(r)
    assert ev["registered"] is True
    assert ev["title"] == "拼图"
    assert ev["label"] == "小游戏：拼图"


def test_plain_script_zero_change():
    r = _run(SCRIPT_PLAIN, REGISTRY)
    assert not [s for s in r["steps"] if s["type"] == "minigame"]
    assert r["skipped"] == []
    assert r["played"] == []
    say = [s for s in r["steps"] if s["type"] == "say"]
    assert len(say) == 2


def test_python_ast_minigame_fields():
    prog = parse_text(SCRIPT)
    mg = [i for i in prog if i["op"] == "minigame"]
    assert len(mg) == 1
    assert mg[0]["name"] == "密码锁"
    assert mg[0]["line"] == 3
