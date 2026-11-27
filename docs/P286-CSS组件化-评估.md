# P286 CSS 组件化评估与第一批去重合并（backlog #26）

- 日期：2026-11-27
- 范围：四份在账样式 + 仓内全部 CSS 的重复定义量化；只把「选择器 + 声明体逐字节相同 + 同一媒体上下文 + 层叠结果不变」的最安全一批合并掉。
- 一句话结论：脚本实测 2064 条规则实例，真正逐字节同体的重复只有 **11 条副本**（同文件 9、跨文件 2）；本批合并其中 **8 条副本（6 组 editor.css 内 + 2 组跨文件）**，净删 **11 行**，像素基线 8/8、0 像素差、exit 0。剩下 3 组同体卡在逗号合并规则上，188 + 32 组异体属覆盖/补丁，本轮一律不动。
- 解析脚本（仓外，不进仓库）：仓外 `_tools/尺寸底板/css_dup.py`；明细 `css_dup_report.json` / `css_dup_table.md`（同目录）。

---

## 1. 现状数字（脚本跑出，非目测）

### 1.1 各文件行数（`(Get-Content $f).Count` 口径，与预算表一致）

| 文件 | 合并前 | 合并后 | cap / 记账 | 余量 |
| --- | ---: | ---: | --- | ---: |
| `editor/editor.css` | 3472 | 3463 | 3472（p173） | 9 |
| `editor/ui-fix.css` | 339 | 339 | 341（p173） | 2 |
| `editor/strip.css` | 86 | 84 | 86（p173） | 2 |
| `editor/perf.css` | 21 | 21 | 21（p173） | 0 |
| `editor/mobile/ui-layout.css` | 649 | 649 | 634（p258，靠区总量兜底） | — |
| `editor/mobile/home.css` | 233 | 233 | 348（p258） | 115 |
| `editor/mobile` 区总量 | 5449 | 5449 | 5675（p258 AREA_CAP） | 226 |

> 区总量 5449 为本次实测；任务书记的 5429 是更早口径，差额来自工作区既有未提交的 js 改动，本轮未动 `editor/mobile/` 下任何文件。
> **当前磁盘复核（2026-11-27 收口后）**：`editor/mobile` 区总量已是 **5496**（余量 179，≤ 5675 上限）——差额来自同批 #28 给 `editor_home.js` +47 行。上表 5449 是 CSS 合并当时的快照，不回改成当前值。

### 1.2 重复定义汇总（合并前首跑 / 合并后复跑）

| 指标 | 合并前 | 合并后 | 口径 |
| --- | ---: | ---: | --- |
| 规则实例数（逗号拆开后） | 2064 | 2056 | 6 份 CSS 全量 |
| 同文件内重复选择器组 | 197 | 191 | 同选择器 + 同媒体上下文 |
| ├ 同体（规范化声明体完全一致） | 9 | 3 | 可候选 |
| └ 异体（声明体不同） | 188 | 188 | 覆盖 / 补丁，不动 |
| 跨文件重复选择器 | 34 | 32 | 同选择器、不限上下文 |
| ├ 同体 + 同媒体上下文 | 2 | 0 | 本批合并对象 |
| ├ 同体 + 不同媒体上下文 | 0 | 0 | — |
| └ 异体 | 32 | 32 | ui-fix 补丁职责，不动 |
| 同声明体被不同选择器复用 | 213 | 213 | 提共用类/变量的机会，本轮不做 |

### 1.3 覆盖到的文件

`Get-ChildItem editor -Recurse -Filter *.css` 全量 6 份，均已纳入统计：`editor.css`、`ui-fix.css`、`perf.css`、`strip.css`、`mobile/ui-layout.css`、`mobile/home.css`。

加载顺序（`editor/index.html` 实测）：

```text
editor.css → strip.css → ui-fix.css → perf.css → mobile/home.css → mobile/ui-layout.css
```

---

## 2. 可合并组清单（本批已合并）

合并硬条件（四条全满足才动手）：

1. 选择器与声明体规范化后逐字节一致（含 `!important`、单位、声明顺序）；
2. 处于同一个媒体查询上下文（都在顶层，或都在同一个 `@media (...)` 链里）；
3. 不依赖「出现在后面」覆盖前面的同权重声明；
4. 不新增变量 / 类名 / 设计决定。

合并动作 = 删重复副本、保留一处；取值一个字符没改。同文件内保留**后出现**的那条（层叠事实不变）；跨文件保留**加载顺序靠后**的那份。

### 2.1 editor.css 内（6 组，删前一段副本，后一段保留）

