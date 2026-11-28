"""P298：小游戏注册表终于能在编辑器里改（以前只能手改 config.json）。

三层保证：
1. 纯函数层 —— 名字/入口的校验与增删（引擎、打包、播放器同一口径）；
2. 接口层 —— POST /api/minigames 落盘进 config.json，且不碰 ui/theme/orientation；
3. 接线层 —— 菜单里真有这一项、真有这个面板，别只做后端。
"""
from __future__ import annotations

import http.client
import json
import socket
import threading

import pytest

from engine import minigame as mg
from engine.editor import EditorApp, ThreadingHTTPServer

pytestmark = [pytest.mark.unit]   # 分层跑 -m unit 不能漏掉这一份；@integration 那几条另有同名标记

SCRIPT = "@character 林晚 #ffffff\n@label start\n@ 林晚 台词\n@minigame 密码锁\n"


# ---------- 1：纯函数 ----------

def test_add_entry_rejects_bad_names_and_entries():
    with pytest.raises(ValueError):
        mg.add_entry({}, "", "minigames/x.html")
    with pytest.raises(ValueError):
        mg.add_entry({}, "有 空格", "minigames/x.html")
    for bad in ("", "http://", "https:///x.html", "/abs/x.html", "../x.html",
                "minigames/x.css", "C/../../x.html"):
        with pytest.raises(ValueError, match="."):
            mg.add_entry({}, "锁", bad)


def test_add_and_drop_do_not_mutate_input():
    first = mg.add_entry({}, "密码锁", "minigames/lock.html")
    assert first == {"密码锁": {"entry": "minigames/lock.html", "title": "密码锁"}}
    second = mg.add_entry(first, "外部答题", "https://example.com/quiz.html", "答题")
    assert set(second) == {"密码锁", "外部答题"}
    assert first == {"密码锁": {"entry": "minigames/lock.html", "title": "密码锁"}}, "原表被改坏了"
    dropped = mg.drop_entry(second, "密码锁")
    assert set(dropped) == {"外部答题"}
    assert set(second) == {"密码锁", "外部答题"}
    assert mg.drop_entry({"a": {"entry": "a.html"}}, "不存在") == {"a": {"entry": "a.html"}}


def test_entries_marks_remote_and_falls_back_title():
    rows = mg.entries({"锁": {"entry": "https://e.com/q.html"}, "本地": "minigames/b.html"})
    by = {r["name"]: r for r in rows}
    assert by["锁"]["remote"] is True and by["锁"]["title"] == "锁"
    assert by["本地"]["remote"] is False and by["本地"]["entry"] == "minigames/b.html"
    assert mg.entries(None) == []


# ---------- 2：接口 ----------

def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture()
def server(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "script.gal").write_text(SCRIPT, encoding="utf-8")
    (tmp_path / "config.json").write_text(json.dumps({
        "theme": {"primary": "#0e639c"},
        "orientation": "portrait",
        "ui": {"panel": {"radius": 10}},
    }, ensure_ascii=False), encoding="utf-8")
    port = _free_port()
    app = EditorApp(str(tmp_path))
    srv = ThreadingHTTPServer(("127.0.0.1", port), app.make_handler())
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield port, tmp_path
    srv.shutdown()
    srv.server_close()


def _call(port, method, path, payload=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    conn.request(method, path, body, {"Content-Type": "application/json"} if body else {})
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8")
    conn.close()
    return resp.status, json.loads(raw or "{}")


@pytest.mark.integration
def test_add_then_remove_round_trip_keeps_other_config(server):
    port, root = server
    status, body = _call(port, "GET", "/api/minigames")
    assert status == 200 and body["ok"] and body["list"] == []

    status, body = _call(port, "POST", "/api/minigames",
                         {"action": "add", "name": "密码锁", "entry": "minigames/lock.html"})
    assert status == 200 and body["ok"], body
    assert body["list"][0]["name"] == "密码锁" and body["list"][0]["remote"] is False

    status, body = _call(port, "POST", "/api/minigames",
                         {"action": "add", "name": "外部答题", "entry": "https://e.com/q.html"})
    assert status == 200 and len(body["list"]) == 2 and body["list"][1]["remote"] is True

    cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))
    assert cfg["minigames"]["密码锁"]["entry"] == "minigames/lock.html"
    assert cfg["theme"]["primary"] == "#0e639c", "只该动 minigames，别的键不许丢"
    assert cfg["orientation"] == "portrait" and cfg["ui"]["panel"]["radius"] == 10

    status, body = _call(port, "POST", "/api/minigames", {"action": "remove", "name": "密码锁"})
    assert status == 200 and [r["name"] for r in body["list"]] == ["外部答题"]

    # 删干净后这个键整个消失，不留一个空壳
    _call(port, "POST", "/api/minigames", {"action": "remove", "name": "外部答题"})
    assert "minigames" not in json.loads((root / "config.json").read_text(encoding="utf-8"))


@pytest.mark.integration
def test_bad_entry_is_rejected_with_readable_reason(server):
    port, root = server
    for bad in ("http://", "../x.html", "minigames/x.css"):
        status, body = _call(port, "POST", "/api/minigames",
                             {"action": "add", "name": "锁", "entry": bad})
        assert status == 400 and not body["ok"]
        assert body["message"].strip(), "报错不能是空话"
        assert body["message"] in ("外链要写到主机名（…://example.com/quiz.html）",
                                    "不能往上跳目录（不能出现 ..）",
                                    "文件入口要以 .html 结尾；整个文件夹用 minigames/名字/ 这种写法"), body["message"]
    assert "minigames" not in json.loads((root / "config.json").read_text(encoding="utf-8"))


