# -*- coding: utf-8 -*-
"""P309/P310：作品封面与跨作品借素材。"""
from __future__ import annotations

import base64
import http.client
import json
import os
import socket
import threading

import pytest

from engine.editor import EditorApp, ThreadingHTTPServer
from engine.editor_asset_api import _find_asset_file

pytestmark = [pytest.mark.integration]

# 1×1 透明 PNG
_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _get(port: int, path: str):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    c.request("GET", path)
    r = c.getresponse()
    body = r.read()
    c.close()
    return r.status, r.getheader("Content-Type") or "", body


def _post(port: int, path: str, obj: dict):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    c.request("POST", path, body=json.dumps(obj).encode("utf-8"),
              headers={"Content-Type": "application/json"})
    r = c.getresponse()
    body = r.read()
    c.close()
    return r.status, json.loads(body.decode("utf-8"))


@pytest.fixture
def server(tmp_path):
    games = tmp_path / "games"
    for name in ("甲", "乙"):
        (games / name / "images").mkdir(parents=True)
        (games / name / "audio").mkdir()
        (games / name / "fonts").mkdir()
        (games / name / "script.gal").write_text("@bg 画面\n", encoding="utf-8")
    (games / "乙" / "images" / "bg_共享.png").write_bytes(_PNG)
    (games / "乙" / "images" / "封面_乙.png").write_bytes(_PNG)
    (games / "乙" / ".editor_config.json").write_text('{"cover":"封面_乙"}', encoding="utf-8")
    port = _free_port()
    app = EditorApp(str(games / "甲"))
    srv = ThreadingHTTPServer(("127.0.0.1", port), app.make_handler())
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield port, games
    srv.shutdown()
    srv.server_close()


def test_借素材列表_不含当前工程(server):
    port, _ = server
    status, _, body = _get(port, "/api/assets/borrow")
    assert status == 200
    data = json.loads(body.decode("utf-8"))
    names = [p["project"] for p in data["projects"]]
    assert names == ["乙"]
    assert "bg_共享" in data["projects"][0]["images"]


def test_借素材列表_已在本作品的同名不再列(server):
    """P313：同名借过来只会 409，列表里就别再占一格。"""
    port, games = server
    (games / "甲" / "images" / "两边都有.png").write_bytes(_PNG)
    (games / "乙" / "images" / "两边都有.png").write_bytes(_PNG)
    status, _, body = _get(port, "/api/assets/borrow")
    assert status == 200
    images = json.loads(body.decode("utf-8"))["projects"][0]["images"]
    assert "两边都有" not in images
    assert "bg_共享" in images
    # 编辑器垫底的灰纹理不算作者素材
    (games / "乙" / "images" / "paper.png").write_bytes(_PNG)
    (games / "乙" / "images" / "textbox.png").write_bytes(_PNG)
    images = json.loads(_get(port, "/api/assets/borrow")[2].decode("utf-8"))["projects"][0]["images"]
    assert "paper" not in images and "textbox" not in images


def test_借素材复制_同名不覆盖(server):
    port, games = server
    status, data = _post(port, "/api/assets/borrow",
                         {"project": "乙", "category": "images", "name": "bg_共享"})
    assert status == 200 and data["ok"]
    assert (games / "甲" / "images" / "bg_共享.png").read_bytes() == _PNG
    status, data = _post(port, "/api/assets/borrow",
                         {"project": "乙", "category": "images", "name": "bg_共享"})
    assert status == 409 and data["code"] == "ASSET_EXISTS"


def test_借素材拒绝路径穿越(server):
    port, _ = server
    status, data = _post(port, "/api/assets/borrow",
                         {"project": "../乙", "category": "images", "name": "bg_共享"})
    assert status == 400 and not data["ok"]
    status, data = _post(port, "/api/assets/borrow",
                         {"project": "乙", "category": "images", "name": "../x"})
    assert status == 400 and not data["ok"]


def test_素材定位_不跟随工程外符号链接(tmp_path):
    root = tmp_path / "作品"
    (root / "images").mkdir(parents=True)
    outside = tmp_path / "外面.png"
    outside.write_bytes(_PNG)
    link = root / "images" / "偷偷.png"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("当前系统不允许建符号链接，跳过 containment 断言")
    assert _find_asset_file(str(root), "images", "偷偷") is None


def test_借素材缩略图(server):
    port, _ = server
    status, ctype, body = _get(port, "/api/thumb?project=%E4%B9%99&category=images&name=bg_%E5%85%B1%E4%BA%AB")
    assert status == 200 and ctype.startswith("image/") and body == _PNG


def test_作品封面_指定与清除(server):
    port, games = server
    root = games / "甲"
    (root / "images" / "画面A.png").write_bytes(_PNG)
    status, data = _post(port, "/api/cover", {"name": "画面A"})
    assert status == 200 and data["cover"] == "画面A"
    conf = json.loads((root / ".editor_config.json").read_text(encoding="utf-8"))
    assert conf["cover"] == "画面A"
    status, _, body = _get(port, "/api/thumb?folder=%E7%94%B2")
    assert status == 200 and body == _PNG
    status, data = _post(port, "/api/cover", {"name": ""})
    assert status == 200 and data["cover"] == ""
    assert "cover" not in json.loads((root / ".editor_config.json").read_text(encoding="utf-8"))


def test_作品封面_不存在拒绝(server):
    port, _ = server
    status, data = _post(port, "/api/cover", {"name": "没有这张"})
    assert status == 400 and not data["ok"]


def test_首页清单带封面_桌面换作品能出图(server):
    port, _ = server
    status, _, body = _get(port, "/api/home")
    assert status == 200
    rows = {p["folder"]: p for p in json.loads(body.decode("utf-8"))["projects"]}
    assert rows["乙"]["cover"] == "封面_乙"
    assert rows["甲"]["cover"] == ""
    status, ctype, body = _get(port, "/api/thumb?folder=%E4%B9%99")
    assert status == 200 and ctype.startswith("image/") and body == _PNG
