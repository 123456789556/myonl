# -*- coding: utf-8 -*-
"""P287 契约：跨端同名作品后缀统一（backlog #27）。

规则收口在两处，必须逐字符一致：

- Python：``engine/naming.py`` 的 ``safe_name`` / ``unique_name``；
- JS 镜像：``editor/mobile/editor_export.js`` 的 P287 标记块（``myonlSafeName`` /
  ``myonlUniqueName``），挂在 ``window.MYONLNaming`` 上。

对拍口径：同一份基名 + 同一份已占用名集合，Python 与 JS 输出必须逐字符相同。
没装 node 时 JS 实跑部分 skip，源码级断言照跑（沿用 test_editor_lint_js 口径，
不假装通过）。

三条路径落点（详见 docs/P287-跨端同名后缀-规则.md）：
- 导入：手机 ``importProj`` / 桌面 ``importProjDesk``；
- 复制：手机 ``dupOne``；桌面 ``/api/duplicate``（P290 补，磁盘层 project_ops）；
- 改名：手机 ``renameProject``（撞名明确报错）；桌面 ``/api/project/rename``
  （P290 补，撞名默认硬报错，二次确认才递增后缀）。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
EXPORT_JS = ROOT / "editor" / "mobile" / "editor_export.js"
UI_LAYOUT_JS = ROOT / "editor" / "mobile" / "ui_layout.js"
EDITOR_PY = ROOT / "engine" / "editor.py"
NAMING_PY = ROOT / "engine" / "naming.py"

from engine.naming import safe_name, unique_name  # noqa: E402


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# 对拍用例：中文基名 / 全角括号 / 空格 / 斜杠 / 空串 / 纯空格 / 大小写撞名 /
# 连续冲突 / 空档（_2 被占而基名空闲）/ 超长名。
CASES: list[tuple[str, list[str]]] = [
    ("雨夜末班车", []),
    ("雨夜末班车", ["雨夜末班车"]),
    ("雨夜末班车", ["雨夜末班车", "雨夜末班车_2"]),
    ("雨夜", ["雨夜_2"]),
    ("我的作品 v1.0（2）", []),
    ("", []),
    ("   ", []),
    ("ABC", ["abc"]),
    ("导入的作品", ["导入的作品"]),
    ("雨/夜\\车", []),
    ("名字", ["名字_2"]),
    ("一二三四五六七八九十十一十二十三十四十五十六十七十八十九二十", []),
]

# 改名路径对拍：用户输入新名 + 已占用集合 → 二次确认递增后的最终名。
# 与复制同一套规则（先洗名再判重）；≥6 组，覆盖撞名顺延 / 全角符号 / 空名 / 大小写 / 斜杠。
RENAME_CASES: list[tuple[str, list[str]]] = [
    ("雨夜新名", []),
    ("第二部", ["第二部"]),
    ("我的作品 v1.0（2）", []),
    ("", []),
    ("ABC", ["abc"]),
    ("雨/夜\\车", []),
    ("  空格前后  ", []),
    ("一二三四五六七八九十十一十二十三十四十五十六十七十八十九二十", []),
    ("名字", ["名字", "名字_2"]),
]

# 一次 node 进程跑完所有用例：读 stdin 的 JSON，回 stdout 的 JSON。
RUNNER = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.env.MYONL_NAMING_JS, 'utf8');
const m = src.match(/\/\/ >>> P287 naming[\s\S]*?\/\/ <<< P287 naming/);
if (!m) { console.error('P287 naming block not found'); process.exit(2); }
const ctx = { window: {}, console };
vm.createContext(ctx);
vm.runInContext(m[0] +
  '\n;globalThis.MYONLNaming = { safeName: myonlSafeName, uniqueName: myonlUniqueName };',
  ctx, { filename: 'p287_naming.js' });
const N = ctx.MYONLNaming;
let raw = '';
process.stdin.on('data', d => raw += d);
process.stdin.on('end', () => {
  const cases = JSON.parse(raw);
  process.stdout.write(JSON.stringify(cases.map(c => N.uniqueName(c[0], c[1] || []))));
});
"""


