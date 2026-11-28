# -*- coding: utf-8 -*-
"""P303 契约：@minigame 结果能写回字符串变量（P302 落地的行为，测试单列）。

原本白名单只收数字，作者想让小游戏回传「名字 / 结局代号 / 难度词」一律被拒，
只能拿数字凑。现在规则改成「**按变量当前类型收**」：

- 当前是数字 → 只收数字（布尔/字符串一律拒，`@if 分数 > 3` 不会被悄悄变成字符串比较）；
- 当前是字符串 → 只收字符串，≤64 个字符，不许带控制字符；
- 类型对不上 / 未声明 / `__proto__` / 超上限，照旧拒，并把原因写出来。

守护路径：纯函数四类边界 + 读档快照也带字符串 + 播放器结果提示区分数字/字符串。
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]


def _node(expr: str, arg) -> dict:
    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过 JS 内核实跑")
    code = ("const C=require('./web/myonl-core.js');"
            "const [raw,v]=JSON.parse(process.argv[1]);"
            "process.stdout.write(JSON.stringify(" + expr + "));")
    out = subprocess.run(["node", "-e", code, json.dumps(arg, ensure_ascii=False)],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _apply(raw, vars_obj):
    return _node("(()=>{const r=C.applyVarsFromMinigame(v,raw);"
                 "return {r:r,vars:v};})()", [raw, vars_obj])


def _init(vars_obj):
    return _node("(()=>{const o=C.minigameInitVars(v);return {out:o};})()", [None, vars_obj])


# ---------- 1：类型对得上才收 ----------


def test_string_var_accepts_string():
    r = _apply({"名字": "阿明"}, {"名字": "阿", "分数": 0})
    assert r["r"]["applied"] == [{"key": "名字", "value": "阿明"}]
    assert r["vars"]["名字"] == "阿明"
    assert r["vars"]["分数"] == 0, "没点名别的变量不许动"


def test_number_var_rejects_string():
    r = _apply({"分数": "5"}, {"分数": 0})
    assert r["r"]["applied"] == []
    assert "只收数字" in r["r"]["rejected"][0]["why"]


def test_string_var_rejects_number():
    r = _apply({"名字": 5}, {"名字": "阿"})
    assert r["r"]["applied"] == []
    assert "只收字符串" in r["r"]["rejected"][0]["why"]


def test_string_length_and_control_chars():
    r = _apply({"名字": "字" * 65, "结局": "好\u0001"}, {"名字": "阿", "结局": ""})
    why = {x["key"]: x["why"] for x in r["r"]["rejected"]}
    assert "最长 64" in why["名字"]
    assert "控制字符" in why["结局"]
    assert r["r"]["applied"] == []


# ---------- 2：读档快照也带字符串 ----------


def test_init_snapshot_includes_strings():
    r = _init({"名字": "阿明", "分数": 3, "列表": [1, 2], "超长": "x" * 80})
    out = r["out"]
    assert out["名字"] == "阿明"
    assert out["分数"] == 3
    assert "列表" not in out, "数组/对象不发"
    assert "超长" not in out, "超过 64 字不发"


# ---------- 3：播放器提示区分数字与字符串 ----------


def test_player_toast_formats_strings_without_sign():
    src = (ROOT / "web" / "myonl-player.js").read_text(encoding="utf-8")
    assert "fmtVar" in src and 'x.key + " = " + x.value' in src
    assert 'x.key + " " + (x.value >= 0 ? "+"' in src, "数字仍要带正负号"
