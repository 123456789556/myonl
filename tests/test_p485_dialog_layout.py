# -*- coding: utf-8 -*-
"""P485 验收：对话框颜色/几何可按布局覆盖，旁白不再空出名字行。

起因（用户原话）："游戏 UI 引擎做得不是很好"、"可视化每次都需要先有角色再下面有文字"。
查原作 `dialogue_box.lua` 得到 light 样式是 1328×320、距底 32、白底黑字（1920×1080），
而引擎当时是深底白字、全宽贴底、旁白还预留一行空白。这里逐条锁住新行为：

1. config.json `dialogue.default` 里的 panel / fg / fg_dim 字符串能覆盖（以前被类型校验吞掉）
2. `dialog_skin.panel_color / text_color`：读到就用、非法色回退主题色
3. 浅底面板上，没配 color 的角色名自动翻深色（以前硬落白色，白底看不见）
4. 旁白 start_y 正好比角色台词少「一行字 + name_gap」
5. panel_width 打开后文本带跟着内缩（不再从画面左边缘起排）
"""
import json
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402
import pytest  # noqa: E402

from engine import dialog_skin  # noqa: E402
from engine.renderer import Renderer  # noqa: E402

pytestmark = [pytest.mark.ui]

CHARACTERS = {"林晚": {"kind": "default"}}


def _make(tmp_path, dialogue):
    (tmp_path / "config.json").write_text(
        json.dumps({"dialogue": {"default": dialogue}}, ensure_ascii=False), encoding="utf-8")
    return Renderer(size=(1280, 720), assets_root=str(tmp_path))


@pytest.fixture()
def opened():
    made = []
    yield made
    for ren in made:
        ren.close()


def test_panel_and_fg_override_reaches_config(tmp_path, opened):
    """字符串色值以前会被 config.dialogue 的类型校验跳过，这里锁住能覆盖。"""
    ren = _make(tmp_path, {"panel": "#f7f7f7", "fg": "#1a1a1a"})
    opened.append(ren)
    dlg = ren.config.dialogue("default")
    assert dlg["panel"] == "#f7f7f7"
    assert dlg["fg"] == "#1a1a1a"


def test_dialog_skin_colors(tmp_path, opened):
    ren = _make(tmp_path, {"panel": "#f7f7f7", "fg": "#1a1a1a", "fg_dim": "#666666"})
    opened.append(ren)
    dlg = ren.config.dialogue("default")
    assert tuple(dialog_skin.panel_color(dlg, ren.config))[:3] == (247, 247, 247)
    assert tuple(dialog_skin.text_color(dlg, ren.config, False))[:3] == (26, 26, 26)
    assert tuple(dialog_skin.text_color(dlg, ren.config, True))[:3] == (102, 102, 102)


def test_dialog_skin_fallback_on_bad_or_missing(tmp_path, opened):
    """没写色 / 写了假色，都必须回到主题色，不能崩也不能变透明。"""
    ren = _make(tmp_path, {"panel": "", "fg": "not-a-color"})
    opened.append(ren)
    dlg = ren.config.dialogue("default")
    assert tuple(dialog_skin.panel_color(dlg, ren.config))[:3] != (247, 247, 247)
    assert tuple(dialog_skin.text_color(dlg, ren.config, False))[:3] == \
        tuple(ren.config.color("dialog_fg"))[:3]


def test_pale_panel_turns_name_dark(tmp_path, opened):
    """白底 + 角色没写 color：名字要自动深色，否则白上白。"""
    ren = _make(tmp_path, {"panel": "#f7f7f7"})
    opened.append(ren)
    lay = ren._dialog_layout([{"char": "林晚", "text": "一句"}], CHARACTERS, False)
    assert tuple(lay["name_color"])[:3] == (26, 26, 26)


def test_dark_panel_keeps_name_white(tmp_path, opened):
    ren = _make(tmp_path, {"panel": "#101010"})
    opened.append(ren)
    lay = ren._dialog_layout([{"char": "林晚", "text": "一句"}], CHARACTERS, False)
    assert tuple(lay["name_color"])[:3] == (255, 255, 255)


def test_character_color_still_wins(tmp_path, opened):
    ren = _make(tmp_path, {"panel": "#f7f7f7"})
    opened.append(ren)
    lay = ren._dialog_layout([{"char": "林晚", "text": "一句"}],
                             {"林晚": {"color": "#cc3355"}}, False)
    assert tuple(lay["name_color"])[:3] == (204, 51, 85)


def test_narration_drops_name_row(tmp_path, opened):
    """旁白起排比角色台词高「一行字 + name_gap」，手机端本来就是这么排的。"""
    ren = _make(tmp_path, {"name_gap": 18})
    opened.append(ren)
    say = ren._dialog_layout([{"char": "林晚", "text": "角色台词"}], CHARACTERS, False)
    nar = ren._dialog_layout([{"char": None, "text": "旁白"}], CHARACTERS, False)
    assert say["start_y"] - nar["start_y"] == ren._font.get_height() + 18


def test_narration_fits_more_rows(tmp_path, opened):
    """同一块面板，旁白少占一行，能放下的行数不少于角色台词。"""
    ren = _make(tmp_path, {"name_gap": 18})
    opened.append(ren)
    long_text = "很长的一句旁白。" * 40
    say = ren._dialog_layout([{"char": "林晚", "text": long_text}], CHARACTERS, False)
    nar = ren._dialog_layout([{"char": None, "text": long_text}], CHARACTERS, False)
    assert len(nar["pages"][0]) >= len(say["pages"][0])


def test_panel_width_insets_text(tmp_path, opened):
    """panel_width=885 时正文左缘往中间收，文本带宽度同时变窄。"""
    ren = _make(tmp_path, {"panel_width": 885, "bg_alpha": 255})
    opened.append(ren)
    wide = ren._dialog_layout([{"char": None, "text": "一句"}], CHARACTERS, False)
    ren2 = _make(tmp_path, {"panel_width": 0})
    opened.append(ren2)
    full = ren2._dialog_layout([{"char": None, "text": "一句"}], CHARACTERS, False)
    assert wide["margin"] - full["margin"] == (1280 - 885) // 2


def test_panel_rect_matches_original_light_geometry(tmp_path, opened):
    """照原作 1920×1080 的 1328×320/距底 32 折到 1280×720：885×213/距底 21。"""
    ren = _make(tmp_path, {"height": 213, "offset_y": -21, "panel_width": 885})
    opened.append(ren)
    surface = pygame.Surface((1280, 720))
    ren._screen = surface
    lay = ren._dialog_layout([{"char": None, "text": "一句"}], CHARACTERS, False)
    top = 720 - 213 - 21
    # 旁白从面板顶 + name_y（默认 12）起排，不再额外让出一整行
    assert lay["start_y"] == top + int(ren.config.dialogue("default").get("name_y", 12))
    assert 720 - top == 234