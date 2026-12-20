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
    "web/myonl-player.js": 5360,  # P520 +50：主色派生（_rgbOf/_hslOf/_hslCss/accentFaces + 面/字/淡底三支）与替换硬编码蓝。换配色不是新功能，但模板主色是饱和原色，直接铺面就是塑料色，只能在播放器里做一次降饱和/夹亮度；拆出去要跨闭包读 theme.primary 与面板深浅（pale），故随播放器涨。  # P490 +108：sparkle/flare/barrel 三种 @vfx（buildSparkles 固定种子落点、四级星芒贴图、
    #   横向光带 + 核 + 径向渐隐、三帧放大加法叠 + 四角乘暗），补原作 vfx cam sparkle / flare / barrel_hyper 31 处在两端整层缺失。
    # P485 +18：对话框底色/字色/名字色按 dialogue.default 覆盖（visual 读 panel/fg、
    #   panelFill 接受 tint、dlgStyle 让路给矩形档、浅底时正文与名字翻深色，并修掉「画完白框又盖一层不透明 surface」
    #   这处把白框涂黑的结构问题）。这是补「作品没法按原作用白底黑字」的跨端缺口；同批 P484 已把编辑器台词规则
    #   整块搬去新文件 editor/editor_say.js（editor_scene.js 净 −61），player 这边没有等量可搬处，故区总量不变、本文件涨 18。  # P481 +58：drawVfx（噪点瓦片 + 旋转拖影）+ vfxLevel 淡变，补原作 vfx noise / roll_lens_blur 在手机端整层缺失。          # P480 +55：drawUi（state.ui + 位移/缩放补间 + @paint ui_img 着色），接口在 drawScene 之后、章节卡与对话框之前。补的是原作 ui_img 图层在网页端完全没有。P475 +41：@glow 叠光（state.glow、事件分支、glowLevel/drawGlow、drawScene 里压在 drawTint 之后）。P472 +4：@camera place（原作 move(cam) 的绝对机位）。P470 +23：@box hide/show 的 state 字段、事件分支、绘制顺序里的 boxHiddenNow 判空，属于补原作 box_hide_show 的双端缺口。P461 +48：@tint 全屏调色层（事件落到 state.tint + drawTint 混合绘制），拆出去要跨闭包拿 canvas 与 30 多个状态，故随播放器涨。 P357 +1：选项事件按 available 过滤；全不可选时 forced 不暂停。P336 +141：标题页三出口（设置/读档/退出）+ 650ms 入场 + 阅读底色深/浅（对话、选项、幕/字幕渐变都换，不能只换字色）+ 顶安全区探针 + 全局短提示（没有存档/网页退不了必须看得见，原先 notice 只在存档面板 footer 里画）；全是播放器闭包内的成品壳，拆出去要跨闭包传 30 多个状态，本轮不拆，故净增。P335 行数不变：init 同一行带 save、done 传 save；P325 +37：@plug 改 JS 注册表（MYONLRegisterPlugin + toast/shake/flash 三条内置效果，未知插件只提示一次）；@minigame init 多带 args；不删原有逻辑，净增 37。P296 配色统一：+6 行只加一块 SYS 常量（底/面板/线/墨/次/暗/强调）并把外壳与卡面的散写色改成引用它，没有新逻辑；P295 小游戏层重做（+95，4428→4523）；P294 结果写回（+18，4410→4428）
    # P473 +29：@blur 镜头模糊（state.blur 字段、blur 事件分支、blurPx 计算、drawScene 里给 canvas 设 filter）。原作 vfx cam lens_blur/gaussian_blur 共 40 处，之前整块丢弃。
    "editor/mobile/editor_home.js": 1471, # P409 +12：设置页加「更新日志」入口、当前版本值、点击进子页，数据由 release_notes.js 带；P407d +9：安卓返回先退外观分组/再关整页，避免退回工作台；P396 +3：启动时显式把 --sf-pad 设为 16:9，别再落到 CSS 的 36% 宽扁兜底。P395b 实测 1447。
    "editor/mobile/release_log.js": 90,   # P410 新文件：只读数据渲染；schema 不匹配/数据缺失给可读兜底，不在生成器里写页面。
    "editor/mobile/editor_mobile.js": 966,  # P408 +3：800ms 摘要刷新的早退条件拆开写（后台/宽屏/没有分组列表都直接返回），避免手机端空转；P405 +127：对话框「横向/纵向偏移」两枚胶囊改成 128×128 二维方向盘（拖动映射到 offset_x/offset_y、侧栏直填、归中、方向键），旧滑杆行只在桌面保留、手机端隐藏；值域从控件 max 读取，居中时归中不可点。这是新增定位交互，不是搬行。P395b +2：只露中文短标签（button_width/icons 不再给用户看）、展开就地不跳行；净增 2，不是搬行。P395 +71：外观二级页参数收成 2 列胶囊，点开才出滑杆；展开项置顶、下拉也收 2 列胶囊。新交互，不是搬行。P394 +42：数字徽章 contenteditable
    "editor/mobile/editor_trash.js": 767,  # P406 +2：矮横屏菜单上下都塞不下时改贴卡片右侧，不再压住被点的卡。P341 +17：素材详情加备注，点「改备注」走 prompt 写回 meta；留空保存就是删备注。P338 +69：素材卡补一行「大小 · 尺寸/时长 · 加入时间」与点击详情（MYONLDialog.info），679→748。P309「⋯」菜单加一行「换封面」（+3，676→679）；P257 一天内 131→676
    "editor/mobile/editor_export.js": 1003,  # P330 +69：多剧本 .myonl/zip 导出导入带 files/active/root，目录与 zip 收集全部 .gal，导入后选中新作品，文案改成软件通用术语。P287 命名标记块 + 导入/复制接入共享后缀规则（myonlSafeName/myonlKey/myonlUniqueName，+16，652→668）
    "editor/mobile/ui-layout.css": 711,   # P512 +8：顶栏重排（返回键回最左、场景「⋯」收右、横屏分段控件负责推开右边），原来 ⋯ 排在返回键左边、横屏左边空 226px。P395b 实测 703（旧记账 699 已过时）；P358 +3：更多菜单七行/外观分组十行从全局 button 的 28px 恢复到 44px 命中高。
    "editor/mobile/home.css": 242,
    "editor/mobile/ui_layout.js": 713,   # P512 +3：返回键改成量尺寸判「有没有上一级」（upTarget），手机壳里 .scn-back/#sceneClose 是 0×0，只看 class 会把返回键吃掉、进了作品回不去。P395b 实测 710（旧记账 708 已过时）；P302 手机下拉刷新/顶栏一行高后实测 708。
    "editor/mobile/editor_dialog.js": 190,  # P348 +33：ARIA 名称、焦点归还、Esc 全局关闭、Tab 焦点环
    "web/myonl-expr.js": 199,   # P358 新文件：从 core 拆出的安全表达式求值器。core 只留 VM，求值器可单独 node --check / 单独换。
    "web/myonl-core.js": 900,   # P481 +6：@vfx 进 OPS、state.vfx 字段、VM 分支、存档写入、读档兜底、restart 清空（与桌面 runtime 的 state.vfx 一一对应）。补的是原作 vfx noise / roll_lens_blur 在手机端整层缺失。   # P480 +22：@ui 进 OPS、state.ui 字段、VM 分支（含 secs/t0）、存档写入、读档兜底、restart 清空。补的是原作 show/hide/move(ui_img) 整层缺失。P470 +1：@box 进 VM 分支（返回 box 事件）。P465 +108：台词富文本解析进 core（parseRich/stripRich/richLines，约 110 行）。这是补「网页端一个富文本都没有、标签直接画到 canvas 上」的双端缺口，不是搬行；之所以不单开 myonl-richtext.js，是因为网页包在内联时按 PLAYER_FILES 固定顺序拼（engine/webpack.py / webrelease.py / gal_offline.js 三处清单），单开文件要同时改三处装配，收益不抵风险。P461 +10：@tint 进 OPS 白名单并在 VM 里落到 state（字段与桌面 runtime 对齐）。P358 -177：expr 求值器整体搬到 myonl-expr.js，core 只剩 6 行 require/挂载。P357 +208：手机 VM 补上 expr 求值器（变量/数字/字符串/四则/比较/and or not），@set 表达式、@if 表达式条件、选项 available 才不再和 Python 分叉。P335 +10：小游戏自己的存档（按名字存、done 收 save、存档/读档/重开都带上）。P325 +1：小游戏会话多存 args（名字后的参数原样交给 iframe）。P295 注册表允许只写一个入口串（string → {entry,title}，+4，578→582）；P294 变量回传白名单（+51，527→578）；P290 最小沙箱
    "web/myonl-layout.js": 150,
    "editor/editor_characters.js": 411,   # P509 +2：open() 挡住事件对象当名字（点「角色」会塞进 [object PointerEvent] 空角色）
    "editor/editor_snapshots.js": 242,
    "editor/editor_link.js": 185,   # P291 Release 全删后 /releases/latest 回 404，如实说「还没有发布过版本」而不是「没问到」（+6，179→185）
    "engine/webpack.py": 1115,   # P305 内联逻辑整体抽到 engine/minigame_inline.py，只留 _minigame_local_refs / _inline_minigame_page 两个壳（-163，1278→1115）；P301 整目录入口：_safe_minigame_entry 收「目录/」、_copy_minigames 整棵树 copytree 并把 entry 改写成 目录/index.html、单文件标 unsupported（+23，1066→1089）；P300 单文件 unsupported 合并 pack 那份（+5，1061→1066）；P295 外链入口：_safe_minigame_entry 收 http(s)、_is_remote_entry、外链不拷文件不内联并写「必须联网」（+24，1037→1061）；P294 入口进包（+63，974→1037）
}

