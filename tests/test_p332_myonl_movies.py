# -*- coding: utf-8 -*-
"""跨端 .myonl 真视频守护：桌面端导出、导入都不能再把 movies 丢掉。

手机端早就带 movies；桌面端以前只抓 images/audio，导致手机出的包到电脑再导出
时真视频消失。这里钉住 JS 的桶、MIME 推断与后端落盘目录。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = [pytest.mark.unit]


def test_desk_export_and_import_carry_movies() -> None:
    js = (ROOT / "editor" / "mobile" / "editor_export.js").read_text(encoding="utf-8")
    assert '["movies", "movies", "movie"]' in js, "桌面导出没抓 movies"
    assert '["movies", "movies", "movies"]' in js, "桌面导入没还原 movies"
    for mime in ("data:video/mp4", "data:video/webm", "data:video/quicktime"):
        assert mime in js, f"扩展名推断缺 {mime}"


def test_desktop_backend_maps_movies_to_videos_dir() -> None:
    py = (ROOT / "engine" / "editor_asset_api.py").read_text(encoding="utf-8")
    assert '"movies": "videos"' in py, "movies 没落到工程 videos/"
    assert '"movies": _VIDEO_EXTS' in py, "movies 导入没做扩展名白名单"
    assert '"movies": _list_asset_names' in py, "素材清单没列 videos/"