| 组 | 选择器 | 删掉位置 | 保留位置 | 保留声明体（规范化） | 省行 |
| --- | --- | --- | --- | --- | ---: |
| A1 | `.editor-toolbar .tb-btn:hover` | L1015 | L1321 | `background: var(--surface1); border-color: var(--surface2)` | 1 |
| A2 | `.editor-toolbar .tb-btn.primary:hover` | L1017 | L1323 | `background: var(--lavender); border-color: var(--lavender)` | 1 |
| A3 | `.right-tab:hover` | L1120 | L1334 | `color: var(--text)` | 1 |
| A4 | `.set-tab:hover` | L1157 | L1391 | `background: var(--surface0); color: var(--text)` | 1 |
| B1 | `.m-tab.active::after` | L1942–1945（4 行块） | L2247–2250 | `content: ""; position: absolute; left: 25%; right: 25%; bottom: 6px; height: 2px; border-radius: 2px; background: var(--blue-ink)` | 4 |
| B2 | `.m-group-row:active` | L2647 | L2789–2791 | `opacity: .72` | 1 |

层叠判断依据：

- A1–A4 均在顶层，两条同选择器、同特异性，声明体逐字节相同；后一段覆盖前一段但取值一致，删前一段后 hover 态取值不变。
- B1 两条同在 `@media (max-width: 860px), (max-height: 520px), (pointer: coarse) and (hover: none) and (max-width: 1400px)` 内；伪元素装饰线，body 相同。注意前后两段的 `.m-tab.active` **本体是异体**（后段带 `!important`），本体未动，只去重 `::after`。
- B2 两条同上条件媒体块内；`.m-group-row` 本体两段也是异体覆盖（边框/内边距/底色不同），本体未动，只去重 `:active`。

### 2.2 跨文件（2 组，保留 ui-fix.css，删 strip.css 副本）

| 组 | 选择器 | 删掉位置 | 保留位置 | 保留声明体 | 省行 |
| --- | --- | --- | --- | --- | ---: |
| C1 | `#scenePage #sceneForm > .sf-stage-wrap` | `strip.css` L79 | `ui-fix.css` L265 | `order: 1` | 1 |
| C2 | `#scenePage #sceneForm > .sf-actions` | `strip.css` L85 | `ui-fix.css` L271 | `order: 20` | 1 |

层叠判断依据：两条同在上述手机/平板媒体条件内；加载顺序 `strip.css`（第 2）早于 `ui-fix.css`（第 3），保留后加载者，删掉先加载者。body 相同，覆盖结果不变。同媒体块内其余 `order` 规则（`.sf-sec-say` 2/5、`#sfSays` 3/6 等）两段取值不同，属异体，未动。

### 2.3 省行合计

- `editor/editor.css`：−9 行（3472 → 3463）
- `editor/strip.css`：−2 行（86 → 84）
- 其余 4 份：0 行变动
- **全仓 CSS 净删 11 行**；`editor/mobile` 区总量未变。

---

## 3. 合并后各文件目标行数（实测，非约等于）

| 文件 | 合并后实测行数 | cap | 是否守预算 |
| --- | ---: | ---: | --- |
| `editor/editor.css` | 3463 | 3472 | 是（余 9） |
| `editor/ui-fix.css` | 339 | 341 | 是（余 2） |
| `editor/strip.css` | 84 | 86 | 是（余 2） |
| `editor/perf.css` | 21 | 21 | 是（余 0） |
| `editor/mobile/ui-layout.css` | 649 | 634（单文件记账） | 超单文件记账，区总量 5449 ≤ 5675，按 p258 既有口径兜底 |
| `editor/mobile/home.css` | 233 | 348 | 是（余 115） |

---

## 4. 风险点（哪些「看着一样其实不一样」）

1. **异体重复是覆盖，不是冗余。** 188 组同文件异体 + 32 组跨文件异体里，后出现的规则常常改值覆盖前面：典型如 `.m-home-card`（editor.css 四段 / home.css 三段，padding、gap、尺寸、`!important` 各不相同）、`.preview-img-wrap`（editor.css 九段背景/内边距补丁）、`.statusbar`（七段位置/高度/显隐补丁）。合并任何一条都会吃掉后面的覆盖取值，直接改视觉。
2. **`!important` 差异。** 同选择器一条带 `!important`、一条不带，特异性层叠位置不同，脚本判异体；例如 `.m-tab.active` 前后两段（`color: var(--blue-ink)` vs `color: var(--blue-ink) !important`）。本轮只动了两段都不带 `!important` 的 `::after`。
3. **媒体上下文不同不算同体。** 脚本按 `@media` 链比对条件字符串；顶层规则与某 `@media` 内规则即使 body 相同，也分属不同上下文，本轮未跨上下文合并。
4. **`var()` 继承。** 两条写出来 body 相同，取值仍依赖变量定义处；本轮未动任何 `--变量` 定义，也没把相同 body 抽成新变量/新类。
5. **层叠顺序敏感。** 同特异性规则后出现者胜；本批保留的都是后出现者（editor.css 内）或后加载文件（跨文件 ui-fix.css），没有把规则前移去压别人。若哪天把保留段再搬到文件更靠前的位置，需要重跑像素基线复验。
6. **逗号合并规则不能整段删。** 一条规则里逗号列了多个选择器，只重复其中一个时，删整条会带走其余选择器；见第 5 节不做清单。
7. **ui-fix.css 的正常补丁职责。** 跨文件异体中大量 `!important` 补位（定位、宽度、安全区、z-index）是这层文件存在的理由，不是重复，不该并回 editor.css。

