"""P101：对话框不再挡画面。

用户的原话是「完全的车挡画面确实也不好」。查下来不是透明度问题，是三件事：
1. 面板贴满左右、最底 0.97 —— 立绘的鞋和地板被彻底盖掉；
2. 面板高度按 `rows + 0.9` 预留 —— 单行台词也撑出三行高的板，底下全是空的；
3. 菜单/存档的遮罩 0.93 —— 打开菜单等于把画面关掉。

这三条都是纯 JS 行为，pytest 只能在源码层钉住"机制还在"（真跑靠 compare_dlg.py 四档实拍）。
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


def test_dialog_style_is_a_preference_with_three_states():
    """档位要落在 PREF 里（换作品也记住），并夹在 0~2。"""
    src = _src()
    assert "dlg: 1" in src, "PREF 里没有 dlg 默认值"
    assert "PREF.dlg = Math.max(0, Math.min(2, Math.trunc(v.dlg)))" in src
    style = _fn(src, "dlgStyle")
    assert "PREF.dlg" in style
    assert "Math.min(2" in style and "Math.max(0" in style


def test_panel_inset_only_in_non_classic_styles():
    """经典档贴边（0 内缩），另两档要左右内缩 —— 这是"不再贴满整行"的机制。"""
    src = _src()
    rect = _fn(src, "panelRect")
    assert "const inset = st === 0 ? 0" in rect
    assert "x: L.panelX + inset" in rect
    assert "w: L.panelW - inset * 2" in rect
    assert "style: st" in rect


def test_non_classic_styles_do_not_paint_a_rect():
    """1/2 两档不能画矩形 —— 半透明矩形的病在"边界"，亮处露边暗处消失。"""
    src = _src()
    panel = _fn(src, "drawPanel")
    body_after = panel[panel.index("if (rect.style >= 1)"):]
    assert "return rect" in body_after
    # 全宽渐变画到 viewW，而不是 roundRect 那块 w
    assert "ctx.fillRect(0, ty0, L.viewW, L.viewH - ty0)" in panel
    # 走到矩形那条路的只有经典档（P485：面板底色可由作品覆盖，所以 panelFill 多带一个 tint 参数；
    # P499 再带一个 alpha —— 底色那层原来钉死 0.97，3% 透出的立绘在白底上是一块灰渍）
    assert "roundRect(x, y, w, h, radius, panelFill(x, y, w, h, vis.panelTint, vis.panel.alpha))" in panel
    # 作品给了底色时，那层不透明 surface 不能再盖上去（否则白框被涂黑）
    assert "} else if (!vis.panelTint) {" in panel


def test_panel_height_follows_the_real_line_count():
    """面板高度按实际行数给，不再额外预留将近一整行。"""
    src = _src()
    target = _fn(src, "panelTargetH")
    assert ("const minRows = L.landscape ? Math.max(1, rows) : Math.max(1.4, rows);"
            in target)
    assert "L.landscape ? 1.1" not in target, "横屏别再写死 1.1 行"


def test_menu_veil_no_longer_shuts_the_picture_down():
    """菜单遮罩是上浅下深的轻渐变，不再压成一块死黑。

    P519 把上下两端各压深一档（0.16/0.40 → 0.20/0.48）：浮层落在对话框正上方，
    0.40 的底膜挡不住底下的台词，面板再收一次不透明度之前先靠膜压住。
    这里钉的是「仍是渐变、仍不是 0.93 的死黑」，具体两档跟绘制一起改。
    """
    src = _src()
    menu = _fn(src, "drawMenu")
    assert "0.93" not in menu
    assert "rgba(4,6,12," in menu
    assert "createLinearGradient" in menu
    assert "0.20" in menu and "0.48" in menu


def test_body_text_stays_centered_inside_the_inset_panel():
    """内缩后正文按面板居中；宽屏双栏时改用栏内左缘（P295：整幅折行会出屏）。"""
    src = _src()
    assert "function textLeft(" in src
    left = _fn(src, "textLeft")
    assert "L.textW" in left
    # 常规（非双栏）走 textLeft 居中：textLeft 已经把正文带在面板里居中，不能再加 padX
    # （P490 前这里是 textLeft(rect) + padX，手机实测左留白 112、右留白 0）
    assert "? rect.x + padX : textLeft(rect);" in src
    # 双栏窄栏改按栏内宽度重折，并从栏内左缘起（900×600 曾经 x=-126 整句出屏）
    assert "const narrowed = innerW < L.textW - 1" in src
    assert "rect.x + padX" in src
    # 名字牌和正文用同一条左缘（P495 起名字改画在 drawNamePlate 里，左缘仍传 tx0）
    assert "drawNamePlate(ctx, vis, say, tx0" in src
    assert "const tx = tx0" in src


def test_settings_exposes_the_dialog_group_and_wires_it():
    """设置页要真能切，点了要真的改 PREF 并落盘。"""
    src = _src()
    assert '["对话框", "dlg", ["经典", "幕", "字幕"], [0, 1, 2], PREF.dlg]' in src
    assert 'key === "dlg"' in src
