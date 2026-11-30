"""P353：最小真机矩阵的工具与判定口径。

这些不是“真机已跑过”的证据，只守住工具不会把未执行/缺证据的报告报成 PASS。
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "android_matrix.py"
DOC = ROOT / "docs" / "P353-真机矩阵-清单.md"


def _load():
    spec = importlib.util.spec_from_file_location("android_matrix", TOOL)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


M = _load()
pytestmark = [pytest.mark.unit]


def _run(tmp: Path, slot: str = "low", mode: str = "apk") -> Path:
    d = tmp / f"run-{slot}"
    d.mkdir()
    (d / "session.json").write_text(json.dumps({
        "slot": slot, "serial": "SERIAL-" + slot, "mode": mode,
        "pkg": "net.myonl.player", "url": "", "activity": "net.myonl.player/.MainActivity",
        "device": {"manufacturer": "Test", "model": "Phone", "android": "13",
                   "sdk": "33", "ram_gb": 4, "screen": "1080x2400"},
        "warnings": [], "started": "2026-11-30T12:00:00",
    }, ensure_ascii=False), encoding="utf-8")
    return d


def _snap(name: str, pss: int = 100000, gfx: dict | None = None, ime: bool = False,
          logs: list[str] | None = None) -> dict:
    return {"name": name, "png": name + ".png", "mem": {"pss_kb": pss},
            "gfx": gfx or {}, "ime": {"shown": ime}, "log_errors": logs or []}


def _write_snaps(d: Path, snaps: list[dict]) -> None:
    (d / "snapshots.jsonl").write_text(
        "\n".join(json.dumps(s, ensure_ascii=False) for s in snaps) + "\n", encoding="utf-8")


def test_five_cases_and_evidence_are_declared():
    assert set(M.CASES) == {"drawer", "back", "keyboard", "scroll", "memory"}
    assert M.REQUIRED_SNAPS["drawer"] == ("drawer-open", "drawer-rebound", "drawer-closed")
    assert M.REQUIRED_SNAPS["back"] == ("back-1", "back-2")
    assert M.REQUIRED_SNAPS["keyboard"] == ("keyboard-open", "keyboard-closed")
    assert M.REQUIRED_SNAPS["scroll"] == ("scroll-start", "scroll-end")
    assert M.REQUIRED_SNAPS["memory"] == ("memory-start", "memory-end")


def test_meminfo_parser_reads_total_pss():
    m = M.parse_meminfo("TOTAL PSS: 123456  TOTAL RSS: 200000  Java Heap: 4096")
    assert m["pss_kb"] == 123456
    assert m["java_heap_kb"] == 4096


def test_gfx_parser_reads_janky_and_p90():
    g = M.parse_gfx("Janky frames: 12 (10.5%)\n90th percentile: 16ms\nTotal frames rendered: 100")
    assert g == {"janky_frames": 12, "janky_pct": 10.5, "p90_ms": 16, "total_frames": 100}


def test_ime_parser_reads_input_shown():
    assert M.parse_ime("mInputShown=true")["shown"] is True
    assert M.parse_ime("mInputShown=false")["shown"] is False


def test_verdict_pass_refuses_without_all_evidence(tmp_path):
    d = _run(tmp_path)
    _write_snaps(d, [_snap("drawer-open")])
    with pytest.raises(SystemExit, match="缺证据快照"):
        M.cmd_verdict(type("A", (), {"run": str(d), "case": "drawer",
                                    "result": "pass", "note": ""})())


def test_back_pass_refuses_in_chrome_mode(tmp_path):
    d = _run(tmp_path, mode="chrome")
    _write_snaps(d, [_snap("back-1"), _snap("back-2")])
    with pytest.raises(SystemExit, match="只能在 APK 壳里判"):
        M.cmd_verdict(type("A", (), {"run": str(d), "case": "back",
                                    "result": "pass", "note": ""})())


def test_report_marks_missing_evidence_without_faking_pass(tmp_path):
    d = _run(tmp_path)
    _write_snaps(d, [_snap("drawer-open")])
    (d / "verdicts.json").write_text(json.dumps({
        "drawer": {"result": "pass", "note": "人工看的"},
        "back": {"result": "pass", "note": "人工看的"},
        "keyboard": {"result": "pass", "note": "人工看的"},
        "scroll": {"result": "pass", "note": "人工看的"},
        "memory": {"result": "pass", "note": "人工看的"},
    }), encoding="utf-8")
    ns = type("A", (), {"run": str(d), "mem_limit_mb": 30.0,
                        "janky_limit": 30.0, "p90_limit_ms": 32.0})()
    assert M.cmd_report(ns) == 1
    report = json.loads((d / "report.json").read_text(encoding="utf-8"))
    assert report["overall"] != "PASS"
    assert report["matrix_ready"] is False
    assert report["verdicts"]["drawer"]["result"] == "证据缺失"


def test_matrix_requires_both_slots_and_different_serial(tmp_path):
    low = _run(tmp_path, "low")
    main = _run(tmp_path, "main")
    for d in (low, main):
        (d / "report.json").write_text(json.dumps({
            "slot": d.name.split("-")[-1], "serial": "SAME", "mode": "apk",
            "device": {"model": "Phone"}, "overall": "PASS",
        }, ensure_ascii=False), encoding="utf-8")
    ns = type("A", (), {"low_run": str(low), "main_run": str(main), "out": str(tmp_path / "out")})()
    assert M.cmd_matrix(ns) == 1
    report = json.loads((tmp_path / "out" / "matrix-report.json").read_text(encoding="utf-8"))
    assert report["matrix_ready"] is False
    assert "同一台设备" in " ".join(report["problems"])


def test_matrix_doc_declares_current_blocked_state():
    assert DOC.is_file()
    text = DOC.read_text(encoding="utf-8")
    assert "真机证据：未采集" in text
    assert "low" in text and "main" in text
    assert "Chrome" in text and "不算" in text
