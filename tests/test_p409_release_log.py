"""P409/P410：设置页「更新日志」——数据契约、显式边界与可重建生成物。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "sync_release_notes.py"
OUT = ROOT / "editor" / "release_notes.js"
RENDER = ROOT / "editor" / "mobile" / "release_log.js"
HOME = (ROOT / "editor" / "mobile" / "editor_home.js").read_text(encoding="utf-8")
INDEX = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "editor" / "css" / "mobile" / "45-release-log.css").read_text(encoding="utf-8")
EDITOR_PY = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")
BUILD = (ROOT / "tools" / "build_editor_single.py").read_text(encoding="utf-8")


def _tool():
    spec = importlib.util.spec_from_file_location("sync_release_notes_p409", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_数据文件与_CHANGELOG_同步():
    mod = _tool()
    payload = mod.build_payload()
    assert payload["releases"], "CHANGELOG 里没有现行版本线"
    assert payload["current_version"] == mod.current_version()
    assert payload["releases"][0]["version"] == payload["current_version"]
    assert OUT.read_text(encoding="utf-8") == mod.render_js(payload), (
        "release_notes.js 和 CHANGELOG 不同步；先跑 py -3 tools/sync_release_notes.py"
    )


def test_数据契约能撑住版本线切换():
    mod = _tool()
    payload = mod.build_payload()
    assert payload["schema_version"] == 1
    assert payload["line"] == payload["current_version"].split(".", 1)[0]
    versions = [n["version"] for n in payload["releases"]]
    assert len(versions) == len(set(versions)), "版本号不能重复"
    assert versions == sorted(
        versions, key=lambda v: tuple(int(x) for x in v.split(".")), reverse=True
    ), "更新日志必须按版本倒序"
    assert all(v.startswith(payload["line"] + ".") for v in versions)
    assert sum(1 for n in payload["releases"] if n["current"]) == 1
    for n in payload["releases"]:
        assert n["item_count"] == sum(len(s["items"]) for s in n["sections"])
        assert n["item_count"] >= 1, "空版本不能混进安装包"
        for section in n["sections"]:
            assert section["items"]
            for item in section["items"]:
                assert item["detail"].strip(), "每条都得有正文"
                assert "**" not in item["detail"]


def test_最新一版可读且不写死历史数字():
    mod = _tool()
    latest = mod.build_payload()["releases"][0]
    assert latest["current"] is True
    assert latest["date"] and len(latest["date"]) == 10
    assert latest["sections"], "最新一版至少要有 1 节"
    assert latest["item_count"] == sum(len(s["items"]) for s in latest["sections"])
    assert isinstance(latest["summary"], str)


def test_每个现行版本都有显式提取边界():
    mod = _tool()
    version = mod.current_version()
    line = version.split(".", 1)[0] + "."
    checked = 0
    for section in mod._sections(mod.CHANGELOG.read_text(encoding="utf-8")):
        if not section["version"].startswith(line):
            continue
        block, _ = mod._block(section)
        assert block, "app-log 区间不能为空"
        checked += 1
    assert checked == len(mod.build_payload()["releases"])


def test_缺标记和内部段落都会被拒绝():
    mod = _tool()
    no_marker = {"version": "002.000.000.000.001", "lines": ["- 一条改动。"]}
    with pytest.raises(SystemExit):
        mod._parse_block(no_marker)
    with_stop = {
        "version": "002.000.000.000.001",
        "lines": [
            mod.MARK_START,
            "- 一条改动。",
            "**验收数字**",
            mod.MARK_END,
        ],
    }
    with pytest.raises(SystemExit):
        mod._parse_block(with_stop)


def test_版本线切换不靠硬编码_001(tmp_path, monkeypatch):
    mod = _tool()
    changelog = tmp_path / "CHANGELOG.md"
    version = tmp_path / "_version.py"
    changelog.write_text(
        "## 2026-12-10 · v002.000.000.000.001\n\n"
        "**第二条版本线**\n\n"
        "%s\n- 第一条改动。\n%s\n" % (mod.MARK_START, mod.MARK_END),
        encoding="utf-8",
    )
    version.write_text('VERSION = "002.000.000.000.001"\n', encoding="utf-8")
    monkeypatch.setattr(mod, "CHANGELOG", changelog)
    monkeypatch.setattr(mod, "VERSION_FILE", version)
    payload = mod.build_payload()
    assert payload["line"] == "002"
    assert payload["releases"][0]["version"] == "002.000.000.000.001"


def test_分组标题不会丢条目():
    mod = _tool()
    grouped = {
        "version": "002.000.000.000.001",
        "lines": [
            mod.MARK_START,
            "### 新功能",
            "- 第一条改动。",
            "**修复**",
            "- 第二条改动。",
            mod.MARK_END,
        ],
    }
    parsed = mod._parse_block(grouped)
    assert [s["title"] for s in parsed["sections"]] == ["新功能", "修复"]
    assert parsed["item_count"] == 2


def test_版本没对齐会拒绝生成(tmp_path, monkeypatch):
    mod = _tool()
    version = tmp_path / "_version.py"
    version.write_text('VERSION = "001.000.000.000.008"\n', encoding="utf-8")
    monkeypatch.setattr(mod, "VERSION_FILE", version)
    with pytest.raises(SystemExit):
        mod.build_payload()


def test_check_能抓出过期生成物(tmp_path, monkeypatch):
    mod = _tool()
    out = tmp_path / "release_notes.js"
    monkeypatch.setattr(mod, "OUT", out)
    assert mod.main(["--check"]) == 1
    out.write_text(mod.render_js(mod.build_payload()), encoding="utf-8")
    assert mod.main(["--check"]) == 0


def test_生成器与渲染器职责分开():
    generated = OUT.read_text(encoding="utf-8")
    render = RENDER.read_text(encoding="utf-8")
    assert "window.MYONL_RELEASE_DATA" in generated
    assert "MYONL_RELEASE_DATA" in render and "schema_version" in render
    assert "这个包没带可读的更新日志数据" in render
    assert "这个包里的更新日志没有可读条目" in render
    assert "MYONLReleaseLogHtml" not in generated, "生成器不再吐页面代码"


def test_构建时自动重算更新日志():
    assert "sync_release_notes" in BUILD
    assert "sync_release_notes.main([])" in BUILD


def test_设置页有入口且进的是子页():
    assert 'id="mSetLog"' in HOME
    assert '<span>更新日志</span>' in HOME
    assert 'openSetSub("更新日志", releaseLogHtml())' in HOME
    assert "function releaseLogHtml()" in HOME
    assert "var verLabel = appVersion()" in HOME
    assert 'id="mSetLog"' in HOME and '"m-set-val"' in HOME


def test_日志页样式沿用中性灰阶():
    for cls in (
        ".m-log-card", ".m-log-v", ".m-log-date", ".m-log-count",
        ".m-log-cur", ".m-log-sum", ".m-log-sec", ".m-log-list", ".m-log-foot",
    ):
        assert cls in CSS, "更新日志缺样式：" + cls
    assert "#4f8cff" not in CSS, "不要拿亮蓝铺满"
    assert "var(--mantle)" in CSS and "var(--subtext1)" in CSS
    assert "background: var(--mantle)" in CSS


def test_脚本按_数据_渲染_设置页_顺序加载():
    data_at = INDEX.find('/release_notes.js?v=p410')
    render_at = INDEX.find('/release_log.js?v=p410')
    home_at = INDEX.find('/editor_home.js?v=p348')
    assert data_at != -1, "index.html 没加载 release_notes.js"
    assert render_at != -1, "index.html 没加载 release_log.js"
    assert home_at != -1
    assert data_at < render_at < home_at, "顺序必须是数据 → 渲染器 → 设置页"
    assert '"/release_notes.js"' in EDITOR_PY and '"_serve_js"' in EDITOR_PY
    assert '"/release_log.js"' in EDITOR_PY, "本地服务要能取到渲染器，否则只会走兜底"


