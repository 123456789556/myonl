"""P288 契约：存储方式改成可写文件（backlog #28）。

覆盖：
1. 真写/真读：data_root 落 .editor_config.json，新建 App 实例（重启口径）仍生效；
2. 写入失败退化：探测抛 PermissionError 时不崩，writable=False、storage_mode=browser、带原因；
3. 手机适配层：gal_offline.js 的 /api/config 如实返回 browser/不可写 + 原因，不留旧的纯假值返回；
4. 界面不写死：editor_home.js 两个子页改成渲染函数，打开时拉 /api/config；
5. 向后兼容：老字段 project_root/data_root/default_data_root/custom_data_root/config_path 一个不少。
"""
import json
import re
from pathlib import Path

import pytest

from engine import editor as editor_mod
from engine.editor import EditorApp

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
OFFLINE_JS = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")
HOME_JS = (ROOT / "editor" / "mobile" / "editor_home.js").read_text(encoding="utf-8")

OLD_FIELDS = ("project_root", "data_root", "default_data_root", "custom_data_root", "config_path")


def test_config_persists_across_restart(tmp_path):
    """真写真读：data_root 落 .editor_config.json，重启（新 App 实例）仍生效。"""
    data_dir = tmp_path / "assets"
    data_dir.mkdir()
    app = EditorApp(str(tmp_path))
    res = app.apply_config(data_root=str(data_dir))
    assert res["ok"] is True
    info = app.config_info()
    assert Path(info["config_path"]) == tmp_path / ".editor_config.json"
    assert Path(info["data_root"]) == data_dir

    # 重启口径：新建一个 App 实例，配置必须从文件读回来
    again = EditorApp(str(tmp_path))
    assert Path(again.data_root) == data_dir
    saved = json.loads((tmp_path / ".editor_config.json").read_text(encoding="utf-8"))
    assert Path(saved["data_root"]) == data_dir


def test_normal_dir_is_probed_writable(tmp_path):
    """正常目录：运行时探测为可写，storage_mode=file，原因留空。"""
    app = EditorApp(str(tmp_path))
    info = app.config_info()
    assert info["writable"] is True
    assert info["storage_mode"] == "file"
    assert info["fallback_reason"] == ""


def test_probe_failure_falls_back_without_crash(tmp_path, monkeypatch):
    """写入失败（只读/ACL/盘满落到 OSError）：退回 browser，不抛异常、不崩，老字段仍在。"""
    def _denied(*a, **kw):
        raise PermissionError(13, "拒绝访问")

    monkeypatch.setattr(editor_mod.tempfile, "mkstemp", _denied)
    app = EditorApp(str(tmp_path))
    info = app.config_info()  # 不许抛异常
    assert info["writable"] is False
    assert info["storage_mode"] == "browser"
    assert info["fallback_reason"]  # 必须带上可给作者看的中文原因
    for key in OLD_FIELDS:
        assert key in info, f"退化路径下老字段 {key} 丢了"

    ok, reason = editor_mod._probe_dir_writable(str(tmp_path))
    assert ok is False and reason


def test_config_keeps_old_fields(tmp_path):
    """向后兼容：/api/config 老字段一个都不许少。"""
    app = EditorApp(str(tmp_path))
    info = app.config_info()
    for key in OLD_FIELDS:
        assert key in info, f"老字段 {key} 丢了"
    assert "auto_insert" in info


def _offline_config_block():
    m = re.search(r'ROUTES\["GET /api/config"\][\s\S]*?\n  \};', OFFLINE_JS)
    assert m, "gal_offline.js 找不到 GET /api/config 路由"
    return m.group(0)


def test_mobile_offline_config_is_honest():
    """手机端如实声明退化路径：browser / 不可写 / 带非空原因。"""
    block = _offline_config_block()
    assert "storage_mode: \"browser\"" in block
    assert "writable: false" in block
    assert re.search(r'fallback_reason:\s*"[^"]+"', block)


def test_mobile_offline_has_no_legacy_fake_only_return():
    """旧返回：只有「浏览器本地」假值、没有 storage_mode 探测字段 —— 不允许再存在。"""
    block = _offline_config_block()
    assert "storage_mode" in block, "手机端 /api/config 缺 storage_mode"
    assert "writable" in block


def test_home_subpages_render_from_config():
    """界面：存储方式/数据位置子页是渲染函数，打开时拉 /api/config，不再是静态写死串。"""
    assert "var SUB_STORAGE =" not in HOME_JS
    assert "var SUB_PLACE =" not in HOME_JS
    assert "function storageHtml(" in HOME_JS
    assert "function placeHtml(" in HOME_JS
    assert 'fetch("/api/config")' in HOME_JS
