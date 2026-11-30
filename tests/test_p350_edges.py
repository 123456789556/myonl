from __future__ import annotations

import os
import subprocess
import sys

import pytest

from engine import editor_app, mobile_link, player_app

pytestmark = [pytest.mark.unit]


# ---- editor_app：纯判断 + 关闭确认 ----

def test_is_ascii():
    assert editor_app._is_ascii("C:/myonl_test") is True
    assert editor_app._is_ascii("D:/娱乐工作区") is False


def test_editor_bridge_dirty_flag():
    bridge = editor_app._EditorBridge()
    assert bridge.dirty is False
    assert bridge.set_dirty(True) is True
    assert bridge.dirty is True
    assert bridge.set_dirty(False) is True
    assert bridge.dirty is False


def test_closing_handler_cases():
    bridge = editor_app._EditorBridge()
    handler = editor_app.make_closing_handler(object(), bridge)
    assert handler() is True

    bridge.set_dirty(True)
    assert editor_app.make_closing_handler(object(), bridge)() is True

    class Win:
        def __init__(self, answer):
            self.answer = answer

        def create_confirmation_dialog(self, *_a):
            return self.answer

    assert editor_app.make_closing_handler(Win(False), bridge)() is False
    assert editor_app.make_closing_handler(Win(True), bridge)() is True

    class BadWin:
        def create_confirmation_dialog(self, *_a):
            raise RuntimeError("boom")

    assert editor_app.make_closing_handler(BadWin(), bridge)() is True


def test_resolve_project_prefers_explicit_and_direct_gal(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "script.gal").write_text("@label start\n", encoding="utf-8")
    assert editor_app._has_gal_direct(str(project)) is True
    assert editor_app._resolve_project(str(project)) == os.path.realpath(str(project))

    empty = tmp_path / "empty"
    empty.mkdir()
    assert editor_app._has_gal_direct(str(empty)) is False


def test_start_server_serves_editor_index(tmp_path):
    import urllib.request

    project = tmp_path / "proj"
    project.mkdir()
    (project / "script.gal").write_text("@label start\n你好\n", encoding="utf-8")
    srv, url = editor_app.start_server(str(project))
    try:
        with urllib.request.urlopen(url + "/", timeout=10) as resp:
            assert resp.status == 200
            assert b"MYONL" in resp.read()
    finally:
        srv.shutdown()
        srv.server_close()


# ---- player_app：入口分支 ----

def test_player_main_runs_from_game_root(tmp_path, monkeypatch):
    (tmp_path / "script.gal").write_text("@label start\n你好\n", encoding="utf-8")
    calls = []
    monkeypatch.setattr(player_app, "_game_root", lambda: str(tmp_path))
    monkeypatch.setattr("engine.demo.run", lambda *a, **k: calls.append((a, k)))
    assert player_app.main() == 0
    assert calls


def test_player_main_reports_missing_script(tmp_path, monkeypatch):
    monkeypatch.setattr(player_app, "_game_root", lambda: str(tmp_path))
    monkeypatch.setattr(player_app, "_fail", lambda _m: None)
    assert player_app.main() == 1


def test_player_main_reports_runtime_error(tmp_path, monkeypatch):
    (tmp_path / "script.gal").write_text("@label start\n你好\n", encoding="utf-8")
    monkeypatch.setattr(player_app, "_game_root", lambda: str(tmp_path))
    monkeypatch.setattr(player_app, "_fail", lambda _m: None)

    def boom(*_a, **_k):
        raise RuntimeError("坏了")

    monkeypatch.setattr("engine.demo.run", boom)
    assert player_app.main() == 2


def test_player_game_root_frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "game.exe"))
    assert player_app._game_root() == str(tmp_path)


# ---- mobile_link：adb 探测与推送 ----

def test_adb_path_from_env_hint(tmp_path, monkeypatch):
    adb = tmp_path / "adb.exe"
    adb.write_text("", encoding="utf-8")
    monkeypatch.setattr(mobile_link, "_ADB_HINTS", (str(adb),))
    assert mobile_link._adb_path() == str(adb)


def test_adb_state_without_adb(monkeypatch):
    monkeypatch.setattr(mobile_link, "_ADB_HINTS", ("",))
    monkeypatch.setattr(mobile_link.os.path, "isfile", lambda _p: False)
    monkeypatch.setattr(mobile_link.os.environ, "get", lambda *_a: "")
    state = mobile_link.adb_state()
    assert state["ok"] is False
    assert "没找到 adb" in state["message"]


def test_adb_state_parses_devices(monkeypatch):
    monkeypatch.setattr(mobile_link, "_adb_path", lambda: "adb")

    class Done:
        stdout = "List of devices attached\nABC123\tdevice\nXYZ\tunauthorized\n"

    monkeypatch.setattr(mobile_link.subprocess, "run", lambda *_a, **_k: Done())
    state = mobile_link.adb_state()
    assert state["ok"] is True
    assert state["devices"] == ["ABC123"]


def test_adb_push_missing_file(monkeypatch):
    monkeypatch.setattr(mobile_link, "adb_state", lambda: {"ok": False, "message": "没手机"})
    assert mobile_link.adb_push("no-such-file")["ok"] is False


def test_adb_push_success(tmp_path, monkeypatch):
    local = tmp_path / "game.html"
    local.write_text("x", encoding="utf-8")
    monkeypatch.setattr(mobile_link, "adb_state",
                        lambda: {"ok": True, "adb": "adb", "devices": ["ABC"]})

    class Done:
        returncode = 0
        stderr = ""

    monkeypatch.setattr(mobile_link.subprocess, "run", lambda *_a, **_k: Done())
    result = mobile_link.adb_push(str(local))
    assert result["ok"] is True
    assert result["remote"].endswith("game.html")
    assert result["bytes"] == 1
