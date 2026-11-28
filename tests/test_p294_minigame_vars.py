# -*- coding: utf-8 -*-
"""P294 契约：@minigame 结果写回变量 + 单文件成品里小游戏真能跑。

P290 的沙箱有个硬伤：单文件成品 / 编辑器试玩里没有旁边的 `minigames/` 目录，
iframe 的 `src` 是相对路径，一演就是 404 —— 也就是「最小沙箱」在**唯一能发出去
的形态**里从来没跑起来过。本轮做两件事：

1. 打包器把入口 html 进包（网页包拷文件、单文件内联成 config.minigames[名].html），
   播放器有内联 html 就挂 `srcdoc`，不再去 src 找不存在的文件；
2. 完成信号可带 `{vars:{...}}`，按白名单写回作品变量：只能写剧本里已经 `@set`
   过、当前是数字的变量；值必须有限且在 ±1e9 内；一次最多 32 个。

守护路径：
1. 白名单本身：未定义 / 非数字 / 布尔 / NaN / 超限 / `__proto__` 一律不收；
2. 真的能改分支：`@set 分数 = 0` → `@minigame` → `@if 分数 >= 3` 跳「好结局」，
   回传 5 就走好结局，不回传就停在原分支；
3. 打包器：网页包把 html 拷进 out 并保留相对 entry；单文件把 html 内联、entry 清空；
   超 256 KB 或合计超 2 MB 的入口**不内联**，把原因写进 unsupported（不假装成功）；
4. 播放器代码：有 html 走 `srcdoc`、message 只认本 iframe、done 带 vars、写完有日志；
5. 文档：engine_spec 不再写「成品不演沙箱」，P289 说明里补 P294 的协议与边界。
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from engine.parser import parse_text

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]

REGISTRY = {"minigames": {"密码锁": {"entry": "minigames/lock.html", "title": "密码锁"}}}

SCRIPT = """@label start
@set 分数 = 0
@minigame 密码锁
@if 分数 >= 3:
  @jump 好结局
@ 没赢。
@end
@label 好结局
@ 你赢了。
@end
"""

MG_HTML = """<!DOCTYPE html><html><body><button id="gh-start"
 onclick="parent.postMessage({type:'myonl-minigame-done',vars:{分数:5}},'*')">交答案</button>
