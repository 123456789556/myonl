# -*- coding: utf-8 -*-
"""P356：手机端两个入口的真问题。

P355 把首屏修到真台词后，继续逐页看真实网页，发现两处入口坏点：
1. 手机壳在 Python 后端下点「新建项目」会先切进编辑器，再弹桌面新建弹窗；
   取消后人留在空编辑器里。手机壳应始终走自己的命名弹层。
2. 场景详情页竖屏把 `⋯` 一起藏了，新建 / 复制 / 删除 / 重命名全没有入口；
   横屏菜单 350px 高、底边超出 390 视口 11px，最后一项点不到。
"""
from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def test_手机壳新建作品不再切编辑器弹桌面窗():
    home = _read("editor/mobile/editor_home.js")
    assert 'window.__MYONL_OFFLINE || document.documentElement.classList.contains("m-shell")' in home


def test_场景详情竖屏保留更多动作():
    css = _read("editor/css/mobile/30-export.css")
    assert ".scene-page.m-detail .scn-extra,\n  .scene-page.m-detail #sceneAdd { display: none !important; }" in css
    assert ".scene-page .scn-more { display: inline-flex" in css
    assert ".scene-page .scn-more { display: inline-flex; align-items: center; justify-content: center; width: 44px" in css
    assert css.count("width: 44px; padding: 0; font-size: 17px; line-height: 1;") == 2


def test_场景更多菜单横屏不超出视口且可滚动():
    css = _read("editor/css/mobile/30-export.css")
    assert "max-height: calc(100vh - 112px); overflow-y: auto;" in css
