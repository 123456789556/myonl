# MYONL 引擎规格（engine_spec.md）

> 这份是**剧本语法与格式层面**的权威参考：指令全集、参数、存档结构、Python/JS API。
> 平台、打包产物、运行环境以 [README](../README.md)、[打包使用指南](desktop/打包使用指南.md)、
> [手机端编游戏](mobile/手机端编游戏.md) 为准；代码怎么组织见 [架构说明](架构说明.md)。
>
> 剧本是纯文本 `.gal`（UTF-8，兼容记事本另存的 BOM），每行一条指令，`@` 开头。
> 手机端解析器（`engine/parser.js`）与电脑端（`engine/parser.py`）逐字段一致，
> 由 `tools/pack_diff.py` 拿 `games/` 下全部工程对拍。

## 1. 架构与模块边界

```
剧本.gal
   │
   ▼
engine/parser.py（解析）── 指令白名单校验 + GalSyntaxError
   │
   ▼ list[dict] 指令列表
engine/runtime.py（解释器 / GameState）
   │
   ▼ dict 快照（含持久化展示层状态）
engine/renderer.py（无状态渲染，读 snapshot）
   │
   ▼ pygame.Surface 逻辑画布 1280×720，letterbox 等比缩放
engine/ui.py（玩家侧 UI 状态机）
engine/save.py（GameState ↔ JSON 存档 + 缩略图 + 全局 persistent）
engine/data.py（settings.json / 素材定位 / 中文字体查找）
engine/timeline.py（镜头 / 转场 / 立绘补间 / 停留调度，不进 GameState）
```

**模块依赖单向**：`parser → runtime → demo → renderer / ui`；`save / data / timeline`
依赖 runtime 或 renderer；禁止反向 import（renderer/ui 不得 import runtime）。
**数据流铁律**：剧本与引擎代码分离；脚本状态存于 GameState；渲染器只读 snapshot，
不反向改状态；展示层瞬时动画（震动、补间过程）只在 renderer 内部 Timeline，不进存档。

### 1.1 GameState 主要字段

```python
{
    "script": str,                 # 剧本路径
    "stack": [[list_id, index]],   # 栈帧：当前在哪个指令列表的第几条
    "bg": str | None,              # 当前背景图名
    "music": str | None,           # 当前背景音乐名
    "video": {"name": str, "fps": int, "movie_file": bool,
              "loop": bool, "mute": bool} | None,
    "sprites": [{"char", "expr", "anim", "pos", "scale", "z", "layers"}],
    "vars": dict,                  # 脚本变量
    "characters": {name: {"color": str}},
    "history": [{"char": str | None, "text": str}],
    "pending_choice": {"options": [...], "cursor": int} | None,
    "pending_wait": {"seconds": float} | None,
    "finished": bool,
    "gallery": list[str],           # 已解锁 CG 名（进存档）
    # ---- 持久化展示层状态（读档后 renderer 复原画面）----
    "fg": {"name", "x", "y", "alpha"} | None,
    "camera_zoom": float,
    "anim_final": {char: {param: float}},
}
```

---

## 2. 指令表

> 计数口径：下表按**指令种类**列。`@[角色]` / `@` / `@[[…]]` 是台词的三种写法，
> 不算独立指令；`@plug:` 是插件前缀。手机端边界在第 2.9 节单独列出。

### 2.1 对话与角色

| 指令 | 语法 | 示例 | 说明 |
|---|---|---|---|
| `@character` | `@character 名字 #RRGGBB [kind=布局]` | `@character 林晚 #c8ffc8` / `@character 旁白 #ffffff kind=nvl` | 注册角色 + 对话颜色；`kind=` 绑定对话框布局（缺省 default）；不登记也能用方括号台词 |
| 台词 | `@[角色] 文本` / `@ 文本` / `@` 换行 / `@[[…]]` | `@[林晚] 你好。` / `@ hello world!` / `@[[林晚]] 那年夏天……` | 方括号 = 角色台词（无需登记，括号不显示；`@[林晚]` 后换行写台词也行）；`@[[角色]] 文本` = 整屏独白（NVL）；`@[[整段文字]]` = 整屏旁白；`@` 后空格或单独一行 + 下一行 = 旁白；旧的 `@ 已登记角色 文本` 写法继续有效 |

### 2.2 资源加载

