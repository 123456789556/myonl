"""P494：UI 模板机制——内置多套 + 项目内自定义模板（ui_skins/）。

覆盖：
1. 内置多一套「青瓷」（qingci，P495 换掉了 P494 的夜场金），四段齐全；
2. <项目>/ui_skins/<名字>.json 就是一套自定义模板，catalog 能看到、能套用；
3. config.load 展开时会去项目里找自定义模板（不是只认内置）；
4. 自定义与内置同名时自定义优先；
5. 坏文件 / 不是模板的 json 静默跳过，不炸；
6. export_template 导出的文件能直接放进别的项目用。
"""
from __future__ import annotations

import json
import os

import pytest

from engine import config as config_mod
from engine import uiskins

pytestmark = [pytest.mark.unit]


def _write_project(tmp_path, config: dict) -> str:
    root = tmp_path / "作品"
    root.mkdir()
    (root / "config.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    return str(root)


def _write_skin(root: str, name: str, patch: dict) -> str:
    folder = os.path.join(root, uiskins.CUSTOM_DIR)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(patch, f, ensure_ascii=False)
    return path


def test_内置有青瓷():
    patch = uiskins.get("qingci")
    assert patch["label"] == "青瓷"
    for section in ("theme", "colors", "dialogue", "ui"):
        assert patch.get(section), f"qingci 缺 {section}"
    assert patch["dialogue"]["default"]["name_chip"] is False


def test_自定义模板能被列出并套用(tmp_path):
    root = _write_project(tmp_path, {})
    _write_skin(root, "我的紫夜", {
        "label": "紫夜", "hint": "测试用",
        "theme": {"text": "#eeeeee", "surface": "#101018"},
        "dialogue": {"default": {"panel": "#101018", "fg": "#eeeeee"}},
    })
    names = uiskins.names(root)
    assert "我的紫夜" in names and "qingka" in names, "自定义与内置应同时可见"

    item = [x for x in uiskins.catalog(root) if x["name"] == "我的紫夜"][0]
    assert item["custom"] is True and item["label"] == "紫夜"

    uiskins.apply_to_file(root, "我的紫夜")
    raw = json.loads(open(os.path.join(root, "config.json"), encoding="utf-8").read())
    assert raw["ui_skin"] == "我的紫夜"


def test_config_load_会展开项目内自定义模板(tmp_path):
    root = _write_project(tmp_path, {"ui_skin": "我的紫夜"})
    _write_skin(root, "我的紫夜", {
        "label": "紫夜",
        "dialogue": {"default": {"panel": "#101018", "fg": "#eeeeee"}},
    })
    cfg = config_mod.load(root)
    panel = cfg.data["dialogue"]["default"]["panel"]
    # dialogue 段的颜色按 #rrggbb 原文带过去（dialog_skin 自己解析），theme/colors 才转 [r,g,b]
    assert panel == "#101018", f"自定义模板没展开：{panel}"


def test_同名时自定义覆盖内置(tmp_path):
    root = _write_project(tmp_path, {})
    _write_skin(root, "qingka", {"label": "我的浅色", "dialogue": {"default": {"radius": 0}}})
    assert uiskins.label_of("qingka", root) == "我的浅色"
    assert uiskins.get("qingka", root)["dialogue"]["default"]["radius"] == 0
    # 没给项目根的调用仍拿内置那套，互不影响
    assert uiskins.label_of("qingka") == "浅色卡片"


def test_坏文件跳过不炸(tmp_path):
    root = _write_project(tmp_path, {})
    folder = os.path.join(root, uiskins.CUSTOM_DIR)
    os.makedirs(folder, exist_ok=True)
    (tmp := open(os.path.join(folder, "坏的.json"), "w", encoding="utf-8")).write("{ 不是 json")
    tmp.close()
    (open(os.path.join(folder, "空的.json"), "w", encoding="utf-8")).write('{"foo": 1}')
    names = uiskins.names(root)
    assert "坏的" not in names and "空的" not in names
    assert "qingka" in names


def test_导出的模板能直接复用(tmp_path):
    root = _write_project(tmp_path, {})
    out = os.path.join(root, uiskins.CUSTOM_DIR, "青瓷副本.json")
    path = uiskins.export_template(root, "qingci", out)
    assert os.path.isfile(path)
    data = json.loads(open(path, encoding="utf-8").read())
    assert data["label"] == "青瓷" and "dialogue" in data and "custom" not in data

    other = tmp_path / "另一个作品"
    other.mkdir()
    (other / "config.json").write_text(json.dumps({"ui_skin": "青瓷副本"}), encoding="utf-8")
    folder = other / uiskins.CUSTOM_DIR
    folder.mkdir()
    (folder / "青瓷副本.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    cfg = config_mod.load(str(other))
    assert cfg.data["dialogue"]["default"]["panel"] == "#eff3f4"


def test_未知模板点不出来():
    assert uiskins.exists("没有这套") is False
    assert uiskins.get("没有这套") == {}