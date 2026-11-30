"""P371：无封面的场景卡不再把场景名首字放大当占位图。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "editor/editor_scene_strip.js").read_text(encoding="utf-8")
CSS = (ROOT / "editor/editor_scene_strip.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_无封面卡不再画场景首字():
    assert "m-sf-img m-sf-empty\"></span>" in JS
    assert "name.charAt(0)" not in JS


def test_无封面用中性方框占位():
    assert '.m-sf-empty::before { content: "▢";' in CSS


def test_场景列表不挂逐句源码模式条():
    export = (ROOT / "editor/css/mobile/30-export.css").read_text(encoding="utf-8")
    assert "html.m-shell .scene-page:not(.m-detail) .m-modebar { display: none; }" in export
