# -*- coding: utf-8 -*-
"""安卓流式保存守护：大成品不能再被单份 base64 卡死。

契约：Java 端 begin / append / finish 分片写 cache 临时文件，用户选完目标再拷贝；
JS 端按 4 MB 分片调用，旧壳没有这组方法时退回原来的 save。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
JAVA = (ROOT / "android" / "app" / "src" / "main" / "java" / "net" / "myonl"
        / "player" / "MainActivity.java").read_text(encoding="utf-8")
JS = (ROOT / "editor" / "stream_save.js").read_text(encoding="utf-8")
OFFLINE = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_java_has_stream_save_contract() -> None:
    for token in ("begin(", "append(", "finish(", "abort(", "REQ_SAVE_STREAM",
                  "stream-save", "new java.io.BufferedOutputStream"):
        assert token in JAVA, f"Java 缺少流式保存契约：{token}"
    assert "MAX_STREAM_CHUNK_B64" in JAVA
    assert "pendingStreamFile" in JAVA and "FileInputStream(src)" in JAVA


def test_js_chunks_and_falls_back() -> None:
    assert "window.MYONLStreamSave" in JS
    assert "4 * 1024 * 1024" in JS
    assert "bridge.begin(filename, mime)" in JS
    assert "bridge.append(btoa(bin))" in JS
    assert "bridge.finish()" in JS
    assert "open: open, write: write" in JS
    assert "window.MYONLStreamSave.saveBytes" in OFFLINE


def test_route_and_page_load_stream_save() -> None:
    py = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")
    html = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
    assert '"/stream_save.js"' in py
    assert "/stream_save.js" in html
