"""P409：设置页「更新日志」——数据从 CHANGELOG 生成，页面随包离线走。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "sync_release_notes.py"
OUT = ROOT / "editor" / "release_notes.js"
HOME = (ROOT / "editor" / "mobile" / "editor_home.js").read_text(encoding="utf-8")
INDEX = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "editor" / "css" / "mobile" / "45-release-log.css").read_text(encoding="utf-8")
EDITOR_PY = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")


def _tool():
    spec = importlib.util.spec_from_file_location("sync_release_notes_p409", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_数据文件与_CHANGELOG_同步():
    mod = _tool()
    notes = mod.build_notes()
    assert notes, "CHANGELOG 里没有现行版本线"
    assert notes[0]["version"] == mod.current_version(), "最新一版必须是当前 VERSION"
    assert notes[0]["current"] is True
    assert OUT.read_text(encoding="utf-8") == mod.render_js(notes), (
        "release_notes.js 和 CHANGELOG 不同步；先跑 py -3 tools/sync_release_notes.py"
    )


def test_最新一版有可读的改动点():
    mod = _tool()
    latest = mod.build_notes()[0]
    assert latest["version"] == "001.000.000.007"
    assert latest["date"] == "2026-12-02"
    assert len(latest["items"]) == 5, "007 的 CHANGELOG 写了 5 个改动点"
    for item in latest["items"]:
        assert item["d"], "每条都得有正文，不能只留一个标题"
    assert latest["items"][0]["t"] == "外观页按作品真实画布预览"


def test_设置页有入口且进的是子页():
    assert 'id="mSetLog"' in HOME
    assert '<span>更新日志</span>' in HOME
    assert 'openSetSub("更新日志", releaseLogHtml())' in HOME
    assert "function releaseLogHtml()" in HOME
    # 当前版本显示在入口右侧，不点进去也知道是哪版
    assert "var verLabel = appVersion()" in HOME
    assert 'id="mSetLog"' in HOME and '"m-set-val"' in HOME


def test_日志页样式沿用中性灰阶():
    for cls in (".m-log-card", ".m-log-v", ".m-log-date", ".m-log-cur", ".m-log-list", ".m-log-foot"):
        assert cls in CSS, "更新日志缺样式：" + cls
    assert "#4f8cff" not in CSS, "不要拿亮蓝铺满"
    assert "var(--mantle)" in CSS and "var(--subtext1)" in CSS
    # 卡片必须能在浅色/深色两套 token 下都活
    assert "background: var(--mantle)" in CSS


def test_脚本在设置页之前加载():
    data_at = INDEX.find('/release_notes.js?v=p409')
    home_at = INDEX.find('/editor_home.js?v=p348')
    assert data_at != -1, "index.html 没加载 release_notes.js"
    assert home_at != -1
    assert data_at < home_at, "更新日志数据必须先于设置页脚本加载"
    assert '"/release_notes.js"' in EDITOR_PY and '"_serve_js"' in EDITOR_PY, (
        "本地服务要能取到 release_notes.js，否则设置页只能显示“这个包没带数据”"
    )
