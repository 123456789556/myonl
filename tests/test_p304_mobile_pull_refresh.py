# -*- coding: utf-8 -*-
"""P304 契约：手机端作品列表「下拉刷新」。

作品列表是最常打开的一页，之前只有杀进程重进才看得到别处新建的作品
（手机是主场，这一步缺失很难受）。本轮补上下拉刷新，规矩写死在这里：

- 只在列表滚到顶（`scrollTop` 为 0）时接管单指下拉，别的时候不抢手势；
- 阈值 64px、跟手位移最多 72px，不触发 200ms 内回弹；
- 触发时只震一次 8ms；
- 刷新复用同一个读库函数（`loadHome`），不另写一份读库逻辑；
- 提示是一行纯文字，不铺底、不描边（用户反复否过灰块和灰罩）。
"""
from pathlib import Path

from tests._editor_css import editor_css_text

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "editor" / "mobile" / "editor_home.js").read_text(encoding="utf-8")
CSS = editor_css_text()


def test_list_only_takes_over_at_top():
    assert 'list.scrollTop > 0' in JS, "不在顶部就交还给滚动"
    assert 'e.touches.length !== 1' in JS, "多指手势不接管"
    assert '{ passive: false }' in JS, "下拉要 preventDefault 才压得住橡皮筋"


def test_threshold_and_cap():
    assert "TRIGGER = 64" in JS
    assert "MAX = 72" in JS
    assert "Math.min(MAX, dy * 0.7)" in JS, "跟手距离要有上限，不能把列表拽出屏"


def test_haptic_is_single_short_pulse():
    assert JS.count("navigator.vibrate(8)") == 1


def test_refresh_reuses_the_same_loader():
    assert "function loadHome(fromPull)" in JS
    assert "homeReload = loadHome" in JS
    assert "homeReload(true)" in JS, "下拉走同一个读库函数，不另写一份"


def test_hint_is_plain_text_not_a_bar():
    assert ".m-pull-hint" in CSS
    assert "background" not in CSS.split(".m-pull-hint")[1].split("}")[0], "提示条不许铺底"
    assert '>下拉刷新<' in JS


def test_desktop_untouched():
    # 这层只在手机壳里建（layer 是 .m-home）；桌面没有 mHomeList，逻辑自然不生效
    assert 'var list = $("mHomeList"), hint = $("mPullHint"), home = layer;' in JS