---

## 5. 不做清单（本轮不合，写明原因）

| 组 | 选择器 | 现状 | 不合原因 |
| --- | --- | --- | --- |
| D1 | `.main.preview-left > #splitEdit` | editor.css 两处同体 `display: none` | 后一处与 `#splitTree` 共用逗号规则；摘选择器要改逗号列表，整段删会带走 `#splitTree` 的隐藏规则，省行 0，留待拆文件时处理 |
| D2 | `.ui-design-preview .preview-img-wrap` | editor.css 两处同体 `display: none !important` | 同上，后一处与 `.uid-preview-head` 逗号合并 |
| D3 | `.ui-design-preview .uid-preview-head` | editor.css 两处同体 `display: none !important` | 同上 |
| D4 | 188 组同文件异体 | 取值 / `!important` / 上下文不同 | 属历史覆盖与补丁，合并即改视觉 |
| D5 | 32 组跨文件异体 | 多为 ui-fix.css 补位 | 补丁层正常职责 |
| D6 | 213 组同 body 不同选择器 | 如 `display: none !important` 挂 86 个选择器、`opacity: .72` 挂 15 个 | 提共用类 / 工具类要改 HTML class 或立设计决定，本轮不引入新命名 |
| D7 | 拆文件（editor.css 3463 行） | — | 按总纲 #26 原话：拆文件要先动预算表、路由、打包链路、测试基线；本轮只做同文件内删副本，不拆文件 |

---

## 6. 后续怎么拆（最小路线，只写结论，不施工）

1. **先清死代码，再谈组件化。** editor.css 内存在两片连续的历史重复段（工具栏、右栏/设置 tab 各重定义一遍），其中异体部分要先逐条核对哪段是活规则、哪段已被后续补丁架空；确认是死代码再整段删，每删一片都要过像素基线。
2. **复用 body 沉淀工具类，先拍板命名与落点。** `display:none`、`opacity:.72`、`position:relative` 这类高频公共声明，等设计决定（类名前缀、放哪个文件）之后再抽；不允许在重构中途顺手发明命名。
3. **真拆文件的顺序（照总纲 #26）：** 先改预算表 caps → 再改路由（`engine/editor.py`）→ 再改打包内联（`tools/build_editor_single.py` 的 css 内联清单）→ 最后搬规则、补测试基线。顺序反了会出现 404 / 超预算 / 基线对不上。
4. **下一批可合并的前提：** 出现新的同选择器、同 body、同上下文规则时，直接按本批四条硬条件走；逗号规则里的单个选择器重复，等 D1–D3 所在区块整体整理时一起处理。

### 6.1 拍板结论（2026-11-27）

1. **213 组同 body 不同选择器：不提工具类**（对应 §1.2 末行「同声明体被不同选择器复用 213」与不做清单 D6）。理由：命名是长期成本——新类名的前缀、落点、语义都要长期维护；没有稳定收益前不动，也不在重构中途顺手发明命名。
2. **真拆文件等预算表逼到才做**（对应不做清单 D7、本节第 3 条）：不提前拆 `editor.css`。真到那一步仍按现有路线走：预算表 caps → 路由（`engine/editor.py`）→ 打包内联清单（`tools/build_editor_single.py`）→ 搬规则 + 补测试基线；顺序反了会出现 404 / 超预算 / 基线对不上。

### 6.2 真拆已执行（同批追加，2026-11-27）

第 1 条结论不变；第 2 条已被触发：`editor.css` 顶到 3472 的 cap、本批还要加表单 44 与 hover 守卫，按上面那条路线一次走完。

