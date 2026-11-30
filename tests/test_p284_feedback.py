"""P284 契约：按压反馈不许铺色块；改名层是 QQ 那种只有一条下划线的输入框；模式栏选中只留蓝字 + 2px 线。"""
import re
from pathlib import Path

import pytest

from tests._editor_css import editor_css_text

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
MOBILE_CSS = ROOT / "editor" / "mobile" / "ui-layout.css"


def read(p):
    return p.read_text(encoding="utf-8")


def read_editor():
    """P286 后根样式拆成 editor.css + mobile.css 两段，这里按拼接全文断言。"""
    return editor_css_text()


def test_tap_highlight_global_off():
    """安卓 WebView 的 tap-highlight 会给每个可点元素盖一层灰块，必须全站关掉。"""
    assert "-webkit-tap-highlight-color: transparent; }" in read(MOBILE_CSS)
    assert "html.m-shell, html.m-shell * { -webkit-tap-highlight-color: transparent; }" in read(MOBILE_CSS)


@pytest.mark.parametrize("label", ["mobile", "editor"])
def test_no_active_rule_fills_surface0(label):
    """`:active` 只许改透明度/缩放，不许把底色改成 surface0 —— 点一下整块变色就是它。"""
    css = read(MOBILE_CSS) if label == "mobile" else editor_css_text()
    bad = re.findall(r":active[^{]*\{[^}]*background[^;}]*var\(--surface0\)", css)
    assert bad == []


def test_rename_input_is_underline_only():
    css = read(MOBILE_CSS)
    assert "border-bottom: 1px solid var(--surface1) !important" in css
    assert "background: transparent !important" in css
    assert ".p202-in:focus { outline: none; border-bottom-color: var(--blue-ink) !important" in css


def test_mode_tab_selected_has_no_fill():
    css = read_editor()
    assert "box-shadow: inset 0 -2px 0 var(--blue-ink)" in css
    block = re.search(r"\.m-modebar \.m-mode\.on \{([^}]*)\}", css).group(1)
    assert "background: transparent" in block
    assert "rgba(79, 140, 255" not in block
