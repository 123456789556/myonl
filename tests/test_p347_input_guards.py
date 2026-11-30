"""P347：编辑器输入收窄的回归锁。

这三条以前会带着 None / 非字符串一路进到落盘或解析层：
- 素材导入缺 category / filename / data_b64 → `_save_import` 里才炸；
- 新建章节 name 不是字符串 → `_new_chapter` 里才炸。

现在必须在 HTTP 入口直接回 400，错误信息是中文，不产生半截文件。
"""
from __future__ import annotations

import http.client
import json
import socket
import threading

import pytest

from engine.editor import EditorApp, ThreadingHTTPServer

pytestmark = [pytest.mark.integration]


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "script.gal").write_text("@label start\n@ 原文\n", encoding="utf-8")
    port = _free_port()
    app = EditorApp(str(tmp_path))
    srv = ThreadingHTTPServer(("127.0.0.1", port), app.make_handler())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield port
    srv.shutdown()
    srv.server_close()


def _post(port, path, obj):
    raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("POST", path, raw,
                 {"Content-Type": "application/json", "Content-Length": str(len(raw))})
    resp = conn.getresponse()
    body = resp.read()
    conn.close()
    return resp.status, json.loads(body.decode("utf-8"))


@pytest.mark.parametrize("payload", [
    {"filename": "a.png", "data_b64": "eA=="},
    {"category": "images", "data_b64": "eA=="},
    {"category": "images", "filename": "a.png"},
])
def test_素材导入缺字段回400(server, payload):
    status, body = _post(server, "/api/import", payload)
    assert status == 400
    assert body["ok"] is False
    assert "字符串" in body["message"]


def test_新建章节空名字回400(server):
    status, body = _post(server, "/api/file/new", {"name": "   "})
    assert status == 400
    assert body["ok"] is False
    assert "章节名" in body["message"]
