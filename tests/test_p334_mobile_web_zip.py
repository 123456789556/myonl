# -*- coding: utf-8 -*-
"""手机端网页版 ZIP 守护：导出入口、外置素材与流式保存必须接上。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = [pytest.mark.unit]


def test_mobile_web_zip_wiring() -> None:
    js = (ROOT / "editor" / "web_zip.js").read_text(encoding="utf-8")
    for token in ("externalize", "renderSingle", "MYONLZip.crc32",
                  "assets/", "index.html", "README.txt", "streamZip"):
        assert token in js, f"手机 ZIP 缺 {token}"
    assert "MYONLStreamSave.open" in js or "MYONLStreamSave" in js
    offline = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")
    assert "网页版 ZIP" in offline
    assert "window.MYONLWebZip.export" in offline
    assert "pack: r.pack, playerSrc: src" in offline
    mobile = (ROOT / "editor" / "mobile" / "editor_export.js").read_text(encoding="utf-8")
    assert '"webzip"' in mobile and "MYONLWebZip.export" in mobile
    assert "8e6" in mobile and "MYONLStreamSave.saveBytes" in mobile


def test_mobile_web_zip_route_and_load() -> None:
    py = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")
    html = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
    assert '"/web_zip.js"' in py
    assert "/web_zip.js" in html