# 区总量：允许区内互相搬行，区总不许涨。
AREA_CAP: dict[str, int] = {
    "editor/mobile": 6635,   # P410 +69：release_log.js 渲染器从生成器拆出（数据 1 份、页面代码 1 份）；P409 +12：设置页「更新日志」入口与子页（home.js +12）；数据文件在 editor/release_notes.js，不进 mobile 区。P408 +11：ui_polish 台词预览缓存/不可见早退 + 20-home 预览错误层 + editor_mobile 定时器早退；P407d +9：安卓返回逐层退（分组→外观页），home.js 新增 9 行；P406 +4：矮横屏浮层改贴卡片右侧（editor_trash）+ 顶栏三颗 44px、作品名改跟返回键走。P405 +127：对话框位置二维方向盘（拖动/直填/归中/键盘），新增定位交互。P396 +9：舞台默认 16:9 三项（home/export/ui-fix）+ 导出页作品名；P395b 实测 6394。
    "web": 6600,   # P520 +68：player +50 是主色派生与替换硬编码蓝；core 未动，差额留作后续调色余量。换配色的成本全在播放器这一侧，拆文件要跨闭包，故整块记在 web 区。   # P490 +108：player 补 sparkle / flare / barrel 三种画面特效（桌面端 draw_vfx.py 同批）。   # P481 +73：player +58（drawVfx）、core +15（@vfx 落 state 与存档），补原作画面特效在手机端整层缺失。   # P480 +77：player +55（drawUi 与补间）、core +22（@ui 落 state/存档），补原作 ui_img 图层在手机端整层缺失。P475 +49：player +41（@glow 的 state 字段、事件分支、glowLevel/drawGlow 与绘制顺序）、core +8（glow 进 OPS 并落 state）。补的是原作 vfx cam mix_add/glow/flare 整屏叠加光在两端全缺。P472 +4：player 的 @camera place 分支。P470 +22：player +21（@box 状态与绘制跳过）、core +1（@box 分支）。 补的是原作 box_hide_show 的对话框显隐，两端原本都没有。P467 +15：player +15（章节卡期间跳过台词/选项 + 避头尾常量与断点处理），补的是两端不一致与标点孤行，不是搬行。P467 +15：player +15（章节卡期间跳过台词/选项 + 避头尾常量与断点处理），补的是两端不一致与标点孤行，不是搬行。P465 +124：core +108（台词富文本解析）、player +16（折行前去标签 + 逐段绘制）。补的是网页端完全没有富文本的跨端缺口。P461 +58：player +48（drawTint）、core +10（tint op），补的是双端调色语义缺口，不是搬行。P358 +22：core 拆出 expr（-177）但新文件 +199，净增 22 行只为把求值器从 664 行 VM 里分开。P357 +209：core +208 是 expr 求值器，player +1 是选项 available/forced 过滤；这是补双内核语义缺口的新能力，不是搬行。P336 +141：player 标题壳、浅色阅读全套、全局短提示。P335 +10：core 小游戏内存档（按名字存、done 收 save、存档/读档/重开都带上）；player 行数不变。P300/P301 +30：player 8（小游戏 init 一帧）+ core 21（minigameInitVars 白名单与挂到 vm）+ 1；前 P296 +6 全部是 player 那块 SYS 常量（配色统一，无新功能）；P295 player +95 / core +4；P294 core +51 / player +18；P291 +8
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