| 指令 | 语法 | 示例 | 说明 |
|---|---|---|---|
| `@bg` | `@bg 图片名 [fadein=秒]` | `@bg classroom` / `@bg beach fadein=1.5` | 背景切换；`images/<名>.png/.jpg/.jpeg/.webp`；`fadein=` 本次黑场淡入时长（缺省 0.3s，一次性，不进存档） |
| `@music` | `@music 音乐名 [fadein=秒] [fadeout=秒]` | `@music op fadein=2.0` | 背景音乐；`audio/<名>.ogg/.mp3/.wav` |
| `@sfx` | `@sfx 音效名` | `@sfx click` | 一次性音效 |
| `@voice` | `@voice 配音文件名` | `@voice hello_eileen` | 给上一句台词配配音；`audio/<名>.ogg/.mp3/.wav` |

### 2.3 立绘系统

| 指令 | 语法 | 示例 | 说明 |
|---|---|---|---|
| `@show` | `@show 角色ID 表情 [anim=呼吸\|walk] [pos=左\|中\|右] [scale=0.5~2.0] [z=整数] [x=像素] [y=像素] [部位:素材]` | `@show 双叶 身体:默认 表情:微笑 pos=中 z=1` | 分层立绘；`anim` 默认呼吸；`pos` 默认中，也可 `left/center/right`；`x`/`y` 是相对默认位置的像素偏移；分层立绘逐个部位查素材 |
| `@hide` | `@hide 角色ID` | `@hide 双叶` | 撤下立绘（同时清掉 anim_final） |
| `@anim` | `@anim 角色ID 参数=起始~结束\|目标 秒数 [ease=曲线]` | `@anim 双叶 x=-100~0 0.8 ease=ease_out` | 立绘参数补间：x / y / alpha（0~1）/ scale（0.5~2.0）/ rotate（-180~180 度，顺时针为正）/ bright（0~2 亮度倍率）；曲线名取自 `timeline.EASINGS` |

### 2.4 视觉演出

| 指令 | 语法 | 示例 | 说明 |
|---|---|---|---|
| `@fg` | `@fg 前景名 [x=像素] [y=像素] [alpha=0~1]` / `@fg 无` | `@fg rain alpha=0.6` / `@fg 无` | 前景层贴图（画在立绘之上、UI 之下）；`无` 清除 |
| `@cg` | `@cg CG名称` | `@cg cg_end1` | 全屏 CG 展示（占满画面、屏蔽对话框，进 gallery 解锁） |
| `@camera` | `@camera pan 方向 秒数` / `zoom 起始 结束` / `shake 秒数 幅度` / `reset 秒数` | `@camera zoom 1.0 1.3` | 镜头控制；`zoom` 最终值进存档 |
| `@transition` | `@transition dissolve 秒数` / `wipe 方向 秒数` / `slide 方向 秒数` | `@transition dissolve 0.3` | 下一次背景切换时触发转场；方向 左/右/上/下（也可 left/right/up/down） |
| `@tint` | `@tint gray=0~1 color=#rrggbb alpha=0~1 secs=秒` / `@tint 无 [secs=秒]` | `@tint gray=0.6` / `@tint color=#3a5ca0 alpha=0.3 secs=1.2` | 全屏调色层：`gray` 去饱和、`color`+`alpha` 叠一层纯色，`secs` 是过渡秒数（0 立即）；只作用于场景层（背景+立绘+前景），对话框与 UI 不受影响；状态进存档 |
| `@wait` | `@wait 秒数\|毫秒数`（无单位默认秒） | `@wait 1.5` / `@wait 500ms` | 暂停推进到倒计时完（读档后续等恢复） |
| `@chapter` | `@chapter 章节标题 [secs=秒]` | `@chapter 第一章 雨夜` / `@chapter 幕间 secs=0.8` | 章节/幕间演出卡：黑场 + 标题渐显渐隐，播完自动恢复（时长缺省取 `pacing.chapter_fade`，同时暂停推进） |

### 2.5 流程控制

