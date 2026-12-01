# -*- coding: utf-8 -*-
"""P396：手机端「像人用的」四个硬点。

844×390 / 390×844 实测出来的不是审美分歧，是错：
1. 没进过设置页时 `--sf-pad` 是空，CSS 36% 兜底把 364 宽舞台压成 133 高，
   16:9 的图被裁成 2.74:1，人物下半身直接没了；横屏又写死 168 高，
   200×168 变成 1.19:1。
2. 场景名「start」和说话人「（当前）」是内部状态，不该出现在手机上。
3. 竖屏「场景」小标单独占一行，跟幕名各占一层。
4. 横屏导出页 728 宽一条条铺，第一屏只看得到「备份」标题。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
EXPORT_CSS = (ROOT / "editor/css/mobile/30-export.css").read_text(encoding="utf-8")
SCENE_CSS = (ROOT / "editor/css/mobile/40-scene.css").read_text(encoding="utf-8")
FIX_CSS = (ROOT / "editor/ui-fix.css").read_text(encoding="utf-8")
HOME_JS = (ROOT / "editor/mobile/editor_home.js").read_text(encoding="utf-8")
EXPORT_JS = (ROOT / "editor/mobile/editor_export.js").read_text(encoding="utf-8")
SCENE_JS = (ROOT / "editor/editor_scene.js").read_text(encoding="utf-8")


def test_舞台默认就是真16比9且横屏不再写死168():
    assert "padding-bottom: var(--sf-pad, 56.25%)" in EXPORT_CSS
    assert "padding-bottom: var(--sf-pad, 56.25%)" in FIX_CSS
    assert "min(var(--sf-pad" not in FIX_CSS, "170px 封顶会把 364 宽压回 2.14:1"
    assert "height: 168px" not in SCENE_CSS, "横屏 200×168 是 1.19:1，人物被裁"
    assert 'RATIO_PAD["16:9"]' in HOME_JS, "启动时没显式给默认 16:9，仍会落到 CSS 兜底"


def test_竖屏场景小标并成一行():
    assert ".scene-page .sf-scene { display: flex; align-items: baseline; gap: 8px; padding-bottom: 4px; }" in EXPORT_CSS
    assert ".scene-page .sf-scene .sf-label { display: inline-block; margin: 0; flex: 0 0 auto; white-space: nowrap; }" in EXPORT_CSS


def test_内部状态不给人看():
    assert "（当前）</option>" not in SCENE_JS


def test_start显示成开场():
    assert 'return name === "start" ? "开场" : name;' in SCENE_JS
    assert "esc(sceneName(model.name))" in SCENE_JS
    assert "name: sceneName(sc.name)" in SCENE_JS


def test_导出页先报作品名且横屏三列():
    assert 'sessionStorage.getItem("myonl:projName")' in EXPORT_JS
    assert '(proj ? proj + " · " : "") + "素材约 "' in EXPORT_JS
    assert '\'<span class="m-exp-ic">\' + r[3]' not in EXPORT_JS, "⬇/⤓ 这些字形在安卓字体里会变成方框竖线，导出主列表改纯文字"
    assert "grid-template-columns: repeat(3, minmax(0, 1fr))" in EXPORT_CSS
    assert ".m-exp-page .m-lib-body > .m-exp-sec { grid-column: 1 / -1; margin: 6px 0 0; }" in EXPORT_CSS
