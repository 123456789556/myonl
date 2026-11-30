"""P374：/api/thumb 不再把只有 icon.png 的空工程当封面。"""
from __future__ import annotations

import base64
import http.client
import socket
import threading

import pytest

from engine.editor import EditorApp, ThreadingHTTPServer

_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")

pytestmark = [pytest.mark.integration]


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
    return r.status, body


@pytest.fixture
def server(tmp_path):
    games = tmp_path / "games"
    empty = games / "空工程"
    empty.mkdir(parents=True)
    (empty / "icon.png").write_bytes(_PNG)
    with_image = games / "有图工程"
    (with_image / "images").mkdir(parents=True)
    (with_image / "images" / "bg_夜.png").write_bytes(_PNG)
    port = _free_port()
    app = EditorApp(str(empty))
    srv = ThreadingHTTPServer(("127.0.0.1", port), app.make_handler())
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield port
    srv.shutdown()
    srv.server_close()


def test_只有icon的工程不给缩略图(server):
    assert _get(server, "/api/thumb?folder=%E7%A9%BA%E5%B7%A5%E7%A8%8B")[0] == 404


def test_有图的工程照常给缩略图(server):
    status, body = _get(server, "/api/thumb?folder=%E6%9C%89%E5%9B%BE%E5%B7%A5%E7%A8%8B")
    assert status == 200 and body[:4] == b"\x89PNG"
