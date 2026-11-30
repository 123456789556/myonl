"""P376：手机素材页只留一个主动作；导出页分主次；手机卡不挂文件字节。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MOBILE = (ROOT / "editor/editor_assets_mobile.js").read_text(encoding="utf-8")
CSS = (ROOT / "editor/mobile/ui-layout.css").read_text(encoding="utf-8")
HTML = (ROOT / "editor/index.html").read_text(encoding="utf-8")
ENGINE = (ROOT / "engine/editor.py").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_素材页头只挂导入和更多():
    assert '"mAssetQuickImport"' in MOBILE
    assert '"mAssetQuickMore"' in MOBILE
    assert 'html.m-shell .asset-head > .icon-btn { display: none !important; }' in CSS
    assert "html.m-shell .m-asset-quick { display: flex;" in CSS
    assert '<script src="/editor_assets_mobile.js?v=p376"></script>' in HTML
    assert '("GET", "/editor_assets_mobile.js"): "_serve_js"' in ENGINE


def test_更多操作表有字且能逐个触发旧按钮():
    for label in ["拍照当素材", "从网址导入", "从相册选封面", "从视频取一帧", "恢复自动封面", "刷新素材列表"]:
        assert label in MOBILE
    assert 'data-for="assetImportBtn"' not in MOBILE  # 导入是页头主动作，不重复进表
    assert "setTimeout(function () { if (target) target.click(); }, 0);" in MOBILE
    assert "if (e.key === \"Escape\") closeMenu();" in MOBILE


def test_安卓返回键先关素材操作表():
    assert "window.myonlBack = function () {" in MOBILE
    assert "if (panel && panel.classList.contains(\"on\")) { closeMenu(); return true; }" in MOBILE


def test_手机素材卡不显示文件字节和分辨率():
    assert "html.m-shell .asset-card .asset-meta { display: none !important; }" in CSS


def test_导出页只有一个实心主动作():
    assert 'html.m-shell .m-exp-row[data-act="pack"]' in CSS
    assert 'html.m-shell .m-exp-row[data-act="webzip"], html.m-shell .m-exp-row[data-act="apk"]' in CSS
    assert 'html.m-shell .m-exp-row:is([data-act="hist"], [data-act="imp"]' in CSS
    assert '[data-act="mg"], [data-act="proj"], [data-act="zip"], [data-act="lib"])' in CSS
    assert "background: var(--blue); color: #fff;" in CSS
