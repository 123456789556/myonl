# -*- coding: utf-8 -*-
"""P357：双内核随机对拍 + 关键语义回归。

背景：32 条手写样例只比 op 序列，漏掉了字段、默认值、插值、条件选项和表达式。
这里守住两条：
1. tools/dual_kernel_fuzz.py 用固定种子生成组合剧本，IR 逐字段 + Runtime/VM 事件轨迹 + 终态
   全部一致；以后改一端解析器或执行器，这条会直接红。
2. 对已经抓到的真实缺口留小样例：video 字段名、${} 插值、@set 表达式、选项条件、
   全不可选自动推进、@chapter 默认时长。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "dual_kernel_fuzz.py"


def _run_fuzz(count: int, seed: int):
    if not shutil.which("node"):
        pytest.skip("没装 node，跳过双内核对拍")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run([sys.executable, str(TOOL), "--count", str(count), "--seed", str(seed)],
                       capture_output=True, text=True, encoding="utf-8",
                       cwd=str(ROOT), timeout=180, env=env)
    return p


def test_p357_随机组合剧本双内核零差异():
    p = _run_fuzz(100, 1)
    out = (p.stdout or "") + (p.stderr or "")
    assert p.returncode == 0, f"双内核对拍退出码非 0：\n{out[-1800:]}"
    assert "IR 差异 0 份" in out, f"IR 还有差异：\n{out[-1800:]}"
    assert "轨迹/终态差异 0 份" in out, f"轨迹/终态还有差异：\n{out[-1800:]}"


def test_p357_关键跨端语义回归():
    if not shutil.which("node"):
        pytest.skip("没装 node，跳过 JS 行为回归")
    node = shutil.which("node")
    script = r"""
const P = require(process.argv[1]);
const C = require(process.argv[2]);
const out = {};

function parse(src) {
  const r = P.parseText(src);
  if (!r.ok) throw new Error("parse: " + JSON.stringify(r.error));
  return r.instructions;
}
function vmOf(src) {
  return C.createVM({ins: parse(src), characters: [], config: {}});
}

// 1) @video 的 IR 字段名与 Python 对齐：movie_file，不是公共 file
const v = parse("@video 片头 file fps=24 loop=0 mute\n@end\n");
out.video_movie_file = v[0].movie_file === true;

// 2) ${变量} 与旧 {变量} 都要插值；@set 表达式要真的算
const vmSay = vmOf('@set score = score + 1\n@set name = "雨"\n@set name = name + "声"\n' +
                   '@ 旁白 ${score}-${name}-{name}\n@end\n');
const say = vmSay.next();
out.say_text = say.text;
out.say_type = say.type;

// 3) 选项条件要算出 available；不可选项不能点
const vmChoice = vmOf('@set score = 0\n@choice:\n    > 留下: score >= 1 -> left\n' +
                      '    > 离开 -> right\n@label left\n@ 旁白 left\n@jump end\n' +
                      '@label right\n@ 旁白 right\n@jump end\n@label end\n@end\n');
let ev = vmChoice.next();
while (ev && ev.type !== "choice") ev = vmChoice.next();
out.choice_available = ev.options.map(o => o.available === true);

// 4) 全部不可选：按第一项自动推进，不能把玩家卡在选项中
const vmForced = vmOf('@set score = 0\n@choice:\n    > 留下: score >= 1 -> left\n' +
                      '    > 离开: score >= 2 -> right\n@label left\n@ 旁白 left\n@jump end\n' +
                      '@label right\n@ 旁白 right\n@jump end\n@label end\n@end\n');
ev = vmForced.next();
while (ev && ev.type !== "choice") ev = vmForced.next();
out.forced_target = ev.forced || "";
ev = vmForced.next();
out.forced_say = ev && ev.text;

// 5) @chapter 默认时长与 Python runtime 一致
const vmChapter = vmOf("@chapter 第一章 夜\n@end\n");
out.chapter_secs = vmChapter.next().secs;

console.log(JSON.stringify(out));
"""
    p = subprocess.run([node, "-e", script, str(ROOT / "engine" / "parser.js"),
                        str(ROOT / "web" / "myonl-core.js")],
                       capture_output=True, text=True, encoding="utf-8",
                       cwd=str(ROOT), timeout=60)
    assert p.returncode == 0, (p.stdout or "") + (p.stderr or "")[-1500:]
    out = json.loads(p.stdout)
    assert out["video_movie_file"] is True
    assert out["say_type"] == "say"
    assert out["say_text"] == "1-雨声-雨声"
    assert out["choice_available"] == [False, True]
    assert out["forced_target"] == "left"
    assert out["forced_say"] == "left"
    assert abs(out["chapter_secs"] - 1.2) < 1e-9