@pytest.mark.integration
def test_missing_file_is_registered_but_flagged(server):
    """注册一条指向不存在文件的入口：允许，但要当场说明「玩的时候会跳过」。
    不提醒的话，人得到试玩那一遍才发现，还以为是引擎坏了。"""
    port, root = server
    status, body = _call(port, "POST", "/api/minigames",
                         {"action": "add", "name": "密码锁", "entry": "minigames/lock.html"})
    assert status == 200 and body["ok"]
    assert "文件还没放" in (body.get("warning") or ""), body
    assert "minigames/lock.html" in body["warning"]

    (root / "minigames").mkdir()
    (root / "minigames" / "lock.html").write_text("<p>ok</p>", encoding="utf-8")
    status, body = _call(port, "POST", "/api/minigames",
                         {"action": "add", "name": "锁2", "entry": "minigames/lock.html"})
    assert status == 200 and "warning" not in body, "文件在了就不该再吓人"

    # 外链永远没有这个问题
    status, body = _call(port, "POST", "/api/minigames",
                         {"action": "add", "name": "外部", "entry": "https://e.com/q.html"})
    assert status == 200 and "warning" not in body


@pytest.mark.integration
def test_title_is_saved_and_falls_back_to_name(server):
    """标题是卡面上给人看的字，不是变量名。填了就存，不填就用名字。"""
    port, root = server
    status, body = _call(port, "POST", "/api/minigames",
                         {"action": "add", "name": "锁", "entry": "minigames/lock.html", "title": "门锁"})
    assert status == 200, body
    assert body["list"][0]["title"] == "门锁"
    cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))
    assert cfg["minigames"]["锁"]["title"] == "门锁"

    _call(port, "POST", "/api/minigames", {"action": "add", "name": "锁2", "entry": "minigames/a.html"})
    assert [r["title"] for r in _call(port, "GET", "/api/minigames")[1]["list"] if r["name"] == "锁2"] == ["锁2"]


# ---------- 3：接线 ----------

def test_menu_and_panel_are_wired():
    src = (__import__("pathlib").Path(__file__).resolve().parents[1]
           / "editor" / "editor_shell.js").read_text(encoding="utf-8")
    assert "更多…（进阶）" in src, "一级菜单只留「更多…」，小游戏收在二级里"
    assert "小游戏（剧本里嵌 HTML5）" in src
    assert "function openMinigameDialog" in src
    assert 'fetch("/api/minigames"' in src and 'method: "POST"' in src
    assert 'action: "remove"' in src and 'action: "add"' in src
    assert "mgRegMask" in src and "mgRegEntry" in src
    assert "mgRegTitle" in src, "标题可以不填，但输入框得在（不然名字就只能当标题）"


def test_menu_item_is_one_level_deeper():
    """P302：用户要求「小游戏藏深一点」。手机壳把整个菜单栏收成了一颗「菜单」，
    点的就是 file 那一组，所以「更多…」必须在 file 里；小游戏本体挪到 fileMore，
    一级菜单不许再出现「小游戏」三个字。"""
    src = (__import__("pathlib").Path(__file__).resolve().parents[1]
           / "editor" / "editor_shell.js").read_text(encoding="utf-8")
    file_start = src.index("    file: [")
    file_end = src.index("    edit: [")
    assert "更多…（进阶）" in src[file_start:file_end]
    import re
    assert not re.search(r'label:\s*"小游戏', src[file_start:file_end]), "一级菜单还露着小游戏"
    more_start = src.index("    fileMore: [")
    more_end = src.index("    ]", more_start)
    assert "小游戏（剧本里嵌 HTML5）" in src[more_start:more_end]
    assert 'if (key === "fileMore") return;' in src, "命令面板不该直接列出二级项"


# ---------- 4：手机端离线内核 ----------

OFFLINE = (__import__("pathlib").Path(__file__).resolve().parents[1]
           / "editor" / "gal_offline.js")


def test_offline_kernel_exposes_minigame_routes():
    src = OFFLINE.read_text(encoding="utf-8")
    assert 'ROUTES["GET /api/minigames"]' in src
    assert 'ROUTES["POST /api/minigames"]' in src
    # 形状要和桌面接口一致：返回里的列表字段叫 list（面板按 d.list 画）
    assert "list: mgRows()" in src
    # 校验口径与引擎一致的三句
    for phrase in ("外链要写到主机名", "不要以 / 开头", "不能出现 ..", "文件入口要以 .html 结尾"):
        assert phrase in src, phrase


def test_offline_name_rule_accepts_chinese():
    """JS 的 \\w 是 ASCII 的，写成 /\\w/ 会把「密码锁」判成非法 —— 这里必须是 Unicode 口径。"""
    src = OFFLINE.read_text(encoding="utf-8")
    assert "\\p{L}" in src, "名字校验得按 Unicode 字母算，不然中文名字全被拒"


def test_offline_build_points_feed_minigames_into_config():
    src = OFFLINE.read_text(encoding="utf-8")
    assert src.count("config: mgConfig()") >= 2, "打 APK 与导出网页两条路都得带上注册表"
    assert "function mgConfig()" in src
