"""P102：方向项留在设置 + 菜单行数不出屏、不透字。

菜单只放导航动作；快进 / 自动 / 方向是播放开关，走右侧常驻钮与设置，
不再塞进暂停菜单。方向三档循环、落盘、重算布局的行为不变。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
PLAYER = ROOT / "web" / "myonl-player.js"


def _src() -> str:
    return PLAYER.read_text(encoding="utf-8")


def _fn(src: str, name: str) -> str:
    """抠出一个函数体（到下一个顶层 function 之前），避免全文件瞎撞。"""
    start = src.index(f"function {name}(")
    nxt = src.index("\n  function ", start + 1)
    return src[start:nxt]


def test_orient_lives_in_settings_not_menu():
    """方向 / 自动 / 快进不进暂停菜单；方向项仍在设置里能切。"""
    src = _src()
    body = _fn(src, "menuItems")
    for sid in ("orient", "autoTgl", "skip"):
        assert f'["{sid}",' not in body, f"播放开关 {sid} 不该出现在菜单里"
    seg = src[src.index("const SETTINGS_ALL"):src.index("];", src.index("const SETTINGS_ALL"))]
    assert '"orient"' in seg, "方向项仍要在设置里能切"


def test_orient_label_covers_three_states():
    src = _src()
    body = _fn(src, "orientLabel")
    assert "portrait" in body and "landscape" in body and "自动" in body
    assert "PREF.orient" in body


def test_acting_on_orient_cycles_and_persists():
    src = _src()
    act = _fn(src, "act")
    at = act.index('id === "orient"')
    tail = act[at:at + 400]
    assert "auto" in tail and "portrait" in tail and "landscape" in tail, "不是三档循环"
    assert "savePrefs()" in tail, "切了方向不存盘，下次打开又变回自动"
    assert "fit()" in tail, "没重算布局，画面不会真的转过去"


def test_menu_panel_rows_come_from_the_item_list():
    """面板行数必须由菜单项列表算出来，不能再写死常量。

    原来写死 (L.landscape ? 5 : 9)，菜单一变（内嵌试玩多一项「退出试玩」）面板就矮一行，
    最后一项被底边裁掉。现在两边都走 menuItems()，谁也不许单独硬编码行数。
    """
    src = _src()
    panel = _fn(src, "menuPanel")
    assert "menuItems()" in panel, "面板高度没从菜单项列表算，改菜单就会算矮"
    assert "Math.ceil" in panel, "行数没按列数取整，两列布局会少算一行"
    # 列表本身也得用同一个来源，否则面板和列表还是各写各的
    list_body = _fn(src, "drawMenuList")
    assert "menuItems()" in list_body, "列表自己另写了一份 items"


def test_vertical_menu_row_is_compressed():
    """竖屏九行要压到 2.12 倍行高（2.3 会顶到屏底）。"""
    body = _fn(_src(), "menuRowH")
    assert "2.12" in body


def test_menu_panel_follows_skin():
    """菜单面板底跟作品皮肤走，不再写死 0.970 近黑大板。"""
    src = _src()
    body = _fn(src, "drawMenu")
    assert ".970" not in body, "菜单面板不再写死 0.970 近黑"
    assert "vis.menuPanel" in body and "menuPale" in body
    list_body = _fn(src, "drawMenuList")
    assert "selBg" in list_body, "选中块底色读皮肤 selected_bg"


def test_debug_exposes_panel_geometry():
    """验收脚本要能量到面板有没有出屏，MYONL_DEBUG 得能读到 panel 几何。"""
    src = _src()
    assert "get panel()" in src
    seg = src[src.index("get panel()"):src.index("get panel()") + 400]
    assert "viewH" in seg and "menuPanel()" in seg


def test_inner_cards_follow_skin():
    """存档格 / 分段控件 / 分隔线的底色与字色都读皮肤，不写死浅白。"""
    src = _src()
    vis = _fn(src, "visual")
    for key in ("cardBg", "cardEdge", "inkSoft", "inkFaint", "segTrack", "divider"):
        assert key in vis, f"visual() 暴露内部卡片色 {key}"

    settings = _fn(src, "drawSettings")
    assert "vis.accent" in settings, "设置选中块读皮肤主色"
    assert "vis.segTrack" in settings, "分段胶囊底读皮肤"
    assert "#0e639c" not in settings, "设置选中块不写死默认蓝"

    slots = _fn(src, "drawSlotCard")
    assert "vis.cardBg" in slots and "vis.inkFaint" in slots, "存档格底与空档字读皮肤"

