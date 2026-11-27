# -*- coding: utf-8 -*-
"""P290 契约：桌面设置弹窗里的「存储方式」只读展示（backlog #28 收尾）。

规则收口在 ``editor/editor_utils.js`` 的 P290 标记块纯函数
``storageInfo(cfg)`` / ``storageInfoText(cfg)``：输入 ``/api/config`` 返回对象，
输出 ``{ root, status }`` 两段文案与整行展示文本；纯展示、不可编辑、不触发
任何写回接口。主脚本 ``editor_main.js`` 只在打开弹窗时调一次工具函数填值，
不往主文件里堆逻辑（守 P173 行数预算）。

三档期望（与界面文案一一对应，不许两端各写一套词）：

1. ``writable === true`` → 状态「可写」；`data_root` 非空显示真实路径；
2. ``writable === false`` → 状态「不可写：<fallback_reason>」，原因原文带出；
3. 字段缺失（``writable`` 既不是 ``true`` 也不是 ``false``，或 ``data_root`` 空）
   → 状态「未知（接口未返回）」，路径「未设置（用默认）」。

既有「自定义数据目录」输入框（``#setData``）是旧功能，本轮原样保留，
语义不改；本测试只断言只读新增块，不新增写回接口。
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
UTILS_JS = ROOT / "editor" / "editor_utils.js"
EDITOR_MAIN_JS = ROOT / "editor" / "editor_main.js"
INDEX_HTML = ROOT / "editor" / "index.html"

# 一次 node 进程跑完所有用例：读 stdin 的 JSON，回 stdout 的 JSON。
RUNNER = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.env.MYONL_STORAGE_JS, 'utf8');
const m = src.match(/\/\/ >>> P290 storage display[\s\S]*?\/\/ <<< P290 storage display/);
if (!m) { console.error('P290 storage block not found'); process.exit(2); }
const ctx = { console };
vm.createContext(ctx);
vm.runInContext(m[0] +
  '\n;globalThis.P290 = { info: storageInfo, text: storageInfoText };',
  ctx, { filename: 'p290_storage.js' });
const P = ctx.P290;
let raw = '';
process.stdin.on('data', d => raw += d);
process.stdin.on('end', () => {
  const cases = JSON.parse(raw);
  process.stdout.write(JSON.stringify(cases.map(c => ({
    info: P.info(c), text: P.text(c)
  }))));
});
"""


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _js(cases: list[dict]) -> list[dict]:
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node，跳过 JS 纯函数实跑")
    p = subprocess.run(
        [node, "-e", RUNNER],
        input=json.dumps(cases, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", timeout=60,
        cwd=str(ROOT),
        env={**os.environ, "MYONL_STORAGE_JS": str(UTILS_JS),
             "PYTHONIOENCODING": "utf-8"},
    )
    assert p.returncode == 0, p.stderr[:800]
    return json.loads(p.stdout.strip())


# ---------- 1：纯函数三档文案（JS 实跑，输入对象 → 输出字符串） ----------

CASES: list[dict] = [
    # 可写：真实路径 + 「可写」
    {"data_root": "D:/games/雨夜末班车", "writable": True,
     "fallback_reason": "", "storage_mode": "file"},
    # 不可写：原因原文带出，不改写
    {"data_root": "/data/assets", "writable": False,
     "fallback_reason": "目录没有写入权限：只读挂载"},
    # 字段缺失：路径与状态都如实标「未知/默认」，不假装可写
    {},
]


def test_writable_true_shows_path_and_ok():
    """writable:true → 路径原样，状态「可写」，整行两段都在。"""
    out = _js([CASES[0]])[0]
    assert out["info"]["root"] == "D:/games/雨夜末班车"
    assert out["info"]["status"] == "可写"
    assert out["text"] == "数据目录：D:/games/雨夜末班车；可写状态：可写"


def test_writable_false_shows_reason_verbatim():
    """writable:false + fallback_reason → 含原因原文，前缀「不可写：」。"""
    out = _js([CASES[1]])[0]
    assert out["info"]["root"] == "/data/assets"
    assert out["info"]["status"].startswith("不可写：")
    assert "目录没有写入权限：只读挂载" in out["info"]["status"]
    assert out["text"].endswith("不可写：目录没有写入权限：只读挂载")


def test_missing_fields_show_unknown():
    """字段缺失 → 路径「未设置（用默认）」，状态「未知（接口未返回）」。"""
    out = _js([CASES[2]])[0]
    assert out["info"]["root"] == "未设置（用默认）"
    assert out["info"]["status"] == "未知（接口未返回）"
    assert out["text"] == "数据目录：未设置（用默认）；可写状态：未知（接口未返回）"


def test_null_data_root_falls_back_to_default_text():
    """data_root 显式为 null / 空串 / 纯空白：都走「未设置（用默认）」。"""
    cases = [
        {"data_root": None, "writable": True},
        {"data_root": "   ", "writable": True},
    ]
    out = _js(cases)
    for item in out:
        assert item["info"]["root"] == "未设置（用默认）"


# ---------- 2：源码落点（只读新增块 + 旧输入框未动） ----------

def _block(src: str) -> str:
    m = re.search(r"// >>> P290 storage display[\s\S]*?// <<< P290 storage display", src)
    assert m, "editor_utils.js 找不到 P290 storage display 标记块"
    return m.group(0)


def test_pure_function_block_has_no_dom_or_writeback():
    """纯函数不许碰 DOM、不许发请求；文案拼装与界面解耦，可被无浏览器测试断言。"""
    block = _block(read(UTILS_JS))
    assert "storageInfo" in block
    assert "document." not in block
    assert "$(" not in block
    assert "fetch(" not in block
    assert "postJSON" not in block


def test_utils_exposes_storage_helpers():
    """工具函数挂到 MyonlEditorUtils，主脚本与后续新入口直接复用。"""
    src = read(UTILS_JS)
    assert "storageInfo, storageInfoText" in src


def test_readonly_element_exists_in_settings_modal():
    """弹窗里新增一个只读展示元素；不是 input/textarea/select，不可编辑。"""
    html = read(INDEX_HTML)
    assert '<div class="field-path" id="setStorageInfo"></div>' in html
    block = re.search(r'<div[^>]*id="setStorageInfo"[^>]*>(.*?)</div>', html, re.S)
    assert block and "<input" not in block.group(0)


def test_legacy_data_dir_input_is_untouched():
    """既有「自定义数据目录」输入框原样保留：元素、取值、保存读取都不改语义。"""
    html = read(INDEX_HTML)
    js = read(EDITOR_MAIN_JS)
    assert '<input id="setData"' in html
    # 保存逻辑仍读旧输入框；本轮没有为探测结论新造写回字段
    assert '$("setData").value.trim()' in js
    body = re.search(r"const body = \{project_root: project\};[\s\S]*?\}", js)
    assert body is not None
    assert "writable" not in body.group(0)
    assert "fallback_reason" not in body.group(0)


def test_main_script_only_wires_utils_call():
    """主脚本只调一次工具函数填值；P290 逻辑不留在主文件（守 P173 预算）。"""
    js = read(EDITOR_MAIN_JS)
    assert "MyonlEditorUtils.storageInfoText(editorCfg)" in js
    assert "P290 storage display" not in js
