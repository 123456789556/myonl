# -*- coding: utf-8 -*-
"""P283：v1.3 这批收口的契约（只看源码，跑得动的行为在 shot_baseline / 探针里）。

为什么这条测试存在：
    `.sf-pcmd`（演出卡的「命令原文」那一行）以前只在新增加或删掉一张卡时重画，
    改完秒数、换完方向，下面那行还是旧字 —— 用户看到的是「我改了但它没生效」。
    这种「静默不一致」pytest 抓不到（没有 JS 测试台），只能钉住源码里的接线点，
    再让 shot_baseline 盯住像素，两边合起来才算管住。

第二条钉住 768 竖屏那个 16px：`.sf-stage` 的高度是 `padding-bottom: 36%` 撑的，
而封顶写在外层 `.sf-stage-wrap` 的 `max-height: 170px` 上 —— padding 不受 max-height 管，
实测 510 宽时舞台 186、wrap 170，多出的 16px 压住「台词」小标。
    P283 把封顶落到 padding 自己身上（`min(36%, 170px)`），两边同时成立。
"""
from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]


def test_演出卡命令原文随输入刷新():
    src = (ROOT / "editor/editor_perf.js").read_text(encoding="utf-8")
    assert 'document.addEventListener("input", onEdit, true)' in src, "没接 input 事件，改参数后命令原文不会变"
    assert 'document.addEventListener("change", onEdit, true)' in src, "下拉框（方向/参数/缓动）走 change，不接就还是旧字"
    assert "read(card, { perf: [] })[0]" in src, "回显必须读这张卡自己的 DOM，不能读整块面板（会把别的卡也读进来）"
    assert 'host.matches && host.matches(".sf-perf")' in src, "read() 要认「传进来就是一张卡」这种用法"


def test_舞台默认16比9不再封170():
    src = (ROOT / "editor/ui-fix.css").read_text(encoding="utf-8")
    assert "padding-bottom: var(--sf-pad, 56.25%)" in src, "P396：默认必须回 16:9，不能再用 36% 的宽扁兜底"
    assert "min(var(--sf-pad" not in src, "170px 封顶会把 364 宽的舞台压回 2.14:1，画面继续被裁"
    banned = "#scenePage .sf-stage-wrap { width: 100%; max-width: 100%; box-sizing: border-box; max-height: 170px; }"
    assert banned not in src, "wrap 的 max-height 又回来了 —— 它管不住 padding 撑出来的高度"


def test_像素基线脚本在且四个视口():
    script = ROOT / "tools/ui_probe/shot_baseline.py"
    assert script.is_file(), "像素基线脚本没了，界面回退又只能靠人眼"
    src = script.read_text(encoding="utf-8")
    for tag in ("m390", "l844", "t768", "d1280"):
        assert tag in src, "视口 %s 不在基线里" % tag
    assert (ROOT / "tools/ui_probe/baseline").is_dir(), "基线图目录不在（跑一次 --update）"