</body></html>"""


def _run(script: str, done_vars):
    """node 直跑内核：走到 @minigame → done(带变量) → 写回 → 继续到第一句/结束。"""
    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过 JS 内核实跑")
    instrs = parse_text(script)
    pack = {"ins": instrs, "config": {"minigames": REGISTRY["minigames"]}}
    code = (
        "const C=require('./web/myonl-core.js');"
        "const pack=JSON.parse(process.argv[1]);"
        "const varsArg=process.argv[2];"
        "const vm=C.createVM(pack);"
        "let ev=null, guard=0;"
        "while(guard++<80){ev=vm.next();if(!ev)break;if(ev.type==='minigame')break;}"
        "if(!ev||ev.type!=='minigame'){process.stdout.write(JSON.stringify({stop:'no-minigame'}));process.exit(0);}"
        "const s=C.createMinigameSession(ev);"
        "s.start(); s.done(varsArg==='null'?undefined:JSON.parse(varsArg));"
        "const w=vm.applyMinigameVars(s.resultVars); vm.applyMinigameRecord(s);"
        "let after=null; guard=0;"
        "while(guard++<80){ev=vm.next();if(!ev)break;"
        " after={type:ev.type||'',text:ev.text||''};"
        " if(ev.type==='say'||ev.type==='end'||ev.type==='choice') break;}"
        "process.stdout.write(JSON.stringify({session:{state:s.state,record:s.record,"
        " resultVars:s.resultVars}, applied:w.applied, rejected:w.rejected, after:after,"
        " vars:vm.state.vars}));"
    )
    out = subprocess.run(
        ["node", "-e", code, json.dumps(pack, ensure_ascii=False),
         "null" if done_vars is None else json.dumps(done_vars, ensure_ascii=False)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _pure(raw, vars_obj):
    """白名单纯函数单独跑一遍（不经 VM）。"""
    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过 JS 内核实跑")
    code = ("const C=require('./web/myonl-core.js');"
            "const [raw,v]=JSON.parse(process.argv[1]);"
            "const r=C.applyVarsFromMinigame(v,raw);"
            "process.stdout.write(JSON.stringify({r:r,vars:v}));")
    out = subprocess.run(["node", "-e", code, json.dumps([raw, vars_obj], ensure_ascii=False)],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _pure_nan(raw_json: str):
    """NaN 走不了 JSON（JSON.parse 不认 NaN 字面量），单独喂 JS 字面量。"""
    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过 JS 内核实跑")
    code = ("const C=require('./web/myonl-core.js');"
            "const r=C.applyVarsFromMinigame(" + raw_json + ");"
            "process.stdout.write(JSON.stringify({r:r}));")
    out = subprocess.run(["node", "-e", code], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


# ---------- 1：回传数字 → 变量真的改，后续 @if 吃到 ----------


def test_done_vars_change_branch():
    r = _run(SCRIPT, {"分数": 5})
    assert r["session"]["state"] == "done"
    assert r["session"]["record"] == {"kind": "played"}
    assert r["applied"] == [{"key": "分数", "value": 5}]
    assert r["rejected"] == []
    assert r["vars"]["分数"] == 5
    # 走到好结局，不是「没赢」
    assert r["after"]["text"] == "你赢了。"


def test_no_vars_keeps_original_branch():
    r = _run(SCRIPT, None)
    assert r["applied"] == []
    assert r["vars"]["分数"] == 0
    assert r["after"]["text"] != "你赢了。"


# ---------- 2：白名单只收「已声明 + 数字」 ----------


def test_whitelist_rejects_unknown_and_non_numeric():
    # P302 起字符串变量也收，但只收字符串：这里给「名字」塞数字，必须拒
    r = _pure({"分数": 7, "新变量": 1, "名字": 123, "分数2": True},
              {"分数": 0, "名字": "阿"})
    keys = [x["key"] for x in r["r"]["applied"]]
    assert keys == ["分数"], "只该写已声明且类型对得上的变量"
    why = {x["key"]: x["why"] for x in r["r"]["rejected"]}
    assert "剧本里没有这个变量" in why["新变量"]
    assert "字符串，只收字符串" in why["名字"]
    assert "剧本里没有这个变量" in why["分数2"]
    assert r["vars"]["分数"] == 7


def test_whitelist_rejects_proto_and_bad_values():
    r = _pure({"__proto__": {"a": 1}, "上限": 10000000000, "正常": 3},
              {"上限": 0, "正常": 0})
    why = {x["key"]: x["why"] for x in r["r"]["rejected"]}
    assert "变量名不合法" in why["__proto__"]
    assert "值必须是" in why["上限"], "1e9 以上要拒"
    assert [x["key"] for x in r["r"]["applied"]] == ["正常"]


def test_whitelist_rejects_nan_and_infinity():
    r = _pure_nan("{分数:0, 上限:0, 正常:0}, {分数:NaN, 上限:Infinity, 正常:4}")
    why = {x["key"]: x["why"] for x in r["r"]["rejected"]}
    assert "值必须是" in why["分数"]
    assert "值必须是" in why["上限"]
    assert [x["key"] for x in r["r"]["applied"]] == ["正常"]


def test_whitelist_caps_32_keys():
    vars_obj = {f"v{i}": 0 for i in range(40)}
    raw = {f"v{i}": i for i in range(40)}
    r = _pure(raw, vars_obj)
    assert len(r["r"]["applied"]) == 32
    assert len(r["r"]["rejected"]) == 8
    assert "一次最多写 32 个变量" in r["r"]["rejected"][0]["why"]


# ---------- 3：打包器 —— 网页包拷文件 / 单文件内联 ----------


def _make_project(tmp_path: Path, html: str = MG_HTML, entry: str = "minigames/lock.html"):
    proj = tmp_path / "proj"
    (proj / "minigames").mkdir(parents=True, exist_ok=True)
    (proj / "script.gal").write_text("@set 分数 = 0\n@minigame 密码锁\n@ 完。\n@end\n",
                                     encoding="utf-8")
    (proj / "config.json").write_text(
        json.dumps({"window_title": "小游戏测试",
                    "minigames": {"密码锁": {"entry": entry, "title": "密码锁"}}},
                   ensure_ascii=False), encoding="utf-8")
    (proj / entry).write_text(html, encoding="utf-8")
    return proj


def test_web_pack_copies_minigame_file_and_keeps_entry(tmp_path):
    from engine import webpack

    proj = _make_project(tmp_path)
    out = tmp_path / "web"
    webpack.build_web(str(proj), str(out), title="小游戏测试")
    pack = json.loads((out / "pack.json").read_text(encoding="utf-8"))
    mg = pack["config"]["minigames"]["密码锁"]
    assert mg["entry"] == "minigames/lock.html" and mg["title"] == "密码锁"
    assert (out / "minigames" / "lock.html").read_text(encoding="utf-8") == MG_HTML


def test_web_pack_drops_entry_when_file_missing(tmp_path):
    from engine import webpack

    proj = tmp_path / "proj"
    (proj / "minigames").mkdir(parents=True)
    (proj / "script.gal").write_text("@minigame 密码锁\n@end\n", encoding="utf-8")
    (proj / "config.json").write_text(
        json.dumps({"minigames": {"密码锁": {"entry": "minigames/lock.html"}}}),
        encoding="utf-8")
    out = tmp_path / "web"
    stat = webpack.build_web(str(proj), str(out), title="缺文件")
    pack = json.loads((out / "pack.json").read_text(encoding="utf-8"))
    assert "minigames" not in pack["config"], "缺入口文件的条目不能留在注册表里假装能跑"
    assert any("密码锁" in m for m in stat["missing"])


def test_single_pack_inlines_minigame_html(tmp_path):
    from engine import webpack

    proj = _make_project(tmp_path)
    out = tmp_path / "one.html"
    webpack.build_single(str(proj), str(out), title="小游戏测试")
    html = out.read_text(encoding="utf-8")
    assert "gh-start" in html, "内联的入口 html 得整段进包"
    assert '"entry":""' in html, "单文件里 entry 必须清空，不能留一个必然 404 的相对路径"


def test_single_pack_refuses_oversize_entry(tmp_path):
    from engine import webpack

    proj = _make_project(tmp_path, html="<!--" + "x" * (300 * 1024) + "-->")
    out = tmp_path / "one.html"
    webpack.build_single(str(proj), str(out), title="超限")
    html = out.read_text(encoding="utf-8")
    assert "超过单文件内联上限" in html, "超限必须如实写进 unsupported，不假装内联成功"
    assert '"entry":""' in html


# ---------- 3.1：P295 外部调用（http(s) 外链） ----------


def _make_remote_project(tmp_path: Path, url: str = "https://example.com/mg.html"):
    proj = tmp_path / "proj"
    proj.mkdir(parents=True)
    (proj / "script.gal").write_text("@minigame 远端的锁\n@end\n", encoding="utf-8")
    (proj / "config.json").write_text(
        json.dumps({"minigames": {"远端的锁": {"entry": url, "title": "远端的锁"}}},
                   ensure_ascii=False), encoding="utf-8")
    return proj


def test_remote_entry_survives_web_pack(tmp_path):
    from engine import webpack

    proj = _make_remote_project(tmp_path)
    out = tmp_path / "web"
    webpack.build_web(str(proj), str(out), title="外链")
    pack = json.loads((out / "pack.json").read_text(encoding="utf-8"))
    mg = pack["config"]["minigames"]["远端的锁"]
    assert mg["entry"] == "https://example.com/mg.html"
    assert mg.get("remote") is True, "外链要标记，打包器才知道别去拷文件"
    assert not (out / "minigames").exists(), "外链不该在包里造一个空目录"


def test_bare_string_entry_is_enough(tmp_path):
    """只写一个入口串也能注册：config 里 {"密码锁": "https://…"} 就够，不用建对象。"""
    from engine import webpack

    proj = tmp_path / "proj"
    proj.mkdir(parents=True)
    (proj / "script.gal").write_text("@minigame 密码锁\n@end\n", encoding="utf-8")
    (proj / "config.json").write_text(
        json.dumps({"minigames": {"密码锁": "https://example.com/lock.html"}},
                   ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "web"
    webpack.build_web(str(proj), str(out), title="省事写法")
    pack = json.loads((out / "pack.json").read_text(encoding="utf-8"))
    mg = pack["config"]["minigames"]["密码锁"]
    assert mg["entry"] == "https://example.com/lock.html"
    assert mg["title"] == "密码锁", "标题缺省用 @minigame 的名字"
    assert mg.get("remote") is True


def test_remote_entry_not_inlined_in_single(tmp_path):
    from engine import webpack

    proj = _make_remote_project(tmp_path)
    out = tmp_path / "one.html"
    webpack.build_single(str(proj), str(out), title="外链")
    html = out.read_text(encoding="utf-8")
    assert "https://example.com/mg.html" in html, "外链原样留在包里，别被清成空"
    assert "必须联网" in html, "外链的代价要如实写进 unsupported"


def test_safe_entry_rejects_paths_that_escape(tmp_path):
    from engine import webpack

    for bad in ("../evil.html", "/abs.html", "notes.txt", "https://"):
        assert webpack._safe_minigame_entry(bad) == "", f"{bad} 不该被当成合法入口"
    assert webpack._safe_minigame_entry("minigames/lock.html") == "minigames/lock.html"
    assert webpack._safe_minigame_entry("http://127.0.0.1:8080/mg.html") \
        == "http://127.0.0.1:8080/mg.html"


# ---------- 4：播放器接线 ----------


def test_session_carries_inline_html():
    """卡事件里的 html 必须落到会话上，否则播放器 mgStart 读不到 s.html，又退回 src 找死。"""
    if not shutil.which("node"):
        pytest.skip("本机没有 node，跳过 JS 内核实跑")
    instrs = parse_text("@minigame 密码锁\n@end\n")
    pack = {"ins": instrs,
            "config": {"minigames": {"密码锁": {"entry": "", "title": "密码锁",
                                                "html": MG_HTML}}}}
    code = ("const C=require('./web/myonl-core.js');"
            "const p=JSON.parse(process.argv[1]);const vm=C.createVM(p);"
            "const ev=vm.next();const s=C.createMinigameSession(ev);"
            "process.stdout.write(JSON.stringify({evHtml:ev.html,sHtml:s.html,sEntry:s.entry}));")
    out = subprocess.run(["node", "-e", code, json.dumps(pack, ensure_ascii=False)],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout)
    assert r["evHtml"] == MG_HTML
    assert r["sHtml"] == MG_HTML and r["sEntry"] == ""


def test_player_uses_srcdoc_and_applies_vars():
    src = (ROOT / "web" / "myonl-player.js").read_text(encoding="utf-8")
    assert 'setAttribute("srcdoc", s.html)' in src
    assert "else mgFrame.src = s.entry" in src, "外链 / 网页包必须还能走 src"
    assert "mgDone(d.vars)" in src, "完成信号里的变量必须往上传"
    assert "vm.applyMinigameVars(s.resultVars)" in src
    # source 校验不许被顺手删掉（顺手删了就等于任何 iframe 都能改作品变量）
    assert "e.source !== mgFrame.contentWindow" in src
    # P295 外壳：顶栏标题 + 文字「退出」，不许再回到「白色 iframe + 下方灰胶囊跳过」
    assert "小游戏 · " in src and '"退出"' in src
    assert "mgSkipBtn" not in src, "灰胶囊跳过已撤，别留死代码"
    assert "mgBody" in src, "外壳要有 iframe 容器"
    # P296：系统自己画的外壳色要收在 SYS 常量里（中性灰阶），别再散着写亮蓝
    assert 'const SYS = {bg: "#1e1e1e"' in src, "系统外壳色板要收成一个常量"
    assert '"flex-direction:column;background:" + SYS.bg' in src, "外壳底色走 SYS.bg"
    assert "#4f8cff" not in src, "亮蓝 #4f8cff 已全仓退役，不许回流"
    assert "79,140,255" not in src, "旧亮蓝的 rgba 写法同样不许回流"
    # 结果反馈必须画在画布上：notice() 只在设置面板里显示，正文里玩家看不见
    assert "state.mgToast" in src and "drawMgToast()" in src
    assert "function drawMgToast" in src


# ---------- 5：文档口径 ----------


def test_spec_no_longer_says_sandbox_not_played():
    spec = (ROOT / "docs" / "engine_spec.md").read_text(encoding="utf-8")
    assert "成品不演沙箱" not in spec, "这句从 P290 起就不成立了"
    assert "srcdoc" in spec, "单文件怎么挂小游戏得写清楚"
    assert "变量回传" in spec


def test_p289_doc_mentions_p294_boundaries():
    doc = (ROOT / "docs" / "P289-小游戏插件-说明.md").read_text(encoding="utf-8")
    assert "P294" in doc
    assert "只写已声明" in doc or "已经 @set" in doc
    assert "多参数" in doc, "仍没做的项要留着，别让人以为全通了"
