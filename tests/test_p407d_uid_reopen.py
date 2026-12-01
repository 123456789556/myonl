# -*- coding: utf-8 -*-
"""P407d：外观页二次打开灰屏、预览默认宽度、安卓返回逐层退。

这三条都踩过实际状态：
1. closePage 用 modal 换掉占位 span 后，span 从 DOM 消失；下一次 openPage 在 mask 里
   找不到 modal，直接 return，遮罩却亮着，页面不打开——外观第二次打开就是灰屏。
2. 预览默认 180 太窄，台词/选项挤成三行；拖拽上限只看宽度，700×360 拉到 330 会顶到状态栏。
3. 分组二级页开着时安卓返回直接回工作台，整页外观开着时返回也回工作台；应先退分组、再关页。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
PRO = (ROOT / "editor" / "editor_pro.js").read_text(encoding="utf-8")
UI = (ROOT / "editor" / "editor_uidesign.js").read_text(encoding="utf-8")
HOME = (ROOT / "editor" / "mobile" / "editor_home.js").read_text(encoding="utf-8")
CSS = (ROOT / "editor" / "css" / "mobile" / "20-home.css").read_text(encoding="utf-8")


def test_占位被换掉后下次打开补回来():
    assert "if (old.ph && !old.ph.parentNode) old.mask.appendChild(old.ph);" in PRO
    assert "var modal = h.modal || h.mask.querySelector(\".modal\");" in PRO
    assert "HOSTS[maskId] = { mask: mask, ph: ph, modal: mask.querySelector(\".modal\") };" in PRO


def test_关整页先把分组搬回原处():
    assert "if (window.MYONLMobile && document.querySelector(\".m-subpage.on\"))" in PRO
    assert "MYONLMobile.closeGroup();" in PRO


def test_安卓返回先退分组再关页():
    assert "document.querySelector(\".m-subpage.on\") && window.MYONLMobile" in HOME
    assert "document.querySelector(\".center-page.uid-page.open\")" in HOME


def test_横屏预览默认二百六并可拖到三百三():
    assert "var(--m-pv-w, 260px)" in CSS
    assert "Math.max(180, uidMpvFrom.w + uidMpvFrom.x - e.clientX)" in UI
    assert "Math.min(330," in UI
    assert "window.innerHeight - 206" in UI
    assert "max-width: min(330px, calc((100dvh - 206px) * 16 / 9))" in CSS


def test_握把常驻可见():
    assert "width: 7px; height: 44px" in CSS
    assert "repeating-linear-gradient(180deg" in CSS


def test_先开页再等接口():
    assert "if (modal) modal.style.display = \"flex\";" in UI
    # 不能退回“fetch 完才第一次开页”的写法：那会在慢接口时表现为灰屏/假死
    assert UI.index("if (modal) modal.style.display") < UI.index("await fetch(\"/api/ui-design\")")