| 指令 | 语法 | 示例 | 说明 |
|---|---|---|---|
| `@label` | `@label 标签名` | `@label scene1_start` | 跳转目标标签 |
| `@jump` | `@jump 标签名` | `@jump scene1_start` | 跳到标签位置继续执行 |
| `@end` | `@end` | `@end` | 结束剧本播放，`state["finished"] = True` |
| `@set` | `@set 变量 += 数值` / `-=` / `=` / `@set 变量 = 表达式` / `@set 变量 = "字符串"` | `@set 好感 += 1` / `@set 名字 = "双叶"` | 变量操作；表达式支持变量、整数/小数、字符串字面量与 + 拼接、四则 +-*/、括号、比较、and/or/not |
| `@if` | `@if 条件:` + 缩进块；`@elif 条件:`；`@else:` | `@if 好感 > 50:` | 条件分支；支持 `and`/`or`/`not`/比较 |
| `@choice:` | `@choice:` + 缩进选项列表 | 见 2.6 | 暂停推进等待玩家选择 |
| `@video` | `@video 视频名 [file] [fps=N] [loop=0\|1] [mute]` | `@video rain fps=24` / `@video op file loop=1 mute` | 视频背景，两条通道见 2.8 |
| `@minigame` | `@minigame 小游戏名字` | `@minigame 密码锁` | 小游戏入口；名字在 config 的 `minigames` 注册表里登记。演到就停住给「开始 / 跳过」，小游戏跑在 `sandbox="allow-scripts"` 的 iframe 里，收到完成信号才继续；结果可以写回变量，见 2.10 |
| `@plug:` | `@plug:插件指令名 [参数...]` | `@plug:shake 1.0` | 插件入口；桌面走 Python `plugins/*.py`，手机走 JS 注册表，见 2.9 |
| `@include` | `@include 相对路径.gal` | `@include 章节/第一章.gal` | 顶层内联展开另一个剧本；手机端通过「剧本文件」页接入，单文件直接写会报错 |

### 2.6 `@choice:` 缩进格式

```
@choice:
  > 你走向便利店。 -> 结局A
  > 你转身回家。 -> 结局B
  > 打招呼: 好感 >= 3 -> 结局C

@label 结局A
@ 你推开了便利店的门。
@end
```

`@choice:` 单独一行；下一行起每条选项写成 `> 文本 -> 标签`，条件写在文本后
（`> 文本: 条件 -> 标签`，条件可省略）。同一组选项缩进必须一致；下一行不是 `>` 开头即选项结束。

### 2.7 台词写法与内联标记

| 写法 | 效果 | 示例 |
|---|---|---|
| `@[角色] 文本` | 普通对话框台词，**不需要** `@character` 登记 | `@[林晚] 你好。` |
| `@[角色]` + 换行 | 下一行整行作为台词 | `@[林晚]` / 下一行 `你好。` |
| `@[[角色]] 文本` | 整屏独白（NVL 布局） | `@[[林晚]] 那年夏天，风很长。` |
| `@[[整段文字]]` | 整屏旁白（无名字） | `@[[我忽然想起那年夏天。]]` |
| `@ 文本` | 旁白 | `@ 注意：请勿靠近。` |
| `@` + 换行 | 下一行整行作为旁白 | `@` / 下一行 `hello world!` |

边界规则：

- 单括号允许配平嵌套：`@[林晚[老师]] 你好。` → 角色名「林晚[老师]」；双括号 `[[...]]` 里不能再出现 `[` 或 `]`。
- **冒号没有特殊含义**：`@ 注意：请勿靠近` 是旁白，不会把「注意」当人名。
- 台词插值：`${变量}` 替换为变量当前值（未定义时打印中文警告并置空）。旧写法 `{变量}` 仍兼容，但只在变量**已定义**且名字不是 `b` / `i` / `color` / `size` 时替换。
- 富文本标记（只影响被包住的字，折行/分页仍按纯文本算）：`{b}…{/b}` 粗体、`{i}…{/i}` 斜体、`{color=#rrggbb}…{/color}` 变色、`{size=N}…{/size}` 字号（8~128px）；可嵌套，未闭合自动补到行尾，不认识的标签原样显示；字面花括号写 `{{` `}}`。

### 2.8 `@video` 两条通道

| 写法 | 通道 | 素材位置 |
|---|---|---|
| `@video 名 fps=24`（不写 `file`） | 帧序列 | `images/videos/名_001.png` 起连续编号（`.png` / `.webp`） |
| `@video 名 file` | 真视频文件 | `videos/名.mp4` / `.webm` / `.mov`；可追加 `loop=0\|1`（0 播完停最后一帧，1 循环，缺省 1）、`mute`（静音） |

