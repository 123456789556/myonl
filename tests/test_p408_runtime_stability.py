# -*- coding: utf-8 -*-
"""P408：灰屏/卡退的运行时护栏。

守的是几条真会让人以为“程序死了”的路径：
- 外观页配置/台词接口没有超时，页面开出来但字段和预览永远停在“加载中…”，手机上还看不见错误；
- 每次拖滑杆都新起预览请求，旧请求晚回来会盖掉新帧；
- 安卓导出/分享把整份 HTML 转成 base64 在 UI 线程解、写，低端机 OOM/ANR；
- 返回键只等 JS 一次，WebView 忙时永远不回调；WebView 退出也不销毁；
- 素材/台词预览每 700ms 重复解析整库或整份剧本，持续吃主线程。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
UID = (ROOT / "editor" / "editor_uidesign.js").read_text(encoding="utf-8")
OFF = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")
POLISH = (ROOT / "editor" / "mobile" / "ui_polish.js").read_text(encoding="utf-8")
MOBILE = (ROOT / "editor" / "mobile" / "editor_mobile.js").read_text(encoding="utf-8")
JAVA = (ROOT / "android" / "app" / "src" / "main" / "java" / "net" / "myonl" / "player" / "MainActivity.java").read_text(encoding="utf-8")
HOME_CSS = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")


def test_uid_open_has_timeout_and_does_not_stay_loading():
    assert "function uidFetch(" in UID
    assert "AbortController" in UID
    assert 'uidFetch("/api/ui-design", {}, 6000)' in UID
    assert "Promise.race" in UID, "台词接口也要有上限，不能把整个外观页拖死"
    assert "读取 UI 配置超时" in UID
    assert 'hint.textContent = timeout ? "读取超时" : "读取失败"' in UID


def test_uid_preview_aborts_previous_and_ignores_stale_response():
    assert "uidPreviewSeq" in UID
    assert "uidPreviewCtl" in UID
    assert "uidPreviewCtl.abort()" in UID
    assert "if (seq !== uidPreviewSeq) return;" in UID
    assert "8000" not in UID, "8s 太久，预览超时要 5s 内给反馈"
    assert "5000" in UID, "单张预览也要有 5s 上限"
    assert "预览超时" in UID


def test_text_export_prefers_stream_bridge():
    assert "MYONLStreamSave.saveBytes(bytes" in OFF
    assert "b64OfBytes(bytes)" in OFF
    assert "b64OfText" not in OFF, "不要把整份文本转两次 base64"
    assert OFF.index("MYONLStreamSave.saveBytes(bytes") < OFF.index("bridge.save(filename, type.split")


def test_asset_scan_stops_when_hidden_or_empty():
    assert "document.hidden" in OFF
    assert "if (!cards.length) return;" in OFF
    assert "vidCache" in OFF, "视频素材列表不能每 700ms 重新 JSON.parse 整个索引"
    assert "if (document.hidden) return;" in POLISH
    assert "PCACHE" in POLISH, "台词预览按正文缓存，不要每 700ms 重扫整份剧本"
    assert "wrap.offsetParent === null" in POLISH, "预览页不可见时不该继续解析剧本"
    assert "document.hidden || !narrow()" in MOBILE


def test_preview_error_layer_is_on_the_canvas_people_actually_see():
    assert "function uidPreviewStatus(" in UID
    assert "uid-preview-err" in UID
    assert ".uid-preview-err" in HOME_CSS
    assert "position: relative" in HOME_CSS, "错误层要相对预览画布定位，否则会跑到页面外"


def test_android_save_decode_off_ui_thread_and_bounded():
    assert "MAX_SAVE_B64_CHARS = 24 * 1024 * 1024" in JAVA
    assert 'new Thread(() -> {' in JAVA
    assert 'runOnUiThread(() -> say("已保存到手机：" + name))' in JAVA
    assert '"myonl-share"' in JAVA, "分享写文件也别放主线程，几十 MB 会把界面顶到 ANR"


def test_android_back_has_timeout_and_webview_is_destroyed():
    assert "backPending" in JAVA
    assert "web.postDelayed(backTimeout" in JAVA
    assert "if (backPending)" in JAVA
    assert "onDestroy()" in JAVA
    assert "web.destroy()" in JAVA
