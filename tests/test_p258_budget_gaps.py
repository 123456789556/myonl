# -*- coding: utf-8 -*-
"""P258：把「不在预算表里的热文件」收进预算，并给每个区加总量上限。

诊断（P258 评价时说的那句「增长模型病态」）：
  `test_p173_file_budget.py` 的表是一张**冻结名单**——表里的文件只许降，
  于是新功能全被塞进「不在表里」的文件：`editor/mobile/` 9 个文件一天里从几百行滚到
  5222 行，`web/myonl-player.js` 长到 4160 行且从来没进过任何预算。
  「只许降」保护了老文件，却把增长赶到看不见的地方去了。

这里补两条：
  1. **单文件上限**：这些后面的热文件各自封顶（= 记账当天的行数）。
  2. **区总量上限**：`editor/mobile/` 与 `web/` 整体封顶。允许区内搬行（A 涨 B 降），
     但区总账不许涨 —— 这样「拆文件」不再是免检通道。

红了怎么办：
  - 真需要加行 → 先在同一个区里删掉等量行（区总量没涨就放行）；
  - 区总量也必须涨 → 那说明是新增能力，不是搬行：改下面的数字，并在提交信息里写清
    「涨了几行、涨在哪、为什么这次非涨不可」。
"""
from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]

# 记账日期：2026-11-22（P258）。数字 = 当天实测行数。
HOT_FILES: dict[str, int] = {
    "web/myonl-player.js": 4721,          # P357 +1：选项事件按 available 过滤；全不可选时 forced 不暂停。P336 +141：标题页三出口（设置/读档/退出）+ 650ms 入场 + 阅读底色深/浅（对话、选项、幕/字幕渐变都换，不能只换字色）+ 顶安全区探针 + 全局短提示（没有存档/网页退不了必须看得见，原先 notice 只在存档面板 footer 里画）；全是播放器闭包内的成品壳，拆出去要跨闭包传 30 多个状态，本轮不拆，故净增。P335 行数不变：init 同一行带 save、done 传 save；P325 +37：@plug 改 JS 注册表（MYONLRegisterPlugin + toast/shake/flash 三条内置效果，未知插件只提示一次）；@minigame init 多带 args；不删原有逻辑，净增 37。P296 配色统一：+6 行只加一块 SYS 常量（底/面板/线/墨/次/暗/强调）并把外壳与卡面的散写色改成引用它，没有新逻辑；P295 小游戏层重做（+95，4428→4523）；P294 结果写回（+18，4410→4428）
    "editor/mobile/editor_home.js": 1447, # P358 +9：底栏素材/回收箱模块晚挂载，whenReady 最多等 2.2 秒再 toast（旧代码一摸到 undefined 就报错）。P348 +8：安卓返回键先关卡住的弹窗/抽屉。P323 视频抽帧当封面：换封面页加「从视频取一帧」（+60，1369→1429）；P309 作品封面：换封面页（素材库/相册/自动三来源）+ 首字占位在图到了就撤（+113，1256→1369）；P307 素材数按引用算（+3，1253→1256）
    "editor/mobile/editor_mobile.js": 836,  # P395b +2：只露中文短标签（button_width/icons 不再给用户看）、展开就地不跳行；净增 2，不是搬行。P395 +71：外观二级页参数收成 2 列胶囊，点开才出滑杆；展开项置顶、下拉也收 2 列胶囊。新交互，不是搬行。P394 +42：数字徽章 contenteditable
    "editor/mobile/editor_trash.js": 765,  # P341 +17：素材详情加备注，点「改备注」走 prompt 写回 meta；留空保存就是删备注。P338 +69：素材卡补一行「大小 · 尺寸/时长 · 加入时间」与点击详情（MYONLDialog.info），679→748。P309「⋯」菜单加一行「换封面」（+3，676→679）；P257 一天内 131→676
    "editor/mobile/editor_export.js": 1003,  # P330 +69：多剧本 .myonl/zip 导出导入带 files/active/root，目录与 zip 收集全部 .gal，导入后选中新作品，文案改成软件通用术语。P287 命名标记块 + 导入/复制接入共享后缀规则（myonlSafeName/myonlKey/myonlUniqueName，+16，652→668）
    "editor/mobile/ui-layout.css": 699,   # P358 +3：更多菜单七行/外观分组十行从全局 button 的 28px 恢复到 44px 命中高。P348 +3：素材卡/场景项 content-visibility。P302 下拉菜单裁成一行高后实测 676（P279 记账值 634 已过时，+42）：这次只调顶栏高度与裁切，没有新界面
    "editor/mobile/home.css": 242,
    "editor/mobile/ui_layout.js": 708,   # P302 手机下拉刷新/顶栏一行高后实测 708（P276 记账值 650 已过时，+58）：交互修整，没有新页面；P276 竖横排合一枚「当前方向 ⇄」+7（636→643）；  # P275 撤顶栏缩放三颗 + 空白处点两下回全局 +7（629→636）；P267 竖横排 + 小总览 +45；P265 蓝图式流程图 + 页头并进顶栏 +270（新文件接线面大，故放这里）
    "editor/mobile/editor_dialog.js": 190,  # P348 +33：ARIA 名称、焦点归还、Esc 全局关闭、Tab 焦点环
    "web/myonl-expr.js": 199,   # P358 新文件：从 core 拆出的安全表达式求值器。core 只留 VM，求值器可单独 node --check / 单独换。
    "web/myonl-core.js": 670,   # P358 -177：expr 求值器整体搬到 myonl-expr.js，core 只剩 6 行 require/挂载。P357 +208：手机 VM 补上 expr 求值器（变量/数字/字符串/四则/比较/and or not），@set 表达式、@if 表达式条件、选项 available 才不再和 Python 分叉。P335 +10：小游戏自己的存档（按名字存、done 收 save、存档/读档/重开都带上）。P325 +1：小游戏会话多存 args（名字后的参数原样交给 iframe）。P295 注册表允许只写一个入口串（string → {entry,title}，+4，578→582）；P294 变量回传白名单（+51，527→578）；P290 最小沙箱
    "web/myonl-layout.js": 150,
    "editor/editor_characters.js": 409,
    "editor/editor_snapshots.js": 242,
    "editor/editor_link.js": 185,   # P291 Release 全删后 /releases/latest 回 404，如实说「还没有发布过版本」而不是「没问到」（+6，179→185）
    "engine/webpack.py": 1115,   # P305 内联逻辑整体抽到 engine/minigame_inline.py，只留 _minigame_local_refs / _inline_minigame_page 两个壳（-163，1278→1115）；P301 整目录入口：_safe_minigame_entry 收「目录/」、_copy_minigames 整棵树 copytree 并把 entry 改写成 目录/index.html、单文件标 unsupported（+23，1066→1089）；P300 单文件 unsupported 合并 pack 那份（+5，1061→1066）；P295 外链入口：_safe_minigame_entry 收 http(s)、_is_remote_entry、外链不拷文件不内联并写「必须联网」（+24，1037→1061）；P294 入口进包（+63，974→1037）
}