`fps=` 只对帧序列有意义；`file` 形式接受但忽略 `fps=`。播放器同时只解一个视频，
切幕 / 切背景 / 读档 / 退出立刻释放。

### 2.9 手机端指令边界

`@include`：单文件文本里直接写会报错并指出行号；通过「剧本文件」页接入多个 `.gal` 后，检查、预览、导出按展开后的整部作品处理，成品里没有这条 op。

`@plug`：手机端可解析、可演。播放器内置 `toast` / `shake` / `flash`；其他名字可用 `MYONLRegisterPlugin` 注册 JS 效果；没注册的名字提示一次后跳过。桌面 Python 的 `plugins/*.py` 只在电脑运行时加载，不进成品。

手机端已覆盖：`@character` `@bg` `@music` `@sfx` `@show` `@hide` `@wait` `@chapter`
`@label` `@jump` `@end` `@set` `@if` `@video` `@voice` `@cg` `@fg` `@camera` `@transition` `@anim` `@minigame` `@plug`
+ `@choice:` + 文件级 `@include` + 台词行。完整边界见 [手机端编游戏](mobile/手机端编游戏.md)。

---

### 2.10 `@minigame` 协议：注册表、入口、变量回传

**注册表**（项目 `config.json` 顶层）：

```json
"minigames": {
  "密码锁": { "entry": "minigames/lock.html", "title": "密码锁" },
  "外部答题": "https://example.com/quiz.html"
}
```

`entry` 收三种入口：

- **项目内的 `.html` / `.htm` 相对路径**（不许绝对路径、不许 `..`）—— 单页小游戏，html 可以带着同项目内的 css/js/图片，跟作品一起发布；
- **项目内的整个目录**（`minigames/jump/`，以 `/` 结尾，里面必须有 `index.html`）——
  小游戏基本都是拿别的工具导出的（Construct / Godot / 手写 H5），旁边带着 js / css / 图片，
  只拷一个 html 必然白屏。整棵树跟着网页包走；手机端做不了这个（选不了文件夹）。
- **`http(s)://` 外部链接** —— 小游戏由外部站点提供，成品里直接连上去加载，不拷文件、不内联。
  代价是玩家必须联网，导出报告会明写这一条。

省事写法：一个名字直接对一个入口串（如上例 `"外部答题"`），标题就用名字，不用建对象。
名字没登记就带行号报错，并列出已登记的名单；登记了但入口文件不存在，导出时整条摘掉
（不让玩家点开才发现 404），缺文件原因进导出报告的 missing。

**怎么登记**（两种设备都行）：菜单 →「文件」→「更多…（进阶）」→「小游戏」，
填名字和入口，按「添加」；同名再添一次就是覆盖，每行右侧「删」去掉一条。

- 桌面：直接写进项目 `config.json` 的 `minigames` 键，`ui` / `theme` / `orientation` 原样不动；
  接口是 `GET` / `POST /api/minigames`（`{action:"add"|"remove", name, entry?, title?}`）。
- 手机：手机上根本没有 `config.json`（作品只存在 localStorage 里），所以注册表按作品另存一份，
  导出网页 / 打 APK 时再并进打包器的 config。手机上只有外链可填（没有文件选择器选不了本地 `.html`）。
- 填的是项目内文件但文件还没放：仍然收下，当场提示「玩的时候会跳过」，不等试玩那一遍才发现。

**两种包**：

- 网页包（文件夹）：入口 html 拷进包内同一相对路径，播放器用 `src` 加载；
  html 引用到的项目内 css/js/图片一并拷进包内同一相对路径（以前只拷 html，
  引旁边文件就是 404）。目录入口整棵树拷进包内，注册表里的 `entry` 改写成
  `目录/index.html`；
- 单文件成品 / 编辑器试玩：没有「旁边的文件」，入口 html 整段内联，播放器挂 `srcdoc`。
  里面项目内相对引用的样式表 → `<style>`、脚本 → `<script>`（`type` 属性原样保留，
  `type="module"` 不会被降级）、图片 → `data:` URI（`MIME_BY_EXT` 之外常见 webp/avif/ico/字体
  有兜底表，真正认不出的留原样不判死）。
  引用按入口 html 所在目录解析，`./a/b.js` 这种子目录写法可以。
  体积按内联后的 utf-8 总字节算：单条 ≤ 256 KB、合计 ≤ 2 MB；超了整条跳过，
  `unsupported` 里写明实测 KB 和两条上限。任何引用文件读不到 → 该条整体跳过
  （不是半内联），原因写人话，如「入口里的 css/xxx 没找到」。
  外链 `http(s)://` 不内联、保留原 URL；`//` 协议相对、`#` 锚点、`data:` 不碰；
  非 stylesheet 的 `<link>`（icon / preconnect 等）也不内联。
