from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
DIALOG = (ROOT / "editor" / "mobile" / "editor_dialog.js").read_text(encoding="utf-8")
HOME = (ROOT / "editor" / "mobile" / "editor_home.js").read_text(encoding="utf-8")
UI_FIX = (ROOT / "editor" / "ui-fix.css").read_text(encoding="utf-8")
UI_LAYOUT = (ROOT / "editor" / "mobile" / "ui-layout.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_dialog_has_accessible_name_and_focus_return():
    assert 'card.setAttribute("aria-label"' in DIALOG
    assert "card.tabIndex = -1" in DIALOG
    assert "prevFocus.focus()" in DIALOG
    assert '(input || card).focus()' in DIALOG


def test_dialog_escape_and_focus_trap_are_global():
    assert 'if (e.key === "Escape")' in DIALOG
    assert 'if (e.key !== "Tab") return;' in DIALOG
    assert 'document.addEventListener("keydown", onKey, true)' in DIALOG
    assert 'document.removeEventListener("keydown", onKey, true)' in DIALOG


def test_android_back_closes_dialog_before_leaving_page():
    assert 'document.querySelector(".m-dlg")' in HOME
    assert 'dlg.querySelector(".m-dlg-b.cancel")' in HOME


def test_dialog_fits_above_soft_keyboard():
    assert "html.kb-open .m-dlg" in UI_FIX
    assert "var(--kb-h" in UI_FIX
    assert "html.m-shell .m-dlg-card" in UI_FIX


def test_long_mobile_lists_skip_offscreen_paint():
    assert "content-visibility: auto" in UI_LAYOUT
    assert "contain-intrinsic-size: auto 188px" in UI_LAYOUT
    assert "contain-intrinsic-size: auto 58px" in UI_LAYOUT


def test_new_mobile_files_are_cache_busted():
    for token in ("editor_dialog.js?v=p348", "editor_home.js?v=p348",
                  "ui-layout.css?v=p348", "sheet.css?v=p348", "ui-fix.css?v=p348"):
        assert token in INDEX
