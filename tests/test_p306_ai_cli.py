"""P306：给 AI / 脚本的机器接入口（tools/myonl_cli.py）。

断言的不是「命令能跑」，而是四条产品约束：
1. inspect 只给摘要，不吐全篇正文（token 要省）；
2. 改剧本按「幕内第几行」，只动那一行，别整篇重写；
3. 错误是机器码 + 退出码，AI 不用猜；
4. stdout 是纯 JSON（pygame 那句支持提示不许混进来）。
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

REPO = Path(__file__).resolve().parents[1]
CLI = REPO / "tools" / "myonl_cli.py"

SCRIPT = """@label 开场
@bg 教室
@character 林晚 #aaccff
@ 放学后的教室只剩两个人。
@ 林晚 第一句。
@ 林晚 第二句。

@label 教室
@set 分数 = 0
@ 林晚 第三句。
@jump 结局

@label 结局
@ 林晚 完。
@end

# 文件尾巴的说明注释，不属于任何一幕
"""


def _run(*args: str, cwd: Path | None = None) -> tuple[dict, int, str]:
    proc = subprocess.run(
        [sys.executable, str(CLI), *args], capture_output=True, text=True,
        encoding="utf-8", cwd=str(cwd or REPO))
    out = proc.stdout.strip()
    data = json.loads(out) if out else {}
    return data, proc.returncode, proc.stdout + proc.stderr


def _project(tmp_path: Path) -> Path:
    p = tmp_path / "demo"
    (p / "assets").mkdir(parents=True)
    (p / "script.gal").write_text(SCRIPT, encoding="utf-8")
    (p / "config.json").write_text(
        json.dumps({"window_title": "机器接口测试"}, ensure_ascii=False), encoding="utf-8")
    return p


def test_inspect_is_a_digest_not_the_whole_script(tmp_path):
    p = _project(tmp_path)
    data, code, raw = _run("inspect", "--project", str(p))
    assert code == 0 and data["ok"]
    assert data["labels"] == ["开场", "教室", "结局"]
    assert data["characters"] == ["林晚"] and data["variables"] == ["分数"]
    assert all("放学后" not in c for c in data["characters"]), "旁白整句被当成角色名了"
    assert "第一句" not in raw, "摘要里不该出现台词正文"
    assert len(raw) < 1000, f"摘要太胖了：{len(raw)} 字符"


def test_scene_text_only_returns_that_scene(tmp_path):
    p = _project(tmp_path)
    data, code, raw = _run("scene", "text", "--project", str(p), "--scene", "教室")
    assert code == 0 and data["ok"]
    assert "第三句" in data["text"]
    assert "第一句" not in raw and "完。" not in data["text"]


def test_line_set_touches_only_the_target_line(tmp_path):
    p = _project(tmp_path)
    before = (p / "script.gal").read_text(encoding="utf-8").splitlines()
    data, code, _ = _run("line", "set", "--project", str(p), "--scene", "教室",
                         "--n", "2", "--text", "@ 林晚 第三句（改过）。")
    after = (p / "script.gal").read_text(encoding="utf-8").splitlines()
    assert code == 0 and data["before"] == "@ 林晚 第三句。"
    assert len(before) == len(after), "改一行不该改行数"
    changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
    assert len(changed) == 1, f"动了不止一行：{changed}"


def test_line_out_of_range_is_a_machine_error(tmp_path):
    p = _project(tmp_path)
    data, code, _ = _run("line", "set", "--project", str(p), "--scene", "教室",
                         "--n", "99", "--text", "x")
    assert code == 1
    assert data["ok"] is False and data["code"] == "LINE_OUT_OF_RANGE"
    assert data["lines"] >= 1


def test_unknown_scene_lists_candidates(tmp_path):
    p = _project(tmp_path)
    data, code, _ = _run("line", "list", "--project", str(p), "--scene", "不存在的幕")
    assert code == 1 and data["code"] == "SCENE_NOT_FOUND"
    assert data["scenes"] == ["开场", "教室", "结局"]


def test_scene_add_lands_before_the_file_footer(tmp_path):
    p = _project(tmp_path)
    data, code, _ = _run("scene", "add", "--project", str(p), "--label", "新幕",
                         "--text", "@ 林晚 新的一段。")
    assert code == 0 and data["ok"]
    text = (p / "script.gal").read_text(encoding="utf-8")
    assert "@label 新幕" in text
    assert text.index("@label 新幕") < text.index("# 文件尾巴"), \
        "新幕要塞在正文里，不能掉到文件尾巴注释后面"
    assert data["note"], "要提醒作者还得自己接 @jump"


def test_stdout_is_pure_json_even_when_packaging(tmp_path):
    p = _project(tmp_path)
    data, code, raw = _run("check", "--project", str(p))
    assert code == 0, raw
    assert data["ok"] is True and "missing" in data
    first = raw.strip().splitlines()[0]
    assert first.startswith("{") and first.endswith("}"), f"stdout 混进了别的输出：{raw[:80]}"


def test_library_list_reads_phone_export_without_writing(tmp_path):
    lib = {"myonl": "lib", "v": 3, "projects": [
        {"name": "手机上的作品", "text": "@label a\n@ 林晚 嗨。\n"},
    ], "assets": {"a": "data:image/png;base64,AA=="}, "audio": {}, "movies": {},
        "kinds": {"a": "image"}}
    f = tmp_path / "myonl-作品库.json"
    f.write_text(json.dumps(lib, ensure_ascii=False), encoding="utf-8")
    before = f.read_text(encoding="utf-8")
    data, code, _ = _run("library", "list", "--file", str(f))
    assert code == 0 and data["ok"]
    assert data["projects"][0]["name"] == "手机上的作品"
    assert data["assets"] == 1
    assert f.read_text(encoding="utf-8") == before, "library 只读，不许改文件"


def test_library_roundtrip_keeps_script_and_assets(tmp_path):
    """手机 → 电脑 → 手机，剧本和素材字节都不能变，否则「接着改」是假的。"""
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA"
        "hKmMIQAAAABJRU5ErkJggg==")
    script = "@label 开场\n@ 林晚 嗨。\n@end\n"
    lib = {"myonl": "lib", "v": 3,
           "projects": [{"name": "手机作品", "text": script, "ctime": 1, "mtime": 2}],
           "assets": {"bg_教室": "data:image/png;base64," + base64.b64encode(png).decode()},
           "audio": {}, "movies": {}, "kinds": {"bg_教室": "image"}}
    src = tmp_path / "lib.json"
    src.write_text(json.dumps(lib, ensure_ascii=False), encoding="utf-8")

    out = tmp_path / "proj"
    data, code, _ = _run("library", "unpack", "--file", str(src), "--out", str(out))
    assert code == 0 and data["media_files"] == 1
    proj = out / "手机作品"
    assert (proj / "script.gal").read_text(encoding="utf-8") == script
    assert (proj / "images" / "bg_教室.png").read_bytes() == png

    back = tmp_path / "back.json"
    data, code, _ = _run("library", "pack", "--project", str(proj), "--out", str(back))
    assert code == 0 and data["assets"] == 1
    lib2 = json.loads(back.read_text(encoding="utf-8"))
    assert lib2["projects"][0]["text"] == script
    assert base64.b64decode(lib2["assets"]["bg_教室"].split(",", 1)[1]) == png