- **当前版本把原来那三个「带不走」收掉了**（实现抽到 `engine/minigame_inline.py`）：
  ① `type="module"` 的静态 `import` / `export … from` / 动态 `import()` 按依赖图递归摊平，
  每条说明符换成 `data:text/javascript;base64` 的自包含模块；`./a` 这种省略扩展名的也认。
  成环的图明确失败（递归内联表示不了环，硬塞只会得到跑不起来的半成品）；
  ② CSS 里的 `url(...)` 转 data URI，`@import` 递归内联，带媒体条件的用 `@media` 包住，
  不把 `print` 悄悄变成全局生效；页内 `<style>` 走同一套；
  ③ `srcset` 每个候选都单独内联（只内联 `src` 会白搭，浏览器优先用 `srcset`）；
  ④ 根路径 `/x` 按作品根解析、`..` 只要最终还在作品根里就允许，跑出作品根明确失败；
  ⑤ 整目录入口在单文件里按 `index.html` 走同一个内联器，不再整条跳过。
  仍然带不走、且会写进 `unsupported` 的只剩两类：包名 import（没有 node_modules 解析器，
  提示改成相对路径或先用打包工具做成单文件）、外链资源（离线成品要联网才拿得到）。
  网页包侧同步升级：拷贝阶段按同一套口径递归列出模块依赖与 CSS 内部引用，一起拷进包内。

**玩家看到的样子**：停住时整幅轻压暗，居中一行小游戏标题 + 一行说明
（「玩完回到这句，结果记进变量」）+ 蓝色「开始」；「跳过」是同行的纯文字，没有灰块、没有卡片底板。
点开始 → 全屏深色外壳（顶栏「小游戏 · 标题」，右上纯文字「退出」），iframe 铺满留 1px 发丝线。
玩完回到原句，画面顶端淡入一行「小游戏结果：分数 +5」，随后照剧本继续。

**小游戏怎么交卷**（在 iframe 里）：

```js
parent.postMessage({
  type: "myonl-minigame-done",
  vars: { 分数: 5 },                 // 可选：写回剧本变量（按变量当前类型收，≤64 字字符串）
  save: { level: 3, hp: 8 }           // 可选：小游戏自己的存档，按名字存，JSON ≤64 KB
}, "*");
```

**小游戏怎么读档**（可选）：iframe `load` 之后播放器会主动发一帧当前局面

```js
window.addEventListener("message", (e) => {
  const d = e.data || {};
  if (d.type !== "myonl-minigame-init") return;
  // d.vars 是那时的故事变量快照（只含剧本里已 @set 的、名字合法、≤32 个）
  // d.args 是 @minigame 名字后的原始参数数组
  // d.save 是这个同名小游戏上次交卷带回来的 save，没有就是 null
  // d.name / d.title 是注册表里的名字与标题
  startLevel(d.vars.轮次 || 1, d.save);
});
```

不监听也照常能玩：旧的小游戏不用改。这一帧解决的是"第二轮从零开始"——
猜数字第二局要接着上次的数、关卡要接着上次的分，都得先拿到局面。

**变量回传的白名单**（故意收紧，不是 bug）：

| 规则 | 结果 |
|---|---|
| 变量必须在剧本里已经 `@set` 过 | 否则不收（防小游戏凭空造变量，作者打错 `@if 通关` 不会被悄悄补上） |
| 按变量**当前类型**收 | 数字变量只收数字（字符串/布尔不收，`@if 分数 > 3` 不会被悄悄变成字符串比较）；字符串变量只收字符串 |
| 数字必须有限、绝对值 ≤ 1e9 | 否则不收 |
| 字符串 ≤ 64 个字符、不含控制字符 | 否则不收 |
| 一次最多写 32 个 | 多的一律不收并记日志 |
| `__proto__` / `constructor` / `prototype` | 直接拒 |

被拒的项不会静默：播放器控制台会打一行「@minigame 写回变量：分数=5｜没收：xxx（原因）」。

