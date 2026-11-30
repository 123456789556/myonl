"""P370：横屏把宽度让给表单，桌面不再挂「本行无素材」孤字。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STRIP = (ROOT / "editor/editor_scene_strip.css").read_text(encoding="utf-8")
PANELS = (ROOT / "editor/css/20-panels.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_横屏表单不再被列表压窄():
    assert "minmax(340px, min(560px, 62vw))" in STRIP


def test_桌面预览不再显示本行无素材():
    assert "#scenePanel .scene-empty { display: none; }" in PANELS
    assert "#scenePanel[hidden] { display: none !important; }" in PANELS
