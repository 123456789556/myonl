# -*- coding: utf-8 -*-
"""P293 契约：电脑端「协调性」不许再被压回竖排/裁切。

一批实测到的坏样子，全都不是审美口味，是「读不了」：
1. 角色页页头 280 宽时，「可选模式…」说明和 4 个按钮被压成一行一个字（竖排）；
2. 设置页在 1024×768 被搬进中间栏，压成 237×2937 的一条；
3. 预览栏 520 比编辑区还宽，编辑区里「角色 ID」输入框只剩 35px；
4. 预览栏收窄后「后续流程」6 个 chip 在 30px 定高里换行，末个被压成竖排「尾/声」；
5. 手机壳设置页 / UI 设计页顶部一条空底色 + 一条页头，两道缝。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "editor" / "editor.css").read_text(encoding="utf-8")
MOBILE = (ROOT / "editor" / "mobile.css").read_text(encoding="utf-8")
PRO = (ROOT / "editor" / "editor_pro.js").read_text(encoding="utf-8")


def test_页头说明宁可截断也不竖排():
    assert "text-overflow: ellipsis" in CSS
    assert ".cp-hint {" in CSS
    # 页头必须能换行、高度随内容（原来写死 34/36px，换行就被裁）
    assert "flex-wrap: wrap" in CSS
    assert ".cp-head { height: auto;" in CSS


def test_窄桌面设置页不搬进中间栏():
    assert 'window.innerWidth < 1360' in PRO
    assert 'classList.contains("m-shell")' in PRO
    # 遮罩模式必须还留着居中与限高（搬不走的时候靠这两条兜住）
    assert ".modal-mask {" in CSS and "max-height: calc(100vh - 48px)" in CSS


def test_窄桌面预览栏不抢编辑区的宽():
    assert "@media (max-width: 1320px)" in CSS
    assert "min(360px, var(--right-w, 520px))" in CSS
    # 素材面板必须跟预览栏同宽，否则贴右缘的死宽 300 会留一条 60px 缝，缝里露出被裁的预览文案
    assert "html:not(.m-shell) .asset-pane { width: min(360px, var(--right-w, 520px)); }" in CSS


def test_后续流程chip不缩不压():
    # 定高 30px 的条 + 6 个 chip 换行 → 末个 chip 被压成竖排；改成随内容高、可换行、chip 一律不缩
    assert ".flow-next { height: auto; min-height: 30px; flex-wrap: wrap;" in CSS
    assert ".flow-next .fn-targets { display: flex; flex-wrap: wrap;" in CSS
    assert ".flow-next .fn-targets .tgt { color: var(--green); padding: 1px 6px; border-radius: var(--r-xs); background: var(--surface0); margin-right: var(--sp-2); white-space: nowrap; flex-shrink: 0; }" in CSS


def test_手机壳设置页页头吃安全带():
    assert "html.m-shell .center-page:not(.scene-page):not(.mode-export) { padding-top: 0 !important; }" in MOBILE
    assert "calc(6px + var(--safe-top))" in MOBILE