**沙箱与回落**：只给 `allow-scripts`，**不给** `allow-same-origin`，小游戏读不到作品存档 /
变量，也碰不到父页面 DOM —— 外链小游戏同样受这条约束（所以它也没法偷作品变量）。
玩完记 played；手动跳过 / 入口 404 / 15 秒超时都记 skipped 并继续往下走。

**仍然没做**：`@minigame` 多参数。手机端没有导入本地 html 小游戏的入口，注册表只能填外链（整目录与项目内 html
都要在电脑上填）—— 手机出成品里 `@minigame` 会按「未注册」带行号报错。
完整边界见 [手机端编游戏](mobile/手机端编游戏.md) 与 [开发者使用指南](desktop/开发者使用指南.md)。

---

## 3. 错误处理

| 错误类型 | 抛异常 | 含中文提示 + 1 起始行号 |
|---|---|---|
| 指令不存在 | `GalSyntaxError` | ✅ |
| 参数缺失 / 类型错 | `GalSyntaxError` | ✅ |
| 标签重复 / 未定义 | `GalSyntaxError` | ✅ |
| 角色重复定义 | `GalSyntaxError` | ✅ |
| 表达式非法（注入风险） | `GalSyntaxError` 包 `ExprError` | ✅（禁止 `__import__` / `open` / `subprocess` / 属性访问） |
| @if / @choice 缩进错误 | `GalSyntaxError` | ✅ |
| 视频不存在 / 音频不存在 | `RuntimeError` + `stderr` 警告 | ✅（降级静音 / 占位） |
| 存档 JSON 损坏 | `SaveError` | ✅（不崩溃） |
| 非法槽位（0 / 11 / -1 / 路径穿越） | `SaveError` | ✅ |
| 死循环（@jump 超 5000 次） | `RuntimeError` + 中文说明 | ✅ |

---

## 4. 存档 schema

存档文件：`<assets_root>/saves/slot_N.json`（N = `"quick"` 或 1~10）。缩略图：
`<assets_root>/saves/thumb_N.png`。卡片信息：JSON 顶层 `thumbnail_path`（只存文件名）、
`chapter_name`、`last_text`、`label`（锚点最近 label 名）。全局解锁：
`<assets_root>/saves/persistent.json`（跨存档持久）。

**线程安全**：settings.json 用 `os.replace` 原子替换；存档 JSON 先写临时文件再 replace。
存档锚点是「标签 + 偏移」，不是行号：剧本小改、加新章节，旧存档依然能读。

---

## 5. Python API 参考

### `engine.parser`

```python
parse_text(text: str, source: str = "<string>") -> list[dict]
parse_file(path) -> list[dict]
dump_text(instructions: list[dict]) -> str
dumps(instructions) -> str
loads(json_str) -> list[dict]
# 异常：GalSyntaxError（.line / .message / .source）
```

### `engine.runtime`

```python
Runtime()
rt.load(script_path)
rt.snapshot() -> dict
rt.step() -> dict
rt.choose(index)
rt.save(slot) -> str
rt.load_save(slot) -> dict
rt.pending_wait_seconds() -> float
rt.advance_wait(dt_seconds)
rt.set_var(key, value)
rt.seen_sprites() -> list[str]
```

### `engine.renderer`

```python
Renderer(size=(1280, 720), assets_root=".")
ren.render(state: dict, ui_view: dict | None)
ren.handle_input() -> dict
ren.play_anim(char, param, from_value, to_value, secs, easing="linear")
ren.play_fg(name, x=0, y=0, alpha=1.0)
ren.play_camera(kind, *args)
ren.set_splash(bool)
ren.trigger_ending_fade()
ren.reveal_all()
ren.save_thumbnail(path)
ren._last_dt_ms -> int
ren.close()
```

### `engine.save`

```python
save(state, slot, anchor_stack=None, *, label=None, last_text=None)
load(slot) -> dict
list_slots() -> list[dict]
delete_slot(slot)
gallery_union(list_a) -> list[str]
load_persistent() -> dict
saves_dir() -> Path
set_saves_dir(path) -> Path
reset_saves_dir()
slot_path(slot) -> Path
# 异常：SaveError
```

### `engine.ui`

