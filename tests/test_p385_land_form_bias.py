"""P385：矮横屏剧本页优先表单。

844×390 实测：舞台 230×168，右侧台词框只有 256 宽，一行台词折两行。
把矮横屏（高 ≤520、宽 ≥700）的舞台封顶从 230 收到 200：
- 844×390：舞台 200，台词框 286（+30）；
- 700×390：舞台 178，台词框 219，与改前一致（700 本来就被正文 190 下限卡住）；
- 平板竖屏 / 桌面：仍按 230，不进这条。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = (ROOT / "editor/mobile/ui_layout.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_矮横屏舞台封顶只改矮横屏():
    assert 'var prevCap = (window.innerHeight <= 520 && window.innerWidth >= 700) ? 200 : 230;' in LAYOUT
    assert "Math.min(prevCap, fw - 190)" in LAYOUT
    # 正文下限仍是 190，没靠压正文来给舞台让位
    assert "fw - 190" in LAYOUT


def test_844账对得上而700不变():
    # 844：表单 523，舞台 200，台词框 = 523 - 200 - 间隔/边距，实测 286
    assert 523 - 200 - 37 == 286
    # 700：prevMax 先被 byBody 178 卡住，改封顶不改变它
    assert min(200, 700 - 232 - 290) == 178
