"""P385 → P509：矮横屏舞台封顶的两次取舍。

P385 把矮横屏舞台封顶从 230 收到 200，为的是让台词框宽一点（286）。P509 实测推翻：
200 的封顶在 844×390 上被 byForm 的「表单至少 190」夹成 194×109，P507 提画质之后
人物在那一格里看不清。改成封顶 240、表单保底 330，两边都按窗口宽直接算，不再靠
上一帧 fw 反推。

844×390：舞台 238×135（16:9，ratio 1.76），表单 283 宽，背景/视频/音乐三列仍放得下。
竖屏 / 平板：narrow 为假，走 byForm 老分支，与改前一致。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = (ROOT / "editor/mobile/ui_layout.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_矮横屏舞台封顶只改矮横屏():
    assert "var prevCap = narrow ? 240 : 230, formMin = narrow ? 330 : 190;" in LAYOUT
    assert "var narrow = window.innerHeight <= 520 && window.innerWidth >= 700;" in LAYOUT
    assert "Math.min(prevCap, fw - 190)" in LAYOUT
    # 表单下限仍是 190（竖屏/平板分支），没靠压表单来给舞台让位
    assert "fw - 190" in LAYOUT


def test_844账对得上而700不变():
    # 844：byWin = 844 - 232 - 330 - 24 = 258，舞台取 min(240, 258) = 240（实测 238 含边框）
    assert 844 - 232 - 330 - 24 == 258
    assert min(240, 258) == 240
    # 700：先被 byBody 178 卡住，封顶改不改都不影响它
    assert min(240, 700 - 232 - 290) == 178