```python
UI()
ui.settings_path -> str
ui.mode -> str
ui.refresh()
ui.set_history(list[dict])
ui.set_gallery(list[str], list[str])
ui.set_gallery_config(list[dict])
ui.set_settings(dict)
ui.handle(key: str) -> dict | None
ui.click(hit: dict) -> dict | None
ui.view(now_ms: int | None) -> dict
next_value(key, current) -> int | float
```

### `engine.data`

```python
load_settings(path) -> dict
save_settings(settings, path=None)
load_gallery_config(assets_root) -> list[dict]
find_cjk_font() -> str
resolve_image(name, assets_root) -> str | None
resolve_audio(name, assets_root) -> str | None
```

### `engine.expr`

```python
validate(text: str) -> None
evaluate(text: str, variables: dict)
# 异常：ExprError（中文原因）
# 安全：禁止属性访问、下标、函数调用、字符串字面量、lambda、__ 开头名字
```

### `engine.timeline`

```python
Timeline()
tl.play(name, dur_ms, fn=None, t0=0, easing="linear", loop=False, meta=None) -> Track
tl.hold(name, dur_ms, t0=0, meta=None) -> Track
tl.cancel(name)
tl.clear()
tl.tick(now: int) -> dict
tl.has(name)
tl.track(name) -> Track | None
tl.value(name, default=None)
tl.done(name, now=None) -> bool
tl.progress(name, now=None) -> float
tl.elapsed(name, now: int) -> int
tl.reset_clock(name)
# 缓动名集合见 timeline.EASINGS（linear / none / ease_in / ease_out 及
# ease_in/out/in_out_quad|cubic|quart|sine|expo|back）
```

### `engine.config`

```python
Config(overrides: dict | None = None)
cfg.window_title -> str
cfg.font(name="body") -> int
cfg.font_file() -> str
cfg.color(name) -> tuple
cfg.alpha(name) -> int
cfg.theme_color(name) -> tuple
cfg.line_height(name="body") -> float
cfg.ui_section(name) -> dict
cfg.dialogue(name="default") -> dict
cfg.keymap_table() -> dict
cfg.to_dict() -> dict
cfg.warnings: list[str]
load(assets_root=".") -> Config
keymap(cfg: Config) -> dict
# 类型防护：_deep_merge 阻止非 dict 覆盖 dict 默认值
```

### `engine.i18n`

```python
t(text: str, lang: str = "zh-CN") -> str
# 翻译文件：locale/<lang>.json（zh-CN / en-US）；只翻译 UI 文本，不翻译剧本内容
```

### `engine.richtext`

```python
parse(text: str) -> list[dict]
# 支持：{b}粗体{/b}、{i}斜体{/i}、{color=#rrggbb}...{/color}、{size=N}...{/size}
FontBook(font_path, default_size)
fb.get(size, bold=False, italic=False) -> pygame.font.Font
```

### `engine.newgame`

```python
create_game(name: str, template: str = "default", dest: str = ".") -> Path
# 模板：hello（极简空包）、default（教学骨架）、standard（内置素材成品模板）
# 自定义字体：config.json "font_file": "fonts/我的字体.ttf"（相对游戏根目录，支持绝对路径）
# 竖版构图：images/{名}_p.png，播放器按当前方向挑；config.json "focal": {"名": [x, y]} 定裁切窗口
```

### `engine.packaging`

```python
PackProfile(game_dir: str)
profile.game_name -> str
profile.version -> str
profile.bump(kind: str)
profile.icon_path -> str | None
profile.to_dict() -> dict
profile.save()
load_pack_profile(game_dir) -> PackProfile
# 异常：PackProfileError
```

---

## 6. 测试与验证

- **全量 pytest**：`py -3 -m pytest -q`，必须全绿。通过数以最新 [CHANGELOG](CHANGELOG.md) 为准；
  本文不手写会过期的测试计数。
- **无头通关**：`py -3 -m engine.demo games/标准示例/script.gal --assets games/标准示例 --auto --max-frames 60000`，0 异常、stderr 空。
- **打包验证**：`py pack.py games/标准示例`，产物无头启动不崩。
- 每条新指令 / 持久状态均带独立 pytest。

## 7. 构建命令速查

```bash
# 语法检查
py -3 -m engine.cli --check script.gal

# 无头自动通关
py -3 -m engine.demo games/标准示例/script.gal --assets games/标准示例 --auto

# 打包桌面目录
py -3 pack.py games/标准示例

# 运行测试
py -3 -m pytest -q
```
