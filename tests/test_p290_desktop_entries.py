# -*- coding: utf-8 -*-
"""P290 契约：桌面端「复制作品」「工程改名」两个入口（后端 API 级）。

背景：手机端早有 ``dupOne`` / ``renameProject``，桌面两个入口一直缺。本批补齐：

- ``POST /api/duplicate``：把 ``games/<folder>/`` 整目录拷到唯一名工程，
  config / settings / pack 三份配置里的作品名同步成新名；中途失败清理半成品。
- ``POST /api/project/rename``：目录重命名 + 配置同步；撞名默认硬报错
  （不自动加后缀），``confirm=true`` 才按 ``_2`` / ``_3`` 递增；取消 / 报错
  时源目录保持原样。

命名规则全部走 ``engine/naming.py``（``safe_name`` / ``unique_name``），
磁盘操作在 ``engine/project_ops.py``，不许在路由层另写一套洗名或后缀。
测试工程全部建在 ``tmp_path`` 下，不往仓库 ``games/`` 塞测试数据。
"""
from __future__ import annotations

import http.client
import json
import socket
import threading
from pathlib import Path

import pytest

from engine.editor import EditorApp, ThreadingHTTPServer

pytestmark = [pytest.mark.integration]

ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _make_project(games: Path, folder: str, name: str,
                  script: str = "@ 林晚 原文台词，不能丢\n@end\n") -> Path:
    d = games / folder
    (d / "images").mkdir(parents=True)
    (d / "images" / "bg.png").write_bytes(b"fake-png-bytes")
    (d / "script.gal").write_text(script, encoding="utf-8")
    (d / "config.json").write_text(
        json.dumps({"window_title": name}, ensure_ascii=False), encoding="utf-8")
    (d / "settings.json").write_text(
        json.dumps({"title": name}, ensure_ascii=False), encoding="utf-8")
    (d / "pack_config.json").write_text(
        json.dumps({"game_name": name}, ensure_ascii=False), encoding="utf-8")
    return d


@pytest.fixture
def server(tmp_path):
    games = tmp_path / "games"
    games.mkdir()
    (tmp_path / "script.gal").write_text("@ hello\n@end\n", encoding="utf-8")
    app = EditorApp(str(tmp_path))
    srv = ThreadingHTTPServer(("127.0.0.1", _free_port()), app.make_handler())
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv, tmp_path, games
    srv.shutdown()
    srv.server_close()


def _post(port, path, obj) -> tuple[int, dict]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    conn.request("POST", path, body,
                 {"Content-Type": "application/json", "Content-Length": str(len(body))})
    resp = conn.getresponse()
    raw = resp.read()
    conn.close()
    return resp.status, json.loads(raw.decode("utf-8"))


def _cfg(d: Path, fname: str) -> dict:
    return json.loads((d / fname).read_text(encoding="utf-8"))


def test_复制作品_整目录落盘并同步配置名(server):
    srv, _tmp, games = server
    port = srv.server_address[1]
    _make_project(games, "雨夜", "雨夜")

    status, resp = _post(port, "/api/duplicate", {"folder": "雨夜"})
    assert status == 200 and resp["ok"] is True
    new_dir = games / resp["folder"]
    assert new_dir.is_dir()
    # 剧本与素材真的拷过去了，不是只改 UI
    assert "原文台词" in (new_dir / "script.gal").read_text(encoding="utf-8")
    assert (new_dir / "images" / "bg.png").read_bytes() == b"fake-png-bytes"
    assert _cfg(new_dir, "config.json")["window_title"] == resp["name"]
    assert _cfg(new_dir, "settings.json")["title"] == resp["name"]
    assert _cfg(new_dir, "pack_config.json")["game_name"] == resp["name"]
    # 原工程没被改动
    assert _cfg(games / "雨夜", "config.json")["window_title"] == "雨夜"


def test_复制撞名_自动顺延_2(server):
    srv, _tmp, games = server
    port = srv.server_address[1]
    _make_project(games, "雨夜", "雨夜")

    _, first = _post(port, "/api/duplicate", {"folder": "雨夜"})
    assert first["folder"] == "雨夜_副本"
    _, second = _post(port, "/api/duplicate", {"folder": "雨夜"})
    assert second["folder"] == "雨夜_副本_2"
    assert (games / first["folder"]).is_dir()
    assert (games / second["folder"]).is_dir()


def test_改名撞名_默认硬报错_不留后缀(server):
    srv, _tmp, games = server
    port = srv.server_address[1]
    _make_project(games, "雨夜", "雨夜")
    _make_project(games, "第二部", "第二部")

    status, resp = _post(port, "/api/project/rename",
                         {"folder": "雨夜", "name": "第二部", "confirm": False})
    assert status == 400 and resp["ok"] is False
    assert "已经有同名作品了" in resp["message"]
    # 报错时源目录原样保留，也没有偷偷冒出 第二部_2
    assert (games / "雨夜").is_dir()
    assert not (games / "第二部_2").exists()
    assert _cfg(games / "雨夜", "config.json")["window_title"] == "雨夜"
    # 后端按共享规则把候选名带给前端做二次确认
    assert resp["suggest"] == "第二部_2"


