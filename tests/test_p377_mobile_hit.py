"""P377：手机空作品不发缩略图请求；返回键命中区到 44；素材搜索框抬高。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOME = (ROOT / "editor/mobile/editor_home.js").read_text(encoding="utf-8")
SCENE = (ROOT / "editor/css/mobile/40-scene.css").read_text(encoding="utf-8")
EDITOR_CSS = (ROOT / "editor/css/mobile/10-editor.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_空作品卡不发缩略图请求():
    assert 'if (th.closest("[data-empty=\'1\']")) return; paintThumb(th, th.dataset.folder);' in HOME
    assert "if (hero && p.assets !== 0) paintThumb(hero, p.folder);" in HOME


def test_顶栏返回键命中区到44():
    assert "html.m-shell :is(#mHomeBack, #mTopPreview," in SCENE
    assert "#mHomeBack, #mStageBtn, #mTopPreview" in SCENE


def test_素材搜索框不再28高():
    assert "html.m-shell .asset-search input { min-height: 34px; }" in EDITOR_CSS
