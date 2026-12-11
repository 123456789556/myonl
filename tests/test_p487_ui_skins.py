"""P487：成组 UI 皮肤（一次换 theme/colors/dialogue/ui 四段）。

覆盖四件事：
1. 每套皮肤都成组（四段齐全、颜色格式合法、圆角只走 0/6/8/10/12 这几档）；
2. expand 是「皮肤兜底、玩家显式键优先」，没写 ui_skin 时原样不动；
3. Config 构造时就把 ui_skin 展开，桌面渲染读到的就是具体值；
4. apply_to_file 只换三段、其余键保留、改前留 config.json.bak。
"""
from __future__ import annotations

import json
import os
import re

import pytest

from engine import config as config_mod
from engine import uiskins

pytestmark = [pytest.mark.unit]

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def test_every_skin_is_a_full_set():
    assert set(uiskins.names()) == {"qingka", "chenguang", "xiangsu", "anlan", "qingci"}
    for name in uiskins.names():
        patch = uiskins.get(name)
        for section in ("theme", "colors", "dialogue", "ui"):
            assert patch.get(section), f"{name} 缺 {section} 段"
        assert patch["dialogue"]["default"]["radius"] in (0, 6, 8, 10, 12)
        for key, val in patch["theme"].items():
            assert HEX.match(str(val)), f"{name}.theme.{key} 不是 #rrggbb：{val}"
        for key, val in patch["colors"].items():
            assert HEX.match(str(val)), f"{name}.colors.{key} 不是 #rrggbb：{val}"
        assert patch.get("label") and patch.get("hint")


def test_expand_without_skin_is_noop():
    raw = {"window_title": "x", "font": {"body": 30}}
    assert uiskins.expand(raw) == raw


def test_expand_unknown_skin_is_noop():
    raw = {"ui_skin": "没有这套"}
    assert uiskins.expand(raw) == raw


def test_expand_user_value_wins():
    raw = {"ui_skin": "qingka", "dialogue": {"default": {"panel": "#000000"}}}
    out = uiskins.expand(raw)
    assert out["dialogue"]["default"]["panel"] == "#000000"      # 玩家显式值优先
    assert out["dialogue"]["default"]["panel_width"] == 885      # 皮肤兜底补上
    assert out["theme"]["surface"] == [247, 247, 247]           # 引擎收 [r,g,b]


def test_config_applies_skin_at_construction():
    cfg = config_mod.Config({"ui_skin": "anlan"})
    dlg = cfg.dialogue("default")
    assert dlg["panel"] == "#101720"
    assert dlg["radius"] == 12
    assert cfg.theme_color("surface") == (15, 21, 32)
    # 没套皮肤的老项目：不写 panel 就还是引擎默认（空串 = 走自带面板绘制）
    plain = config_mod.Config({}).dialogue("default")
    assert plain["panel"] == ""


def test_apply_to_file_replaces_three_sections(tmp_path):
    root = tmp_path / "作品"
    root.mkdir()
    cfg_path = root / "config.json"
    cfg_path.write_text(json.dumps({
        "window_title": "别动我",
        "theme": {"surface": "#123456"},
        "dialogue": {"default": {"panel": "#123456"}},
        "colors": {"text": "#123456"},
        "ui": {"corner_radius": 3},
    }, ensure_ascii=False), encoding="utf-8")

    data = uiskins.apply_to_file(str(root), "xiangsu")
    assert data["ui_skin"] == "xiangsu"
    assert data["window_title"] == "别动我"
    assert "theme" not in data and "colors" not in data and "dialogue" not in data
    assert data["ui"]["corner_radius"] == 3           # 其它段原样保留
    assert os.path.isfile(str(cfg_path) + ".bak")
    # 落盘后再读回来，皮肤真的生效
    cfg = config_mod.load(str(root))
    assert cfg.dialogue("default")["radius"] == 0
    assert cfg.dialogue("default")["border_width"] == 2


def test_catalog_shape():
    items = uiskins.catalog()
    assert [i["name"] for i in items] == uiskins.names()
    for item in items:
        assert item["label"] and item["hint"]
        assert item["sections"] == ["theme", "colors", "dialogue", "ui"]


def test_editor_routes_exist():
    """皮肤接口拆在 editor_skin_api.py（editor.py 有行数预算），路由由 mixin 自己并进总表。"""
    from engine import editor as editor_mod
    from engine import editor_skin_api
    assert editor_skin_api.SkinApiMixin.ROUTES[("GET", "/api/ui-skin")] == "_ui_skin_get"
    assert editor_skin_api.SkinApiMixin.ROUTES[("POST", "/api/ui-skin")] == "_ui_skin_apply"
    handler = getattr(editor_mod, "_EditorHandler")
    assert handler._ROUTES[("GET", "/api/ui-skin")] == "_ui_skin_get"
    assert handler._ROUTES[("POST", "/api/ui-skin")] == "_ui_skin_apply"
    assert callable(getattr(handler, "_ui_skin_get"))
    assert callable(getattr(handler, "_ui_skin_apply"))


def test_webpack_expands_skin_before_pack():
    """展开要带 project_root：不带的话 <项目>/ui_skins/*.json 这套自定义模板在导出包里查不到，
    名字撞上内置模板就静默退回内置那份（P499 白底面板实测踩到）。"""
    from engine import webpack as webpack_mod
    src = open(webpack_mod.__file__, encoding="utf-8").read()
    assert "cfg = uiskins.expand(_load_config(root), root)" in src