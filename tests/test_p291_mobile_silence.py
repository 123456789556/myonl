# -*- coding: utf-8 -*-
"""P291 契约：手机上写不进去的两条（@plug / @include）不许静默。

用户口径：这两条要分开看，别用一句「暂不支持」糊过去。前者写不进去也演不了，
后者写不进去但成品能演（电脑端打包时已内联展开）。真正要闭的是两处静默：

1. **写的时候**——以前体检把 @plug / @include 当合法指令，写到剧本里一声不响，
   只有点「出成品」时才被解析器退回。现在体检在手机端把这两条按 error 列出，带行号。
2. **演的时候**——电脑端做的成品带 @plug 节点，手机播放器 `default: break` 直接吞掉，
   玩家跑到那一处什么都不发生、以为是卡死。现在亮一次提示，说清是哪种缺失。

守护方式：
- 体检两条规则用 node 直跑 `editor/editor_lint.js`（纯函数，喂文本回 issues），
  同一份文本在 `mobile=true` / `mobile=false` 下各跑一次，证明规则**只**在手机端开；
- 播放器侧断言 `case "plug"` 真的存在、在 `default:` 之前、且只提示一次（有一次性开关）；
- 文档表格断言 `@anim` 已不在「不能做」表里（以前放错表，属自相矛盾）。
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parent.parent
LINT = ROOT / "editor" / "editor_lint.js"
PLAYER = ROOT / "web" / "myonl-player.js"
I18N = ROOT / "editor" / "i18n.js"
FIND = ROOT / "editor" / "editor_find.js"
DOC = ROOT / "docs" / "mobile" / "手机端编游戏.md"

SCRIPT = "\n".join([
    "@character 林晚",
    "@label 开场",
    "@plug:shake 1.0",
    "[林晚] 你好。",
    "@include 章节/第一章.gal",
    "",
])


def _lint(text: str, mobile: bool) -> list:
    """node 直跑纯函数体检：回 issues 列表（不碰 DOM、不读库）。"""
    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过体检规则实跑")
    code = (
        "const fs=require('fs');"
        "const win={};"
        "(new Function('window', fs.readFileSync(process.argv[1],'utf8')))(win);"
        "const r=win.MYONLLint.run(JSON.parse(process.argv[2]),{mobile:JSON.parse(process.argv[3])});"
        "console.log(JSON.stringify(r.issues));"
    )
    out = subprocess.run(
        ["node", "-e", code, str(LINT), json.dumps(text, ensure_ascii=False),
         json.dumps(mobile)],
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=True,
    )
    return json.loads(out.stdout)


def test_plug_and_include_flagged_only_on_mobile():
    mob = _lint(SCRIPT, True)
    got = {(i["code"], i["line"], i["level"]) for i in mob}
    # 第 3 行 @plug 是提醒（JS 注册表可能没有这个效果）、第 5 行 @include 仍是错误
    assert ("plug-mobile", 3, "warn") in got
    assert ("include-mobile", 5, "error") in got
    # 桌面端两条都合法：一条都不许报，否则桌面用户会被满屏假错误
    assert not [i for i in _lint(SCRIPT, False) if i["code"].endswith("-mobile")]


def test_mobile_rules_do_not_fire_on_playable_commands():
    """@anim 手机端能写能演，绝不能被这两条规则误伤。"""
    text = "@character 林晚\n[林晚] 你好。\n@anim 林晚 alpha=1~0.2 1\n"
    issues = _lint(text, True)
    assert [i for i in issues if i["code"].endswith("-mobile")] == []


def test_i18n_has_both_messages():
    src = I18N.read_text(encoding="utf-8")
    for code in ("lint.plug-mobile", "lint.include-mobile"):
        assert '"' + code + '"' in src, code
    # 单行不许是空壳：中文说明必须真的说清「写不进去」这件事
    assert "删掉" in src


def test_find_passes_mobile_flag():
    src = FIND.read_text(encoding="utf-8")
    assert "o.mobile = isMobile();" in src


def test_player_notice_plug_once_before_default():
    src = PLAYER.read_text(encoding="utf-8")
    assert 'case "plug":' in src
    # 必须排在 applyEvent 的 default 之前（否则又落回静默吞掉）
    body = src.split("function applyEvent(ev)", 1)[1]
    body = body.split("\n  function next()", 1)[0]
    assert body.index('case "plug":') < body.index("default:")
    assert "state.plugNoticed" in body            # 一次性开关\n    assert "MYONLPlugins" in body                 # P325：先查 JS 注册表
    assert "没有实现，已跳过" in body              # 说清缺失，不留白
    assert 'notice(' in body                       # 真的看得见，不是 console


def test_doc_anim_not_in_cannot_do_table():
    doc = DOC.read_text(encoding="utf-8")
    sec = doc.split("## 不能做", 1)[1].split("## 视频在手机上的两种走法", 1)[0]
    # @anim 两端都能写能演，放在「不能做」表里是自相矛盾
    assert not [ln for ln in sec.splitlines() if ln.startswith("| `@anim`")]
    assert "不再静默跳过" in sec
    assert "@plug" in sec and "@include" in sec


def test_anim_easing_parity_with_desktop():
    """文档写「22 条缓动曲线两端一致」——这句话得有实测兜着，不能只当注释抄。

    做法：把播放器里那段纯数学 `var EASE = (function(){…})();` 原文抠出来，node 里求值；
    同一批 t 上跟 `engine/timeline.py` 的 `EASINGS` 逐条比数值。名字集合与数值都得对上。
    """
    from engine.timeline import EASINGS

    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过缓动对拍")
    src = PLAYER.read_text(encoding="utf-8")
    start = src.index("var EASE = ")
    end = src.index("})();", start) + len("})();")
    expr = src[start:end] + "\nreturn EASE;"
    ts = [i / 20.0 for i in range(21)]
    code = (
        "const E=new Function(JSON.parse(process.argv[1]))();"
        "const ts=JSON.parse(process.argv[2]);"
        "const out={};for(const k of Object.keys(E))out[k]=ts.map(t=>E[k](t));"
        "console.log(JSON.stringify(out));"
    )
    out = subprocess.run(
        ["node", "-e", code, json.dumps(expr), json.dumps(ts)],
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=True,
    )
    js = json.loads(out.stdout)
    assert sorted(js) == sorted(EASINGS), "两端缓动名集合不一致"
    bad = []
    for name, fn in EASINGS.items():
        for t, v in zip(ts, js[name]):
            pv = float(fn(t))
            if abs(pv - float(v)) > 1e-9:
                bad.append((name, t, pv, v))
    assert not bad, "同一条缓动曲线两端算出来的数不同：%s" % (bad[:6],)