def test_改名确认后_按后缀递增(server):
    srv, _tmp, games = server
    port = srv.server_address[1]
    _make_project(games, "雨夜", "雨夜")
    _make_project(games, "第二部", "第二部")

    status, resp = _post(port, "/api/project/rename",
                         {"folder": "雨夜", "name": "第二部", "confirm": True})
    assert status == 200 and resp["ok"] is True
    assert resp["folder"] == "第二部_2"
    assert not (games / "雨夜").exists()
    new_dir = games / "第二部_2"
    assert new_dir.is_dir()
    assert _cfg(new_dir, "config.json")["window_title"] == "第二部_2"
    assert _cfg(new_dir, "settings.json")["title"] == "第二部_2"
    assert _cfg(new_dir, "pack_config.json")["game_name"] == "第二部_2"


def test_改名输入与原名相同_无副作用(server):
    srv, _tmp, games = server
    port = srv.server_address[1]
    _make_project(games, "雨夜", "雨夜")

    status, resp = _post(port, "/api/project/rename",
                         {"folder": "雨夜", "name": "雨夜", "confirm": False})
    assert status == 200 and resp["ok"] is True
    assert resp.get("unchanged") is True
    assert (games / "雨夜").is_dir()


def test_改名非法字符_洗成下划线(server):
    srv, _tmp, games = server
    port = srv.server_address[1]
    _make_project(games, "雨夜", "雨夜")

    status, resp = _post(port, "/api/project/rename",
                         {"folder": "雨夜", "name": "雨/夜 车!"})
    assert status == 200 and resp["ok"] is True
    assert resp["folder"] == "雨_夜_车"
    assert (games / "雨_夜_车").is_dir()


def test_改名超长名_截断到18字(server):
    srv, _tmp, games = server
    port = srv.server_address[1]
    long_name = "一二三四五六七八九十十一十二十三十四十五十六十七十八十九二十"
    _make_project(games, "雨夜", "雨夜")

    status, resp = _post(port, "/api/project/rename",
                         {"folder": "雨夜", "name": long_name})
    assert status == 200 and resp["ok"] is True
    assert len(resp["folder"]) == 18
    assert resp["folder"] == long_name[:18]


def test_改名空名_兜底导入的作品(server):
    srv, _tmp, games = server
    port = srv.server_address[1]
    _make_project(games, "雨夜", "雨夜")

    status, resp = _post(port, "/api/project/rename",
                         {"folder": "雨夜", "name": "   "})
    assert status == 200 and resp["ok"] is True
    assert resp["folder"] == "导入的作品"
    assert (games / "导入的作品").is_dir()


def test_复制拒绝路径越界(server):
    srv, _tmp, games = server
    port = srv.server_address[1]
    _make_project(games, "雨夜", "雨夜")

    status, resp = _post(port, "/api/duplicate", {"folder": "../雨夜"})
    assert status == 400 and resp["ok"] is False
    assert "工程名不合法" in resp["message"]


def test_改名找不到工程_报错(server):
    srv, _tmp, games = server
    port = srv.server_address[1]

    status, resp = _post(port, "/api/project/rename",
                         {"folder": "不存在", "name": "新名字"})
    assert status == 400 and resp["ok"] is False
    assert "没有这个工程" in resp["message"]


def test_复制源配置损坏_报错且不留半成品(server):
    srv, _tmp, games = server
    port = srv.server_address[1]
    src = _make_project(games, "雨夜", "雨夜")
    (src / "config.json").write_text("{ 坏 JSON", encoding="utf-8")

    status, resp = _post(port, "/api/duplicate", {"folder": "雨夜"})
    assert status == 400 and resp["ok"] is False
    assert "config.json" in resp["message"]
    # 半成品副本目录必须清掉，源工程原样保留
    assert not any(games.glob("雨夜_副本*"))
    assert src.is_dir()


def test_工程缺剧本文件_报错(tmp_path):
    from engine import project_ops

    games = tmp_path / "games"
    games.mkdir()
    (games / "空目录").mkdir()
    with pytest.raises(project_ops.ProjectOpError, match="没有这个工程"):
        project_ops.duplicate_project(str(games), "空目录")


def test_改名配置损坏_退回旧目录(tmp_path):
    from engine import project_ops

    games = tmp_path / "games"
    src = _make_project(games, "雨夜", "雨夜")
    (src / "config.json").write_text("{ 坏 JSON", encoding="utf-8")

    with pytest.raises(project_ops.ProjectOpError, match="config.json"):
        project_ops.rename_project(str(games), "雨夜", "新名字")
    # 回滚后旧目录还在，没有冒出半成品新目录
    assert src.is_dir()
    assert not (games / "新名字").exists()
