"""P383：导出页第一行原来永远写「体积待算」。
网页版没有 MYONLAssets，但服务端已有 /api/asset-scan；按当前剧本目录取素材+剧本字节，
有数就写「素材约 X MB」，算不出来就不占首屏，不再拿占位句顶替。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPORT_JS = (ROOT / "editor/mobile/editor_export.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_体积不再写占位句():
    assert "体积待算" not in EXPORT_JS
    assert "素材约 " in EXPORT_JS


def test_网页版走服务端体积体检():
    assert 'fetch("/api/script", { cache: "no-store" })' in EXPORT_JS
    assert 'fetch("/api/asset-scan?folder=" + encodeURIComponent(folder), { cache: "no-store" })' in EXPORT_JS
    assert "j.asset_bytes" in EXPORT_JS and "j.script_bytes" in EXPORT_JS


def test_算不出来就不占首屏():
    assert 'id="mExpSize"' in EXPORT_JS
    assert 'sizeTxt ? ""' in EXPORT_JS
    assert 'style="display:none"' in EXPORT_JS
    assert "if (n < 0) return;" in EXPORT_JS
