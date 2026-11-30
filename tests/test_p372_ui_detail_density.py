"""P372：竖屏进场景详情后收起顶部分镜条，把高度让给舞台和台词。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPORT = (ROOT / "editor/css/mobile/30-export.css").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_竖屏详情不再挂分镜条():
    assert "html.m-shell:not(.m-wide) .scene-page.m-detail .m-sf-strip { display: none; }" in EXPORT