def _js_unique(cases: list[tuple[str, list[str]]]) -> list[str]:
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node，跳过 JS 对拍")
    p = subprocess.run(
        [node, "-e", RUNNER],
        input=json.dumps([[b, t] for b, t in cases], ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", timeout=60,
        cwd=str(ROOT),
        env={**os.environ, "MYONL_NAMING_JS": str(EXPORT_JS), "PYTHONIOENCODING": "utf-8"},
    )
    assert p.returncode == 0, p.stderr[:800]
    return json.loads(p.stdout.strip())


# ---------- 1：Python 侧规则单测（硬编码期望） ----------

@pytest.mark.parametrize("base,taken,expected", [
    ("雨夜末班车", [], "雨夜末班车"),
    ("雨夜末班车", ["雨夜末班车"], "雨夜末班车_2"),
    ("雨夜末班车", ["雨夜末班车", "雨夜末班车_2"], "雨夜末班车_3"),
    ("雨夜", ["雨夜_2"], "雨夜"),                      # 空档保留，不重排已有编号
    ("", [], "导入的作品"),
    ("   ", [], "导入的作品"),
    ("ABC", ["abc"], "ABC_2"),                         # 大小写归一（Windows 目录不区分大小写）
    ("导入的作品", ["导入的作品"], "导入的作品_2"),
    ("雨/夜\\车", [], "雨_夜_车"),
    ("名字", ["名字_2"], "名字"),
    ("名字", ["名字（2）"], "名字"),                    # 旧库里的全角括号名洗后才参与判重
])
def test_unique_name_cases(base, taken, expected):
    assert unique_name(base, taken) == expected


@pytest.mark.parametrize("base,expected", [
    ("我的作品 v1.0（2）", "我的作品_v1_0_2"),
    ("  空格前后  ", "空格前后"),
    ("a/b:c*d?e", "a_b_c_d_e"),
])
def test_safe_name_cases(base, expected):
    assert safe_name(base) == expected


def test_safe_name_truncated_to_18():
    long = "一二三四五六七八九十十一十二十三十四十五十六十七十八十九二十"
    assert len(safe_name(long)) == 18
    assert safe_name(long) == long[:18]


def test_taken_washed_before_compare():
    # 旧数据里存的是全角括号名，洗名后与 `名字_2` 算撞名
    assert unique_name("名字_2", ["名字（2）"]) == "名字_2_2"


# ---------- 2：两端对拍（Python ↔ JS 镜像，逐字符相等） ----------

def test_parity_unique_name():
    py = [unique_name(b, t) for b, t in CASES]
    js = _js_unique(CASES)
    assert js == py, f"两端不一致：py={py} js={js}"


def test_parity_rename_path():
    """改名路径对拍：确认递增后的最终名，Python 与 JS 逐字符一致。"""
    py = [unique_name(b, t) for b, t in RENAME_CASES]
    js = _js_unique(RENAME_CASES)
    assert js == py, f"改名路径两端不一致：py={py} js={js}"


def test_parity_safe_name():
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node，跳过 JS 对拍")
    wash_cases = [b for b, _ in CASES] + ["  空格前后  ", "a/b:c*d?e"]
    runner = RUNNER.replace(
        "N.uniqueName(c[0], c[1] || [])", "N.safeName(c[0])")
    p = subprocess.run(
        [node, "-e", runner],
        input=json.dumps([[b] for b in wash_cases], ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", timeout=60,
        cwd=str(ROOT),
        env={**os.environ, "MYONL_NAMING_JS": str(EXPORT_JS), "PYTHONIOENCODING": "utf-8"},
    )
    assert p.returncode == 0, p.stderr[:800]
    js = json.loads(p.stdout.strip())
    py = [safe_name(b) for b in wash_cases]
    assert js == py, f"洗名两端不一致：py={py} js={js}"


# ---------- 3：三条路径落点（源码断言，规则不许被绕过） ----------

def _block(src: str, fn: str) -> str:
    m = re.search(rf"function {fn}\([^)]*\) \{{[\s\S]*?\n  \}}", src)
    assert m, f"找不到函数 {fn}"
    return m.group(0)


def test_import_mobile_uses_shared_rule():
    """手机单作品包导入：走共享 unique_name，不再写全角「（2）」循环。"""
    block = _block(read(EXPORT_JS), "importProj")
    assert "myonlUniqueName" in block
    # 旧的全角括号后缀循环（`"（" + i`）不许再出现
    assert '"（" + i' not in block


def test_import_desk_uses_safe_name_and_underscore_suffix():
    """桌面单作品包导入：先 safeName 洗名，重名走 `_2`…`_9` 让后端 400 兜底。"""
    block = _block(read(EXPORT_JS), "importProjDesk")
    assert "safeName" in block
    assert 'base + "_" + i' in block


def test_duplicate_uses_shared_rule():
    """复制作品：副本基名 `原名_副本`，撞名同样走 `_2` 后缀。"""
    block = _block(read(EXPORT_JS), "dupOne")
    assert "myonlUniqueName" in block
    assert "_副本" in block


def test_rename_rejects_conflict_without_suffix():
    """改名是用户显式输入：撞名明确报错，不偷偷加后缀（规则函数预留，不绕过）。"""
    block = _block(read(UI_LAYOUT_JS), "renameProject")
    assert "已经有同名作品了" in block
    assert "myonlUniqueName" not in block


def test_shared_rule_module_and_exposure_exist():
    """Python 模块与 JS 挂点都在，后续新入口直接复用，不许另写一套后缀。"""
    assert NAMING_PY.is_file()
    src = read(EXPORT_JS)
    assert "window.MYONLNaming" in src
    assert "myonlSafeName" in src and "myonlUniqueName" in src


def test_desktop_entries_use_shared_rule():
    """P290：桌面复制 / 改名入口已补；路由在 editor.py，处理体在 project_api.py，
    磁盘操作 project_ops，命名必须走共享 naming.py，不许在后端另写一套洗名或后缀。"""
    src = read(EDITOR_PY)
    assert "/api/duplicate" in src
    assert "/api/project/rename" in src
    api = (ROOT / "engine" / "project_api.py").read_text(encoding="utf-8")
    assert "project_ops.duplicate_project" in api
    assert "project_ops.rename_project" in api
    assert "naming.unique_name" in api and "naming.safe_name" in api
    ops = (ROOT / "engine" / "project_ops.py").read_text(encoding="utf-8")
    assert "naming.unique_name" in ops
    assert "naming.safe_name" in ops
