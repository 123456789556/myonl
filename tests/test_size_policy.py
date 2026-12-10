"""体积口径的测试：三个载体、两种平台，边界必须说同一句话。

这组测的是"数字与判定"，不是"文件能不能打开"——能不能打开靠界面探针和真机，
这里只守住一件事：手机与电脑的上限不再各写一套、互相打架。
"""
from __future__ import annotations

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine import size_policy as P  # noqa: E402
from engine.asset_scan import scan  # noqa: E402

pytestmark = [pytest.mark.unit]

GB = 1 << 30
MB = 1 << 20


# ---------- 1. 单文件 ----------

def test_单文件三档边界():
    assert P.single_warning(10 * MB)[0] == ""
    assert P.single_warning(40 * MB)[0] == ""
    assert P.single_warning(40 * MB + 1)[0] == "soft"
    assert P.single_warning(80 * MB + 1)[0] == "hard"
    # 超过 512 MB 不给导，且必须指路网页版 ZIP，而不是只说"打不开"
    level, msg = P.single_warning(600 * MB)
    assert level == "refuse"
    assert "网页版 ZIP" in msg


# ---------- 2. 手机包 ----------

def test_手机包一点五吉提醒两吉封顶():
    assert P.mobile_apk_warning(1 * GB)[0] == ""
    assert P.mobile_apk_warning(P.MOBILE_APK_WARN + 1)[0] == "soft"
    assert P.mobile_apk_warning(P.MOBILE_APK_MAX + 1)[0] == "hard"
    assert "分章" in P.mobile_apk_warning(3 * GB)[1]


def test_手机档位在二吉处转弯():
    assert P.band_for(300 * MB)[0] == "apk"          # 以前这里就判 external 了
    assert P.band_for(2 * GB)[0] == "apk"
    assert P.band_for(2 * GB + 1)[0] == "external"


# ---------- 3. 电脑文件夹包 ----------

def test_电脑包八吉提醒十吉封顶():
    assert P.folder_warning(1 * GB)[0] == ""
    assert P.folder_warning(P.DESKTOP_FOLDER_WARN + 1)[0] == "soft"
    assert P.folder_warning(P.DESKTOP_FOLDER_MAX + 1)[0] == "hard"


def test_电脑档位到十吉():
    assert P.band_for(5 * GB, P.DESKTOP)[0] == "folder"
    assert P.band_for(10 * GB, P.DESKTOP)[0] == "folder"
    assert P.band_for(11 * GB, P.DESKTOP)[0] == "split"


# ---------- 4. 扫描结果两个平台都给 ----------

def test_扫描同时给出手机与电脑档位(tmp_path):
    root = str(tmp_path)
    os.makedirs(os.path.join(root, "images"), exist_ok=True)
    with open(os.path.join(root, "images", "bg.png"), "wb") as f:
        f.write(b"x" * (40 * MB))
    out = scan(root)
    assert out["band"] == "apk"                     # 手机：40 MB 要打 APK
    assert out["desktop_band"] == "folder"          # 电脑：文件夹包，随便装
    assert out["asset_bytes"] == 40 * MB


# ---------- 5. 单文件导出提前拒 ----------

def test_超出单文件上限时提前拒绝并指路(tmp_path, monkeypatch):
    from engine import webpack as W

    proj = tmp_path / "proj"
    (proj / "images").mkdir(parents=True)
    (proj / "script.gal").write_text("@bg bg1\n你好\n", encoding="utf-8")
    (proj / "images" / "bg1.png").write_bytes(b"x" * 4096)

    monkeypatch.setattr(P, "SINGLE_REFUSE", 1)
    with pytest.raises(ValueError) as err:
        W.build_single(str(proj), str(tmp_path / "out.html"))
    assert "网页版 ZIP" in str(err.value)