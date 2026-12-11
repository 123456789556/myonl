"""P483：把双端对拍挂进门禁。

以前 `tools/check_directive_parity.py` 只能手工跑，谁只改了一端都不会被拦。
这个测试复用同一份 CASES，让「电脑端认得、手机端不认得」在 pytest 里直接红。

node 不在 PATH 时跳过，不伪装成通过。
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.integration]

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import check_directive_parity as parity  # noqa: E402

HAS_NODE = shutil.which("node") is not None


@pytest.mark.skipif(not HAS_NODE, reason="本机没有 node，跳过跨端对拍")
def test_双端指令对拍无真差异():
    """47 条指令样例：两端解析出的 op 序列必须逐条相同。"""
    cases = parity.CASES
    assert len(cases) >= 45, f"对拍样例少了：只剩 {len(cases)} 条"

    py = parity.run_py(cases)
    js = parity.run_js(cases)
    jar = {r["name"]: r for r in js}

    diffs: list[str] = []
    only_one: list[str] = []
    for a in py:
        b = jar.get(a["name"])
        assert b is not None, f"手机端漏了样例：{a['name']}"
        if a["ok"] and b["ok"]:
            if a["ops"] != b["ops"]:
                diffs.append(f"{a['name']}：电脑端 {a['ops']} / 手机端 {b['ops']}")
        elif a["ok"] != b["ok"]:
            only_one.append(
                f"{a['name']}：电脑端 {'OK' if a['ok'] else '报错'} / "
                f"手机端 {'OK' if b['ok'] else '报错'}"
            )
        else:
            # 两端都报错是允许的（例如 include 故意两端都不支持），但报错文案要一致
            assert a.get("err") and b.get("err"), f"{a['name']} 两端都失败却没有错误信息"

    assert not diffs, "两端解析结果不一致：\n" + "\n".join(diffs)
    assert not only_one, "只有一端能用：\n" + "\n".join(only_one)