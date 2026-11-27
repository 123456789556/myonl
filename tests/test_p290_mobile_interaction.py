# -*- coding: utf-8 -*-
"""P290：移动端 / 平板交互体检收口（只钉有客观对错的项）。

体检三路数据在仓外 `_tools/尺寸底板/体检/M1|M2|M3`，本文件只对源码上锁：

A 触控热区 <44：
  - 两条分栏把手命中带 22→44，透明覆盖左右各补 11px，可见 1px 线绝对位置逐像素不动；
  - 素材五钮 / 顶栏 cpClose / 场景条 cpSplit / 外观预设行钮 / 横屏底栏 tab 进 P271 透明 ::after 覆盖层，
    可见盒尺寸不动。
B 遮挡 / 抖动 / 滚动：
  - F1 场景页模式栏被 scene-body 盖住 → 模式栏抬 z-index（几何不动）；
  - F2 横屏素材页盖住底栏五颗 tab → pane 底部给 42px 让位；
  - 场景表单 / 源码 / 列表滚动位置切走再回来保留（纯函数级断言；真实 DOM 时序由 Playwright 复测）。
C hover 残留 / 软键盘 / 弹层：
  - 未守卫的 :hover 规则包进 @media (hover:hover) and (pointer:fine)；
  - 聚焦表单控件滚进可视区，visualViewport 缩小再补一次；
  - 横屏改名层贴顶避让触发行。

配色 / 间距 / 图标形状 / 层级取舍一律不在本文件断言范围。
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from tests._editor_css import editor_css_text

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
CSS = editor_css_text()
LAYOUT_JS = (ROOT / "editor" / "mobile" / "ui_layout.js").read_text(encoding="utf-8")

GUARD = "@media (hover:hover) and (pointer:fine)"


# ---------------- 工具：粗粒度 CSS 扫描（只够本文件断言用） ----------------

def _strip_comments(s: str) -> str:
    return re.sub(r"/\*.*?\*/", "", s, flags=re.S)


def _blocks(text: str, ancestors=None):
    """递归切出 (prelude, body, ancestors)；忽略注释。媒体嵌套媒体也展开。"""
    ancestors = ancestors or []
    s = _strip_comments(text)
    i, n, out = 0, len(s), []
    while i < n:
        if s[i] != "@" and not (s[i].isalpha() or s[i] in "#.:*["):
            i += 1
            continue
        m = re.match(r"[^{};]+", s[i:])
        if not m:
            i += 1
            continue
        prel = m.group(0).strip()
        j = i + m.end()
        if j < n and s[j] == "{":
            depth, k = 1, j + 1
            while k < n and depth:
                if s[k] == "{":
                    depth += 1
                elif s[k] == "}":
                    depth -= 1
                k += 1
            body = s[j + 1:k - 1]
            out.append((prel, body, ancestors))
            if prel.startswith("@media"):
                out.extend(_blocks(body, ancestors + [prel]))
            i = k
        else:
            i = j
    return out


# ---------------- A1：把手热区 44，可见线位置不变 ----------------

def _body_for(selector: str) -> str:
    return "\n".join(b for p, b, _ in _blocks(CSS) if selector in p)


def test_grip_hit_area_is_44_and_line_keeps_absolute_position():
    # 命中带：宽 44、负边距 -22 仍以原锚点居中（旧值 22 / -11）
    grip = [b for p, b, _ in _blocks(CSS)
            if ".m-rail-grip" in p and ".m-prev-grip" in p and "position: absolute" in b]
    assert grip, "把手基础规则没找到"
    base = grip[0]
    assert "width: 44px" in base, "把手命中宽没到 44"
    assert "margin-left: -22px" in base, "把手负边距没随 44 宽居中"

    # 可见线偏移：旧盒左缘 = 锚点 -11，新盒左缘 = 锚点 -22；
    # 旧线 abs：rail 锚点-11+2、prev 锚点-11+19；新线 abs 必须与旧值相等。
    rail_after = _body_for(".m-rail-grip::after")
    prev_after = _body_for(".m-prev-grip::after")
    assert rail_after and prev_after
    assert "left: 13px" in rail_after, "rail 可见线左缘平移量错（应 13）"
    assert "left: 30px" in prev_after, "prev 可见线左缘平移量错（应 30）"

    # .on 状态同移
    rail_on = _body_for(".m-rail-grip.on::after")
    prev_on = _body_for(".m-prev-grip.on::after")
    assert rail_on and prev_on
    assert "left: 12px" in rail_on
    assert "left: 30px" in prev_on


# ---------------- A2：小钮透明命中覆盖层 ----------------

P271_BUTTONS = (
    "#assetImportBtn", "#assetCamBtn", "#assetUrlBtn", "#assetRefresh", "#assetCollapse",
    "#cpClose", "#cpSplit", ".uid-preset", ".m-tab",
)


def test_p271_overlay_covers_m1_small_buttons():
    idx = CSS.index("/* P271 触控命中区")
    seg = CSS[idx:]
    for sel in P271_BUTTONS:
        assert sel in seg, f"命中覆盖层漏了 {sel}"
    # 覆盖层还是 44 透明 ::after，不改可见盒
    assert "width: max(44px, 100%); height: max(44px, 100%);" in seg


def test_mtab_overlay_uses_before_not_after():
    # .m-tab 的 ::after 已被选中态下划线占用；覆盖层必须走 ::before，
    # 否则等特异性相等、覆盖层在后，下划线的 background 会漏成整格蓝底。
    after_overlays = [p for p, _, _ in _blocks(CSS) if p.endswith("::after") and ":is(" in p]
    for p in after_overlays:
        assert ".m-tab" not in p, f".m-tab 仍在 ::after 覆盖层：{p}"
    before_rule = [b for p, b, _ in _blocks(CSS) if ".m-tab::before" in p]
    assert before_rule, ".m-tab 缺少 ::before 44 命中覆盖层"
    assert "max(44px" in before_rule[0]


def test_scene_form_inputs_reach_44():
    # 被替换元素（input/select）没有伪元素可挂，只能把自身 min-height 补到 44
    assert "#sfJump { min-height: 44px;" in CSS or "#sfJump{min-height:44px" in CSS.replace(" ", "")
    scene_input = [b for p, b, _ in _blocks(CSS) if ".sf-opt input" in p and "min-height" in b]
    assert scene_input and "min-height: 44px" in scene_input[0]


# ---------------- B1：模式栏不再被 scene-body 盖住 ----------------

def test_modebar_lifted_above_scene_body():
    rule = [b for p, b, _ in _blocks(CSS) if "#scenePage .m-modebar" in p]
    assert rule, "模式栏层叠规则没找到"
    assert "position: relative" in rule[0] and "z-index: 2" in rule[0]


# ---------------- B2：横屏素材页不再压住底栏 ----------------

def test_asset_pane_leaves_tabbar_room_in_landscape():
    assert "bottom: calc(42px + env(safe-area-inset-bottom))" in CSS


# ---------------- C1：hover 规则守卫 ----------------

def test_hover_rules_wrapped_in_hover_media():
    assert GUARD in CSS, "缺少 hover 守卫媒体块"
    # 抽样：这些在桌面端可见、触屏上不该留 hover 视觉
    sample = (
        "button:hover", ".icon-btn:hover", ".cp-btn:hover", ".act-btn:hover",
        ".asset-card:hover", ".scene-item:hover", ".uid-preset:hover",
        ".cl-card:hover", ".sf-real-btn:hover", ".char-add-tile:hover",
    )
    guarded = "\n".join(p + "{" + b + "}" for p, b, anc in _blocks(CSS) if any(GUARD in a for a in anc))
    for sel in sample:
        assert sel in guarded, f"hover 规则没进守卫媒体：{sel}"


def test_no_unguarded_hover_rule_outside_media():
    """守卫媒体之外、也不在 coarse/hover:none 媒体里的裸 :hover 规则必须为 0。"""
    leaks = []
    for prel, _, anc in _blocks(CSS):
        if prel.startswith("@media"):
            continue
        if ":hover" not in prel:
            continue
        if any("hover:hover" in a or "hover: hover" in a for a in anc):
            continue
        if any("hover: none" in a or "coarse" in a for a in anc):
            continue
        leaks.append(prel)
    assert not leaks, f"守卫外残留 hover 规则：{leaks[:6]}"


# ---------------- C2：软键盘避让接线 ----------------

def test_keyboard_avoidance_wired_in_layout_js():
    assert "focusin" in LAYOUT_JS
    assert "visualViewport" in LAYOUT_JS
    assert 'scrollIntoView({ block: "nearest"' in LAYOUT_JS


# ---------------- C3：横屏改名层避让触发行 ----------------

def test_rename_box_anchored_top_in_landscape():
    box = [b for p, b, _ in _blocks(CSS) if ".p202-box" in p and "top: 12px" in b]
    assert box, "横屏改名层贴顶规则没找到"
    assert "transform: none" in box[0]


# ---------------- B3：滚动保活纯函数（node 层跑；无 node 则跳过） ----------------

def _extract_js_fn(src: str, name: str) -> str:
    m = re.search(r"function " + name + r"\([^)]*\)\s*\{", src)
    assert m, f"纯函数 {name} 没从 ui_layout.js 抠出来"
    start = m.start()
    body_i = m.end() - 1
    depth, k = 1, body_i + 1
    while k < len(src) and depth:
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
        k += 1
    return src[start:k]


def test_scroll_keep_alive_preserves_position():
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node，滚动保活纯函数留待 Playwright 复测")
    save_fn = _extract_js_fn(LAYOUT_JS, "scrollKeepSave")
    restore_fn = _extract_js_fn(LAYOUT_JS, "scrollKeepRestore")
    harness = (
        "function own(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }\n"
        + save_fn + "\n" + restore_fn + "\n"
        "var map = {'#sceneForm': 0};\n"
        "scrollKeepSave(map, '#sceneForm', 494);\n"
        "var el = { id: 'sceneForm', scrollTop: 0 };\n"
        "var got = scrollKeepRestore(map, el);\n"
        "if (got !== 494 || el.scrollTop !== 494) { console.error('FAIL', got); process.exit(1); }\n"
        "var map2 = {'#source': 0};\n"
        "scrollKeepSave(map2, '#source', -12);\n"
        "var el2 = { id: 'source', scrollTop: 0 };\n"
        "scrollKeepRestore(map2, el2);\n"
        "if (el2.scrollTop !== 0) { console.error('FAIL negative'); process.exit(1); }\n"
    )
    r = subprocess.run([node, "-e", harness], capture_output=True, text=True)
    assert r.returncode == 0, f"滚动保活纯函数失败：{r.stderr}"
