"""P350：把发行出口 mixin 的本地分支跑一遍（不装 PyInstaller、不签 APK）。"""
from __future__ import annotations

import io
import json
import threading
from pathlib import Path

import pytest

from engine.editor_release_api import ReleaseApiMixin

pytestmark = [pytest.mark.unit]


class FakeApp:
    def __init__(self, root: Path):
        self.root = root
        self.project_root = str(root / "proj")
        self.data_root = str(root)
        self.pack_jobs = {}
        self.pack_jobs_lock = threading.Lock()
        self.pack_build_lock = threading.Lock()

    def pack_root(self):
        return str(self.root)

    def pack_games_dir(self):
        return str(self.root / "games")


class FakeHandler(ReleaseApiMixin):
    def __init__(self, root: Path):
        self.root = root
        (root / "proj").mkdir(exist_ok=True)
        self.app = FakeApp(root)
        self.payload = {}
        self.responses = []
        self.headers = []
        self.wfile = io.BytesIO()

    def _read_json(self):
        return self.payload

    def _send_json(self, status, data):
        self.responses.append((status, data))

    def _current_project_root(self):
        return self.app.project_root

    def send_response(self, code):
        self.responses.append((code, None))

    def send_header(self, k, v):
        self.headers.append((k, v))

    def end_headers(self):
        pass


def _game(root: Path, name="demo", script=True) -> Path:
    g = root / "games" / name
    g.mkdir(parents=True)
    if script:
        (g / "script.gal").write_text("@label start\n你好\n", encoding="utf-8")
    return g


def test_pack_target_rejects_bad_names_and_accepts_game(tmp_path):
    h = FakeHandler(tmp_path)
    _game(tmp_path)
    assert h._pack_target("")[0] is None
    assert h._pack_target("../x")[0] is None
    assert h._pack_target("nope")[0] is None
    assert h._pack_target("demo")[0] is not None


def test_pack_profile_defaults_saves_and_versions(tmp_path):
    h = FakeHandler(tmp_path)
    _game(tmp_path)
    h._pack_profile_get(type("P", (), {"query": "project=demo"})())
    assert h.responses[-1][0] == 200
    assert h.responses[-1][1]["profile"]["game_name"] == "demo"

    h.payload = {"project": "demo", "profile": {"game_name": "新名字"}}
    h._pack_profile_save()
    assert h.responses[-1][0] == 200

    h._pack_version(type("P", (), {"query": "project=demo&bump=patch"})())
    assert h.responses[-1][0] == 200
    assert h.responses[-1][1]["version"]


def test_pack_projects_and_status(tmp_path):
    h = FakeHandler(tmp_path)
    _game(tmp_path)
    h._pack_projects()
    assert h.responses[-1][0] == 200
    assert h.responses[-1][1]["projects"]

    h._pack_status(type("P", (), {"query": "id=missing"})())
    assert h.responses[-1][0] == 404


def test_pack_build_rejects_bad_or_missing_profile(tmp_path):
    h = FakeHandler(tmp_path)
    _game(tmp_path, "demo")
    h.payload = {"project": "demo", "bump": "huge"}
    h._pack_build()
    assert h.responses[-1][0] == 400

    h.payload = {"project": "demo"}
    h._pack_build()
    assert h.responses[-1][0] == 400
    assert "打包配置不存在" in h.responses[-1][1]["message"]


def test_export_portable_writes_zip(tmp_path, monkeypatch):
    h = FakeHandler(tmp_path)
    (tmp_path / "dist" / "portable").mkdir(parents=True)
    out = tmp_path / "renpy-out"
    out.mkdir()
    (out / "a.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr("engine.portable.build_portable", lambda *a, **k: {
        "out": str(out),
        "stats": [{"engine": "json", "out": str(out), "instructions": "",
                   "images": 1, "missing": [], "unsupported": []}],
    })
    h.payload = {"engine": "json"}
    h._export_portable()
    assert h.responses[-1][0] == 200
    assert h.responses[-1][1]["items"][0]["zip"].endswith(".zip")


def test_export_single_passes_size_warning(tmp_path, monkeypatch):
    h = FakeHandler(tmp_path)
    monkeypatch.setattr("engine.webpack.build_single", lambda *a, **k: {
        "out": "x.html", "bytes": 1024, "instructions": "", "images": 1,
        "missing": [], "audio": 0, "saved": 0, "file_mb": 1,
        "file_warning": "大", "file_warning_level": "soft",
    })
    h.payload = {"title": "t"}
    h._export_single()
    assert h.responses[-1][0] == 200
    assert h.responses[-1][1]["file_warning"] == "大"
    assert h.responses[-1][1]["file_warning_level"] == "soft"


def test_export_apk_reports_missing_template(tmp_path, monkeypatch):
    h = FakeHandler(tmp_path)
    monkeypatch.setattr("engine.webpack.build_single", lambda *a, **k: {
        "out": "x.html", "bytes": 1, "instructions": "", "images": 0,
        "missing": [], "audio": 0, "saved": 0,
    })
    h.payload = {"title": "t"}
    h._export_apk()
    assert h.responses[-1][0] == 400
    assert "模板 APK" in h.responses[-1][1]["message"]


def test_serve_exports_and_signkey(tmp_path):
    h = FakeHandler(tmp_path)
    d = tmp_path / "dist"
    (d / "single").mkdir(parents=True)
    (d / "single" / "x.html").write_text("ok", encoding="utf-8")
    (d / "apk").mkdir()
    (d / "apk" / "x.apk").write_bytes(b"apk")
    (d / "portable").mkdir()
    (d / "portable" / "x.zip").write_bytes(b"zip")

    h._serve_single_file("/single-file/x.html")
    assert h.responses[-1][0] == 200
    h._serve_apk_file("/apk-file/x.apk")
    assert h.responses[-1][0] == 200
    h._serve_portable_file("/portable-file/x.zip")
    assert h.responses[-1][0] == 200
    h._serve_template_apk()
    assert h.responses[-1][0] == 404
    h._serve_signkey()
    assert h.responses[-1][0] == 404