| | 拆前 | 拆后 |
| --- | --- | --- |
| 根样式 | `editor/editor.css` 3463 行 | `editor.css` **1794** 行（变量 / 基础 / 桌面壳与面板）+ `mobile.css` **1680** 行（移动端 / h5 / 横屏适配） |
| 加载 | index.html 一条 link | 两条 link，顺序与拆前内部顺序一致（`editor.css` 在前） |
| 打包 | 6 个样式内联 | 7 个样式内联（`build_editor_single.py` 按 index.html 正则自动收集，无需额外注册） |
| 测试读法 | 直接读 `editor.css` | 统一走 `tests/_editor_css.py` 的 `editor_css_text()`（两段拼接），断言不改 |
| 预算 | `editor/editor.css: 3475` | 两个文件分记 `1794 + 1680 = 3474`，总量口径不变（拆不许拿来涨总量） |

切点选在两段自然边界（前段以 `@media (max-width:1100px){…}` 收尾，后段以 P58 注释开头），不做跨段重组。同时删掉 `editor.css` 原文里一个历史重复 `}`（HEAD 即 1576 `{` / 1577 `}`，浏览器一直忽略，但让括号平衡检查失效）。

硬证据：像素基线 8/8、0 像素、exit 0（拆 + hover 守卫 + 删多括号之后重跑）；全量 pytest 见 §7.3 追加行。

---

## 7. 门禁实测记录

### 7.1 像素基线（`tools/ui_probe/shot_baseline.py`）

- 服务：`python -m http.server 8880 --directory dist/web`，探针 `--base http://127.0.0.1:8880`。
- 合并前对照：8 张全绿，0 像素差，exit 0。
- **合并后：8/8 全绿，0 像素差，exit 0。**

| 视口 | 首页 | 编辑器 |
| --- | --- | --- |
| m390 390×844 | 0 像素（0.000%） | 0 像素（0.000%） |
| l844 844×390 | 0 像素（0.000%） | 0 像素（0.000%） |
| t768 768×1024 | 0 像素（0.000%） | 0 像素（0.000%） |
| d1280 1280×800 | 0 像素（0.000%） | 0 像素（0.000%） |

未跑 `--update`，基线未重录。

### 7.2 构建产物

- `tools/build_editor_single.py` 重建成功：合并当时内联 33 个脚本 / 6 个样式；**P286 真拆后为 33 个脚本 / 7 个样式**（多出的就是 `mobile.css`）。
- `dist/web/editor-single.html`：合并当时 1308804 字节（1.25 MB）；四条 backlog 落地后收口重建为 **1312790 字节**（1.31 MB）；P286 真拆 + P290 体检后重建为 **1334291 字节（1.33 MB）**（2026-11-27 实测）。
- `dist/web/` 同步：`myonl-core.js` 18687 字节、`myonl-layout.js` 9781 字节、`myonl-player.js` 190640 字节。
- CSS 磁盘字节：`editor.css` 210523 → 210001（−522），`strip.css` 2895 → 2782（−113）。HTML 体积含工作区既有未提交 js 改动，不全是本次 CSS 合并的贡献。

### 7.3 pytest

- 新增 `tests/test_p286_css_dedup.py`：**13 passed / exit 0**（6 个测试函数，其中 3 个 parametrize）。
- 全量 `pytest -q` 合并后（当时）：**1 failed / 1701 passed / 7 skipped**。唯一失败 `tests/test_p173_file_budget.py::test_大文件不超预算`：`engine/parser.py` 1087 行 > 记账 1080（超 7 行）——合并前基线即为此状态，属工作区既有未提交改动，`parser.py` 不在本轮可改范围，未动。
- **收口后（2026-11-27）**：全量 **1709 passed / 7 skipped / 0 failed / exit 0**；`engine/parser.py` 的 cap 已写实到 1087（+7，P289 @minigame）。
- **真拆 + P290 体检后（2026-11-27 复跑）**：全量 **1765 passed / 8 skipped / 0 failed / exit 0**（174.80s）；pyright 棘轮 **109 = 基线**；像素基线 **8/8、0 像素**。
- 合并前全量基线：1 failed / 1647 passed / 7 skipped（同一 parser.py 失败）。

### 7.4 收尾

- 8880 端口进程已确认身份（`http.server 8880 --directory dist/web`）后杀掉，端口已释放，未误杀其它 python。

---

## 8. 硬边界声明

- 本轮只改：`editor/editor.css`、`editor/strip.css`、新增本文件、新增 `tests/test_p286_css_dedup.py`、`dist/` 重建产物（gitignore）。
- 未改：`tests/test_p173_file_budget.py`、`tests/test_p258_budget_gaps.py`、任何 `.js`、`engine/editor.py`、`editor/index.html`、`engine/_version.py`、README、制度化文档、`界面设计总纲.md`。
- 未 commit、未 push、未打 tag、未发 Release、未改版本号、未动定时任务；视觉取值（颜色 / 圆角 / 间距 / 字号）一个字符未改。
