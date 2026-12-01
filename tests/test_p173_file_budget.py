# -*- coding: utf-8 -*-
"""P173：单文件体积预算 —— 只许降，不许涨。

为什么有这一条：引擎已经长到 `editor_main.js` 3394 行、`editor.py` 2992 行、
`editor.css` 3322 行。这类文件继续膨胀的代价不是「看着烦」：

- 改一处要通读全篇，改错的风险随行数线性涨；
- 测试失败时定位不到是哪块逻辑，只能 grep；
- 新人（包括以后的我自己）不敢动，于是所有新功能继续往同一个文件里塞，越滚越大。

所以把**今天每个大文件的行数**记成天花板。任何一次提交让某个文件比记录更高，
这条就红 —— 逼着要么拆，要么把新东西放到新文件里。

怎么降：拆出去之后把数字跟着往下调。**不许往上调**，
涨了说明又往老文件里塞东西了，那不是"这次特殊"，那是没守规矩。

参考线（不是硬指标，是提醒）：
    800 行   —— 一个模块还看得完
    1500 行  —— 开始需要目录/分节注释才能导航
    3000 行  —— 已经到了该拆的地步
"""
from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]

# 上限 = 记账当天的实际行数 + 一点注释余量。降了要跟着降。
#
# 唯一允许的例外：新增确实是修复所必需（比如版面错位非加几行 CSS 不可）。
# 那时候调高上限可以，但必须做到两件事：
#   1) 提交信息里写清为什么涨、涨了几行；
#   2) 先找过"能不能顺手删掉等价行数"——找不到才涨。
# 不许做的：为了让自己这次的提交变绿，把上限一把抬高几十行。那这条测试就白设了。
FILE_BUDGET: dict[str, int] = {
    "editor/files_store.js": 449,   # P330 多剧本数据层 + 手机「剧本文件」页：新建/切换/重命名/删除、@include 接入/取消接入与展开、整部作品展开并带来源行号。P331 rootTextMap +25 行，449 行。
    "editor/editor_main.js": 2350,   # P352：卡片视图 + 检查器/补全 + 撤销/面包屑/行号拆出，3464→2350；主脚本只留装配与其余编辑器逻辑
    "editor/editor_assets_ext.js": 448,  # P375 +65：手机上把逐卡「设为封面」收进大图动作区，新增大图封面按钮与打开态监听，383→448
    "editor/editor_assets_mobile.js": 132,  # P376：手机素材页头快捷条 + 带字动作表 + 安卓返回键接管 + 非剧本页藏行号，新文件
    "editor/editor_card_view.js": 522,  # P352：卡片视图工厂，新文件；依赖由 editor_main.js 显式传入，卡片状态仍留在工厂内
    "editor/editor_card_ops.js": 122,  # P360：@voice/@cg/@fg/@camera/@transition 的表单与回写；从卡片视图拆出，避免 522 行预算被表单撑破
    "editor/editor_inspector.js": 498,  # P352：属性检查器 + 自动补全；只碰源码行与表单字段
    "editor/editor_editor_state.js": 195,  # P352：撤销栈 + 面包屑 + 行号

    "editor/editor_pro.js": 2184,    # P331 +14：桌面整部作品检查/预览读根剧本，并在整部预览时不跟随章节光标行
    "editor/editor_uidesign.js": 1253,  # P399 拆出预览引擎到 uidesign_stage 后 1518→1230；P404 外观脏标记 +23
    "editor/editor_uidesign_stage.js": 305,  # P403 预览加真实台词条、比例标签与快捷栏图例，275→305
    "editor/editor_uidesign_copy.js": 44,  # P400 读第一屏台词；P402 再读首屏 @bg
    "editor/gal_offline.js": 2212,   # P341 +10：素材备注写进 meta（info 带 note / setNote 只改写字符，不碰 dataUrl、不让试玩缓存失效）。P340 +29：同一份剧本/素材连续试玩复用上次成品；素材版本号区分「内容变了」和「只改备注」。P339 +9：整库/单作品备份带素材 meta，导入按 meta 还原；导出页记录上次整库备份时间。P338 +180：导入先认文件头再真解码（图片/音视频/字体分开判）、素材记录带 meta 并新增 MYONLAssets.info、/api/import 与 /api/assets/meta 补校验与摘要；P337 +23：lib-delta 增量合并，1960→1983；P330 +10：保存/新建/预览/APK/网页版构建改走 MYONLFiles（多剧本 rootText 展开 @include，导出前抓 include 错误）。P325 +50：视频导入抽一帧 240 边当预览封面（videoThumb），游玩仍用原片；列表不再解码整段视频。另加 MYONLIncludes 多文件 @include 递归展开（手机一次选多个 .gal 导入）。P307 +8：引用口径/缺口提示整块搬进新文件 editor/offline_refs.js（-100 余行），这里只剩接线：/api/thumb 认 folder、/api/home 改按引用计数、导出条挂缺口行；拆完仍多 8 行，已无可顺手删的等价行。P299 +5：成品报告与 APK 提示带上小游戏条数（buildPackHtml 多返回 minigames）；   # P298 手机端也补上小游戏注册表（mgNameOk/mgEntryProblem/mgOf/mgRows/mgSave/mgConfig + GET·POST /api/minigames + 打 APK 与导出网页两处 config 带上它，+79，1775→1854）；P288 手机适配层 /api/config 如实返回 browser 退化（storage_mode/writable/fallback_reason，+6，1769→1775）；P279 示范案例重做 5 幕 15 句 2 分支汇合、删 @music（随包无音频体，留着预览弹红条），1770→1769（-1）；P197d 两条写正文的路都拍快照并等快照提交（+18，1745→1763）；P184b 入库不缩、另存缩略图 +24；P188 +40 补 POST /api/import；P190 +3 /api/new 收 text 种子
    "editor/editor_scene.js": 1157,  # P285 舞台预览段（背景/视频/角色贴片 + 拖动定位）整块拆到 editor_scene_stage.js，1282→1152（-130）；P279 场景列表改成一幕一行摘要 + 素材收进唯一 .sf-asset 区块，结构改造未涨行（1282→1282）；P274 场景页「底板」条 +8（背景/视频/音乐搬出折叠 + 补间默认值，1266→1274）；P273 演出面板钩子 +59
    "editor/editor_scene_stage.js": 160,  # P285 舞台预览段新文件：chipPercent/placeChip/renderStage + 拖动监听，宿主闭包经 window.__sceneHost 取活值
    "editor/editor_perf.js": 334,    # P274 第 6 条指令 @anim 的整套（scan/line/card/read + 22 条缓动中文标签 + 角色候选，+70，262→332）；P273 新文件（5 条指令）
    "editor/editor_strip.js": 60,    # P183 分镜带（一句一张卡），新文件
    "editor/strip.css": 86,           # P279 清 sf-sec-char / #sfChars 死选择器（旧「底板」标签已删），100→86（-14）；P183 分镜带样式，新文件
    "editor/asset_thumb.js": 50,     # P184b 缩略图生成（240 边，只给列表看，不动原图），新文件
    "editor/editor_draft.js": 421,   # P293 +1：窄条打 data-orphan，桌面端「已保存」态就此隐掉（状态栏已有一模一样的字）；P198 静默草稿 + 恢复 + 保存状态窄条（含窄条只在自己那屏显示）；P198.1 加 orphan 挤槽（+40，303→408），新文件
    "editor/editor_lint.js": 271,    # P325 +1：@plug 改成提醒（JS 注册表可演），@include 仍按错误。P291 手机端写不进去的两条（@plug / @include）在体检里按错误报行号，只在 opts.mobile 开（+10，260→270）；P199a 剧本体检（5 条规则）+ 查找替换（默认只动台词）+ 过滤，纯函数，新文件
    "editor/editor_find.js": 465,    # P291 lintOpts() 带 mobile（+2，463→465）；P279 撤掉右下角 46×46 查找浮钮（生成与注入 CSS 全删，入口改走 ⋯「查找台词」），490→463（-27）；P199a 查找替换界面层：浮层 + chips + 结果列表 + 替换后即时体检 + 一次撤销 + 中英切换，新文件
    "editor/i18n.js": 130,           # 界面词典：按键按业界术语（Find/Replace All/Problems/Cast/Lines），一处收口，新文件
    "editor/editor_tryplay.js": 172, # P201 编辑器内整篇试玩：把导出的成品 HTML 塞进全屏 iframe（与导出共用一条构建），新文件
    "editor/editor_shell.js": 1054,  # P330 +1：文件菜单加「剧本文件」入口。P324 小游戏列表加「测试」按钮 + 入口预览（+12，1041→1053）；P298 openMinigameDialog（自建遮罩面板 + 列表 + 增删 + 窄屏一行一项，+108，900→1008）；P197b 底栏「导出」收成导出页 + 素材先关覆盖层 +9（874→883）；P258 say() 加兜底提示条 +10（887→897）——单文件版没有 window.toast，菜单里的导出提示原本全部静默
    "editor/mobile/ui_polish.js": 549,   # P188 主链路收口 + P189 结构两层（模式槽/预览浮条/空态合成/外观入口）+ P190 场景页时序兜底（场景列表重扫 + 空态恢复 + 空舞台占位 + 重扫不弹 toast）；P194 移进 mobile/，路径随搬迁改；P404 保存状态并入外观脏标记
    "editor/ui-fix.css": 345,   # P348 手机弹窗键盘避让 +4；P279 素材区块改一行一项、角色主行/副行收口，结构改造未涨行（341→341）；P277 空轨道收掉 + 分界线 +7（330→337）；   # P276 空态预览整块砍掉 -8（占位块/灰字/比例三行一起删，336→328）；     # P274 底板条样式 +9（.sf-base / .sf-base-cell / 44 高 select，327→336）；P186 手机外壳 + P188 主链路样式 + P189 结构两层（浮条/场景 order/外观预览置顶）+ P190 空舞台占位（宽度显式给，否则 padding 撑高的舞台会塌成 0），新文件；P268 空舞台改成跟真舞台同比例（+3 行：height:0/min-height:0/padding-bottom 一行落点 + 两行注释）
    "editor/perf.css": 21,        # P273 演出面板样式（新文件，不收进 3471 的 editor.css）
    "editor/editor.css": 8,   # P352：根样式拆成 6 个组件（css/00-tokens…50-scene），入口只剩 1 行说明 + 6 行 @import；规则总数不变
    "editor/mobile.css": 7,   # P352：移动端根样式拆成 5 个组件（css/mobile/00-shell…40-scene），入口只剩 1 行说明 + 5 行 @import
    "editor/css/00-tokens.css": 105,
    "editor/css/10-workbench.css": 234,
    "editor/css/20-panels.css": 298,
    "editor/css/30-shell.css": 335,
    "editor/css/40-pro.css": 582,
    "editor/css/50-scene.css": 270,
    "editor/css/mobile/00-shell.css": 318,
    "editor/css/mobile/10-editor.css": 278,
    "editor/css/mobile/20-home.css": 554,   # P395 +62：外观二级页改「大预览 + 2 列胶囊」；P403 +5 预览台词条，+1 快捷栏图例，+2 收起点空白提示与满屏 margin 复位；P405 +41 对话框位置方向盘
    "editor/css/mobile/30-export.css": 356,   # P396 +16：舞台默认回 16:9（去 36%/168 两处裁切）、竖屏幕名并一行、导出横屏三列；P384 +5 收到 102 底账
    "editor/css/mobile/40-scene.css": 378,
    "engine/editor.py": 1858,    # P351：预览/检查/补全与工程生命周期按路由拆到 editor_preview_api.py / project_api.py，2282→1858；P349：素材 API 切到 editor_asset_api.py、发行出口切到 editor_release_api.py，3148→2282；P330 +1：/files_store.js 路由。P324 小游戏「测试这一条」：/minigame/ 前缀路由 + _serve_minigame_file（+1，3143→3144）；P298 GET/POST /api/minigames 两条路由 + _get_minigames/_set_minigames（只碰 minigames 键，+30，3097→3127）；P288 _probe_dir_writable 运行时真写探测 + /api/config 增 storage_mode/writable/fallback_reason（+30，3067→3097）；P290 把复制/改名/选目录三个处理体抬到 engine/project_api.py（3078 实测，cap 未涨）；P285 加 /editor_scene_stage.js 路由与 _serve_scene_stage_js（+4，3063→3067）；P199a 加 /editor_lint.js /editor_find.js /i18n.js 三条路由与 serve 方法（+15，3043→3058）
    "engine/editor_asset_api.py": 398,  # P349 素材清单/读取/导入/网址抓取，新文件
    "engine/editor_release_api.py": 560,  # P349 可迁移包/单文件/APK/打包任务，新文件
    "engine/editor_preview_api.py": 237,  # P351 检查/预览/补全/卡片转文本四个路由处理体，新文件
    "engine/editor_project.py": 432,  # P351 追加工程配置读写 + 方向/画布尺寸辅助（原路径/多文件辅助仍在）
    "engine/project_api.py": 271,  # P351 扩成工程生命周期：工作台/切换/新建/方向/体积；P290 复制/改名/选目录
    "engine/parser.py": 1089,   # P325 +2：@minigame 名字后可带任意参数（args 数组，原样给小游戏）。P289 @minigame 解析分支 + 还原写回 + 支持清单文案（+7，1080→1087）
    "engine/minigame.py": 178,   # P298 加写入口 entry_problem/add_entry/drop_entry/entries（编辑器面板与手机端离线内核共用这一口径，+72，100→172）；P289 小游戏注册表校验纯函数（validate / validate_instructions），新文件
    "engine/naming.py": 54,     # P287 跨端同名后缀纯规则（safe_name / unique_name），新文件
}


def _lines(p: Path) -> int:
    return len(p.read_text(encoding="utf-8").splitlines())


def test_大文件不超预算():
    """超预算 = 又往老文件里堆了东西。要加功能就加在新文件里。"""
    over: list[str] = []
    for rel, cap in FILE_BUDGET.items():
        f = ROOT / rel
        assert f.is_file(), f"预算表里的文件不存在了：{rel}（改名或删了要同步这张表）"
        n = _lines(f)
        if n > cap:
            over.append(f"{rel} {n} 行 > 预算 {cap}（超 {n - cap} 行）")
    assert not over, (
        "文件超预算，只许降不许涨：\n  " + "\n  ".join(over)
        + "\n正确做法：把新增逻辑放进新文件；或者先把这块拆出去再降预算数字。"
    )


def test_预算表里的路都真实存在():
    """防呆：预算表写错路径会静默放过（上面那条已经断言，这里再单拎出来说明后果）。"""
    missing = [rel for rel in FILE_BUDGET if not (ROOT / rel).is_file()]
    assert not missing, f"预算表指向了不存在的文件：{missing}"


