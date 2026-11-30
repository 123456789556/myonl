import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
EDITOR = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")
SHEET = (ROOT / "editor" / "sheet.css").read_text(encoding="utf-8")
SHEET_JS = (ROOT / "editor" / "sheet.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_every_stylesheet_link_has_a_route():
    links = re.findall(r'<link rel="stylesheet" href="(/[^"?]+)', INDEX)
    assert links
    missing = [p for p in links if f'("GET", "{p}")' not in EDITOR]
    assert missing == []


def test_info_sheet_scrim_and_motion_are_light():
    assert "backdrop-filter: none" in SHEET
    assert "transition: opacity .18s ease-out" in SHEET
    assert "overscroll-behavior: contain" in SHEET
    assert "transition: transform .22s cubic-bezier(.2, .85, .25, 1)" in SHEET
    assert "transition: transform .18s cubic-bezier(.4, 0, 1, 1)" in SHEET
    assert "prefers-reduced-motion: reduce" in SHEET


def test_drag_promotes_card_to_compositor_layer():
    assert 'card.style.willChange = "transform"' in SHEET_JS
    assert "260" in SHEET_JS
    assert "catch (err)" in SHEET_JS
