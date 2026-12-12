# -*- coding: utf-8 -*-
"""P352：CSS 入口 / 组件拆分守卫。

拆文件的目的不是「看起来小了」，而是：
1. `editor.css` / `mobile.css` 只做入口，规则不再堆在入口里；
2. 组件顺序与拆分前一致，层叠结果不变；
3. 预算把每个组件单独记账，拆不许拿来涨总行数；
4. 旧测试统一走 `editor_css_text()`，不再硬读入口文件。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from tests._editor_css import editor_css_text

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "editor"
CSS = EDITOR / "css"

DESKTOP = [
    "00-tokens.css",
    "10-workbench.css",
    "20-panels.css",
    "30-shell.css",
    "40-pro.css",
    "50-scene.css",
    "60-log.css",   # P510 +28：运行日志页（时间 / 标记 / 内容三列网格，矮横屏单独收高）
]
MOBILE = [
    "mobile/00-shell.css",
    "mobile/10-editor.css",
    "mobile/20-home.css",
    "mobile/30-export.css",
    "mobile/40-scene.css",
    "mobile/45-release-log.css",
]
# P410 更新日志组件继续用 p410 做 cache buster；其余仍是 p352 原批次。
MOBILE_VERSIONS = {"mobile/45-release-log.css": "p410"}


def _lines(p: Path) -> int:
    return len(p.read_text(encoding="utf-8").splitlines())


def test_入口只留_import_且顺序固定():
    entry = (EDITOR / "editor.css").read_text(encoding="utf-8")
    assert [ln for ln in entry.splitlines() if ln.startswith("@import")] == [
        f'@import url("/css/{name}?v=p352");' for name in DESKTOP
    ]
    assert ":root" not in entry and ".main {" not in entry

    mobile = (EDITOR / "mobile.css").read_text(encoding="utf-8")
    assert [ln for ln in mobile.splitlines() if ln.startswith("@import")] == [
        f'@import url("/css/{name}?v={MOBILE_VERSIONS.get(name, "p352")}");'
        for name in MOBILE
    ]
    assert ".m-home" not in mobile


def test_组件文件齐全且没有被二次_import():
    for name in DESKTOP + MOBILE:
        p = CSS / name
        assert p.is_file(), f"缺组件 {name}"
        assert "@import" not in p.read_text(encoding="utf-8"), f"{name} 不应再套 import"


def test_拆分前后总行数不变():
    """P352 只搬不改：1824 + 1715 = 3539。P353 在移动组件里净增 7 行（抽屉层级与抓取区）。
    P356 把场景详情「⋯」恢复可见并合并规则，移动组件净减 4 行（1722 → 1718）。
    P358 导出首屏分出主次动作，30-export 净增 4 行（1718 → 1722）。
    P367 素材卡占位并成一行、修掉三重 @media 套壳，桌面组件净减 2 行（1824 → 1822）。
    P384 横屏场景页让出 22 高状态栏，底部 10px 不再被压住，移动组件 +5 行（1722 → 1727）。
    P391 横屏外观页给右侧预览留位、800+ 换 3 列，移动组件 +6 行（1727 → 1733）。
    P392 把列表与预览之间的空带从 58px 收到 26px，800+ 改自动列数，移动组件 +2 行（1733 → 1735）。
    P393/P394 副页页头 45、底部让开状态栏、横屏副页预览回 120 宽行内、数字可编辑，移动组件 +6 行（1735 → 1741）。
    P395 外观二级页参数收成 2 列胶囊、点开才出滑杆，状态栏让给大预览，移动组件 +62 行（1741 → 1803）。
    P395b 横屏页头改左上浮钮、预览放到 171×370，竖屏放到 200×432，移动组件 +10 行（1803 → 1813）。
    P395b 二次收口：800+ 补回「快捷栏」标题、返回钮让开安全区、展开不再跳第一行，移动组件 +6 行（1813 → 1819）。
    P396 舞台回真 16:9（去 170 封顶与横屏 168 写死）、竖屏幕名并一行、导出横屏三列，移动组件 +11 行（1819 → 1830）。
    P403 预览台词条、快捷栏图例与放大层修复，P405 位置方向盘，移动组件 +49 行（1830 → 1879）。
    P406 电脑端外观页从中间栏弹窗改整页（左分组、大预览、下方参数卡），桌面组件 +31 行（1822 → 1853）。
    P407 外观页改成效果优先（预览在上、分组横排、样式卡、高级设置折叠、配色色板、预览右缘拉伸与窄列自适应），桌面组件 +53 行（1853 → 1906）；横屏一级页改 2×5 卡片并支持预览左缘缩放，移动组件 +45 行（1879 → 1924）。
        P407d 横屏预览默认 260、常驻握把、浮窗上移、按高度夹上限，移动组件 +12 行（1924 → 1936）。
        P407e 保存成功才收页、失败留页；拉伸握把补键盘/ARIA；640/700 拉满预览时不省略摘要，桌面组件 +3 行（1906 → 1909），移动组件 +7 行（1936 → 1943）。
    P407f 电脑/手机握把共用一套事件骨架（editor_uidesign 净减 17 行）；横屏一级页尾部三块同条件 media 并成一处，移动组件 -4 行（1943 → 1939）。
    P408 外观预览/配置超时要盖在手机真正可见的画布上，20-home 加一层 .uid-preview-err，移动组件 +1 行（1939 → 1940）。
    P409 设置页更新日志：新增 45-release-log.css 卡片与列表，移动组件 +72 行（1940 → 2012）。
    P410 更新日志加版本摘要、改动点数与分组小标题，移动组件 +15 行（2012 → 2027）。
    P503 舞台贴片认得出立绘时只画立绘（去黑底黑框），桌面组件 +5 行（1909 → 1914）。
    P509 素材卡缩略框改固定 118px 等高（原先背景 67 / 立绘 172 混排），桌面组件 +1 行（1914 → 1915）。
        P510 运行日志页单独一个组件 60-log.css（28 行），桌面组件 +28 行（1915 → 1943）；移动组件不动。"""
    assert sum(_lines(CSS / n) for n in DESKTOP) == 1943
    assert sum(_lines(CSS / n) for n in MOBILE) == 2027


def test_旧读取口径仍能拿到全部规则():
    css = editor_css_text()
    # 每个组件至少一个标志选择器，证明聚合入口没有漏展开。
    for token in (
        ":root",
        ".main {",
        ".modal-label",
        ".menubar {",
        ".act-btn svg",
        ".scene-page .cp-head",
        ".ui-design-preview .preview-img-wrap",
        ".m-home-sub",
        ".center-page.mode-export",
        ".m-hero-meta",
    ):
        assert token in css, f"聚合样式缺 {token}"


def test_组件顺序保持原文件的层叠先后():
    css = editor_css_text()
    assert css.index(":root") < css.index(".main {") < css.index(".modal-label")
    assert css.index(".menubar {") < css.index(".act-btn svg") < css.index(".scene-page .cp-head")
    assert css.index(".ui-design-preview .preview-img-wrap") < css.index(".m-home-sub")