# 区总量：允许区内互相搬行，区总不许涨。
AREA_CAP: dict[str, int] = {
    "editor/mobile": 6394,   # P395b +2：editor_mobile 只露中文短标签、展开就地不跳行（836）。P395 +71：外观二级页参数胶囊化（editor_mobile 834）。P394 +42：外观二级页数字徽章可点入直接填，按 min/max/step 夹一次再回灌滑杆。P389 ±0：状态栏观察者并进 tick 那行，检查结果一变就换算，不再等 700ms。P388 +2：竖屏长标题取 min(36vw, 100vw-258)，360/390 不再盖「预览」。P387 +2：700+ 矮横屏长标题取 min(36vw, 100vw-546)，右组不再被压。P385 +2：矮横屏优先表单，舞台封顶 230→200，台词框 256→286。P383 +12：网页版导出页没有 allSplit，改取 /api/script → /api/asset-scan 算素材+剧本体积，补的是首屏占位句变真数字。P358 +12：底栏模块等待 +9、44px 命中高 +3，修的是真实误触/无响应。P348 +44：弹窗 ARIA/焦点环/返回键接管/键盘避让/长列表跳过离屏绘制。P341 +17：素材备注详情/改写。P339 +7：导出页加「上次整库备份 + 卸载会清空」提示，单作品/整库备份透传 meta。P330 +78：多剧本文件导出/导入接线与导入后选中新作品（editor_export 1003）；P330b 文件页「取消接入」+9（ui-layout.css 693）。P323 视频抽帧当封面 +60（editor_home 1429）；P309 作品封面页 +113（editor_home）/+3（editor_trash）/+16（home.css 封面格子），同时把 P302 遗留的 100 行并入记账：5675→5764P385 +2：矮横屏优先表单，舞台封顶 230→200，台词框 256→286。P383 +12：网页版导出页没有 allSplit，改取 /api/script → /api/asset-scan 算素材+剧本体积，补的是首屏占位句变真数字。P358 +12：底栏模块等待 +9、44px 命中高 +3，修的是真实误触/无响应。P348 +44：弹窗 ARIA/焦点环/返回键接管/键盘避让/长列表跳过离屏绘制。P341 +17：素材备注详情/改写。P339 +7：导出页加「上次整库备份 + 卸载会清空」提示，单作品/整库备份透传 meta。P330 +78：多剧本文件导出/导入接线与导入后选中新作品（editor_export 1003）；P330b 文件页「取消接入」+9（ui-layout.css 693）。P323 视频抽帧当封面 +60（editor_home 1429）；P309 作品封面页 +113（editor_home）/+3（editor_trash）/+16（home.css 封面格子），同时把 P302 遗留的 100 行并入记账：5675→5764
    "web": 5740,   # P358 +22：core 拆出 expr（-177）但新文件 +199，净增 22 行只为把求值器从 664 行 VM 里分开。P357 +209：core +208 是 expr 求值器，player +1 是选项 available/forced 过滤；这是补双内核语义缺口的新能力，不是搬行。P336 +141：player 标题壳、浅色阅读全套、全局短提示。P335 +10：core 小游戏内存档（按名字存、done 收 save、存档/读档/重开都带上）；player 行数不变。P300/P301 +30：player 8（小游戏 init 一帧）+ core 21（minigameInitVars 白名单与挂到 vm）+ 1；前 P296 +6 全部是 player 那块 SYS 常量（配色统一，无新功能）；P295 player +95 / core +4；P294 core +51 / player +18；P291 +8
}

