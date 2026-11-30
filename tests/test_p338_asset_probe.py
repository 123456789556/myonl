# -*- coding: utf-8 -*-
"""P338：素材导入深度体检 / 素材元数据。

守的是三件事：
1. 后缀对、内容是坏的，不允许进工程（图片真解码，音视频/字体认容器头）；
2. 后缀与内容不符要明确说出来，不让人猜“为什么预览是黑的”；
3. 元数据只读头/尺寸，老素材坏了算 `valid:false`，不抛异常把整页拖垮。
"""
import base64
import io
import wave
from pathlib import Path

import pytest
from PIL import Image

from engine.asset_probe import probe_blob, probe_path
from engine.editor_asset_api import _save_import

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _png(w=3, h=2) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (20, 90, 140)).save(buf, "PNG")
    return buf.getvalue()


def _wav(seconds=0.5) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * int(8000 * seconds))
    return buf.getvalue()


def test_图片真解码并带尺寸():
    r = probe_blob("images", ".png", _png(3, 2))
    assert r["ok"] is True
    assert (r["width"], r["height"]) == (3, 2)
    assert r["bytes"] > 0 and r["mime"] == "image/png"


def test_假图片头被拒():
    r = probe_blob("images", ".png", b"\x89PNG\r\n\x1a\nfake")
    assert r["ok"] is False and "打不开" in r["message"]


def test_后缀与内容不符要说清():
    gif = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")
    r = probe_blob("images", ".png", gif)
    assert r["ok"] is False
    assert "GIF" in r["message"] and "其实是" in r["message"]


def test_音频认容器头并算_WAV_时长():
    r = probe_blob("audio", "wav", _wav(0.5))
    assert r["ok"] is True and abs(r["duration"] - 0.5) < 0.02
    assert probe_blob("audio", "mp3", b"not mp3 at all")["ok"] is False
    assert probe_blob("audio", "ogg", b"OggS" + b"0" * 8)["ok"] is True


def test_视频与字体认头():
    assert probe_blob("movies", "mp4", b"\x00\x00\x00\x18ftypmp42")["ok"] is True
    assert probe_blob("movies", "mp4", b"not mp4")["ok"] is False
    assert probe_blob("fonts", "ttf", b"\x00\x01\x00\x00" + b"0" * 8)["ok"] is True
    assert probe_blob("fonts", "otf", b"OTTO" + b"0" * 8)["ok"] is True
    assert probe_blob("fonts", "otf", b"not a font")["ok"] is False


def test_保存前就拦住坏图不落盘(tmp_path):
    root = str(tmp_path)
    (tmp_path / "images").mkdir()
    r = _save_import(root, "images", "坏图.png",
                    base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode())
    assert r["ok"] is False and "打不开" in r["message"]
    assert not (tmp_path / "images" / "坏图.png").exists()


def test_保存成功带回元数据(tmp_path):
    r = _save_import(str(tmp_path), "images", "好图.png",
                     base64.b64encode(_png(4, 3)).decode())
    assert r["ok"] is True
    assert r["asset"]["width"] == 4 and r["asset"]["height"] == 3
    assert r["asset"]["source"] == "copied"
    assert isinstance(r["asset"]["added_at"], int)


def test_坏素材的元数据不抛异常(tmp_path):
    p = tmp_path / "x.png"
    p.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    m = probe_path(str(p), "images")
    assert m["valid"] is False and m["reason"] and m["bytes"] > 0
    assert m["added_at"] and m["width"] is None


# ---------- 前端接线：手机上深校验，两边都能看详情 ----------

def test_手机导入先认头再真解码():
    js = _read("editor/gal_offline.js")
    assert "function kindOfFile(f)" in js
    assert "function sniffKind(url)" in js
    assert "function probeKind(kind, url)" in js
    assert 'guardKind("image", u)' in js
    assert "probeKind(kind, url)" in js          # /api/import 也走同一条校验
    assert "info: function (name)" in js
    assert "meta: meta" in js                    # 落库带摘要
    assert "b64Bytes" in js


def test_手机素材卡有小字和详情():
    js = _read("editor/mobile/editor_trash.js")
    assert 'data-meta="' in js
    assert "function showDetail(n)" in js
    assert "MYONLDialog.info" in js
    assert "已复制进本机素材库" in js


def test_桌面素材卡补元数据并点开详情():
    js = _read("editor/editor_assets_ext.js")
    assert "function decorateMeta(body, cat)" in js
    assert "/api/assets/meta?category=" in js
    assert "已复制进工程" in js
    assert "decorateMeta(body, cat || \"\")" in js


def test_缩略图工具顺手回尺寸():
    js = _read("editor/asset_thumb.js")
    assert "function inspect(url, edge)" in js
    assert "width: ow, height: oh" in js
    assert "inspect: inspect" in js