# 超过这个行数的 js/css 必须出现在某张预算表里，不许有「没人管的巨型文件」。
BIG_FILE_LINES = 400


def _lines(p: Path) -> int:
    return len(p.read_text(encoding="utf-8", errors="ignore").splitlines())


def _area_total(prefix: str) -> int:
    total = 0
    for p in ROOT.glob(prefix + "/*"):
        if p.is_file() and p.suffix in (".js", ".css"):
            total += _lines(p)
    return total


def _area_of(rel: str) -> str:
    if rel.startswith("web/"):
        return "web"
    if rel.startswith("editor/mobile/"):
        return "editor/mobile"
    return ""   # 不在任何有区总量上限的区里：只管自己那一行上限


@pytest.mark.parametrize("rel,cap", sorted(HOT_FILES.items()))
def test_hot_file_cap(rel: str, cap: int) -> None:
    p = ROOT / rel
    assert p.is_file(), "%s 不见了（挪走/改名就要同步这张表）" % rel
    n = _lines(p)
    if n <= cap:
        return
    area = _area_of(rel)
    if not area:
        assert False, "%s 涨到 %d 行，上限 %d（+%d）—— 这张表只许降。" % (rel, n, cap, n - cap)
    atotal = _area_total(area)
    assert atotal <= AREA_CAP[area], (
        "%s 涨到 %d 行（上限 %d），而且 %s 区总量 %d 也超了上限 %d —— 这不是搬行，是净增。"
        "要么在本区删掉等量行，要么改表并说明为什么非涨不可。" % (rel, n, cap, area, atotal, AREA_CAP[area])
    )


@pytest.mark.parametrize("area,cap", sorted(AREA_CAP.items()))
def test_area_total_cap(area: str, cap: int) -> None:
    got = _area_total(area)
    assert got <= cap, "%s 区总量 %d 行，超上限 %d（+%d）—— 区内搬行可以，净增不行。" % (
        area, got, cap, got - cap)


def test_no_giant_file_outside_budget() -> None:
    """任何一个 >400 行的 js/css，必须能在两张预算表里找到名字。"""
    from tests.test_p173_file_budget import FILE_BUDGET

    known = set(FILE_BUDGET) | set(HOT_FILES)
    stray = []
    for p in list((ROOT / "editor").rglob("*.js")) + list((ROOT / "editor").rglob("*.css")) + list((ROOT / "web").glob("*.js")):
        if _lines(p) > BIG_FILE_LINES:
            rel = str(p.relative_to(ROOT)).replace("\\", "/")
            if rel not in known:
                stray.append("%s(%d)" % (rel, _lines(p)))
    assert not stray, "这些大文件不在任何预算表里（又会变成没人看管的黑洞）：%r" % (stray,)







