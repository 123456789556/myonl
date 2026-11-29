# AI 接入口 · 说明（P306 / P337）

## 一句话

不做聊天面板，做**机器入口**：外部 AI（Claude / GPT / 本地模型 / 以后自己的 Agent）
通过一条 CLI 读写 MYONL 工程。我们不卖 token、不接 API Key、不联网。

## 为什么不是聊天面板

| 方案 | 问题 |
|---|---|
| 内嵌聊天框 + 我们代付模型 API | 手机优先/离线优先直接冲突；一部作品写 3 千字就是钱；模型换代我们追不上 |
| 内嵌自己的小模型 | 中文剧本质量打不过现成大模型，纯属自嗨 |
| 只做「一键接 OpenAI」输入框 | 用户还是得自己带 Key，等于把成本转回去，白做 |

真正稀缺的不是「会写字的模型」，是**让任何模型都能准确操作这个工程**。
ChatGPT 写剧本比我们强，但它不知道 `@label` 怎么分幕、素材该放哪、小游戏怎么注册。
把这一层做成稳定的机器接口，外部 AI 立刻能干活，我们一分钱 token 不花。

Workbuddy 的 API 与界面我没有查过，本文不引用它的具体设计，只借「留接口」这个方向。

## 入口形态

`tools/myonl_cli.py`，默认输出单行 JSON，失败给机器码 + 退出码 1。
另有根目录 `AGENTS.md`（Agent 生态约定文件名，不是我们的文档命名规范）作为一页纸说明书。

```
myonl_cli.py inspect                    工程摘要
             scene list|text|add|patch  幕；patch 收 unified diff
             line list|set|insert|delete 按「幕 + 幕内第几行」改
             check                      只体检打包，不产出；带 suggestions
             build --web|--single       导出
             library list|unpack|pack   手机作品库搬运；pack --base 只回传增量
```

## token 怎么省的（实测数字）

| 动作 | 输出 |
|---|---|
| `inspect` 新手示例（2 幕、7 句台词） | 305 字节 |
| 同一工程 `script.gal` 全文 | 2454 字节 |
| `scene text --scene 教室` 只取一幕 | 498 字节 |

四条策略：

1. **摘要优先**：`inspect` 只给幕名、句数、字数、角色、变量、小游戏、素材缺口，不吐正文。`characters` 只认 `@character` 登记的名字和 `@[名字]` 这种显式角色写法；`@ 整句旁白` 不算角色。
2. **按幕取文**：要看内容再 `scene text`，一次一幕，不整篇倒。
3. **按行改**：`line set/insert/delete` 只换目标行，返回改前/改后那一行，AI 不用重读文件。
4. **错误可读**：`SCENE_NOT_FOUND` 附带候选幕名、`LINE_OUT_OF_RANGE` 附带实际行数，
   一次改对，不用来回猜中文报错。

`inspect` 对整部剧本是**线性但只随幕数增长**，不随台词字数增长：一万字一部的作品，
摘要仍然只有几百字节。

P307 起 `inspect` 多一个 `gaps`：每幕「引用了但工程里找不到」的素材，带行号与该放哪。
AI 拿到它就能一次列出准备清单，不用自己扫目录；素材齐了这项是空数组，不涨多少 token。

## 手机 ↔ 电脑闭环

手机上作品在 localStorage / IndexedDB，没有可写文件系统，CLI 不可能直接读写手机存储。
所以走用户已经在用的那条路：

```
手机「导出全部作品 .json」
   ↓
library unpack --file myonl-作品库.json --out 某目录
   ↓（AI 在这里改：line set / scene add / check）
library pack --project 某目录 --out 新作品库.json
   ↓
手机「导入作品库」选这个文件
```

素材是 data URI，`unpack` 解码落盘到 `images/`、`audio/`、`movies/`，`pack` 再编回去。
实测一个 1×1 PNG 往返，剧本字节与图片字节都不变（`test_library_roundtrip_keeps_script_and_assets`）。

## 手机端做了什么、没做什么

- **做了**：手机导出的作品库能被电脑端完整解开、改、再打包回去；CLI 全部命令与手机无关的部分
  在手机浏览器里也能用（编辑器本身就是网页）。
- **没做**：手机端直接跑 CLI —— 手机没有 Python 环境，也没有可写文件系统，这一条是载体边界。
- **没做**：手机内的 AI 面板。理由同上：要么接我们的付费 API，要么让用户自己填 Key，
  两条都不划算。

## P337：后续扩展已落地

- **MCP 薄壳**：`tools/myonl_mcp.py`，stdio JSON-RPC，工具名 `myonl_inspect / scene_patch / line_set / check / library_pack ...`；
  底层仍调 `myonl_cli.py`，不新增第二套真源。
- **`check` 修复建议**：返回 `suggestions`，每条带 `scene`、`line`、`need`、`closest`（工程里最近的文件名）和 `hint`。
  不再只报“缺素材”，AI 可以直接知道该放哪、现有最像的是什么。
- **diff 式改稿**：`scene patch --scene X --file patch.diff`（或 stdin）收 unified diff；
  行号按幕内正文算，支持多 hunk，冲突返回 `PATCH_CONFLICT` 并给出 expected/actual，不静默改错。
- **作品库增量**：`library pack --base 手机库.json` 只回传改过的作品与新增/改过的素材；
  输出 `myonl:"lib-delta"`，手机端 `__myonlImportLib` 按作品名合并，库里其他作品不再被整包覆盖。

## 还没做（下一批）

- MCP 目前只有 tools，没有 resources / prompts；工程摘要仍要每次调用 `inspect`。
- `check` 只给建议，不自动改名或搬文件；自动修会动用户素材，不能默认执行。
- `scene patch` 一次只改一幕；跨幕合并 patch 还没做。
- `library pack --base` 一次只回传一个作品；整库多作品批量增量还没做。

## 安全边界

- CLI 不发网络请求、不读环境里的 API Key、不写作品目录之外的路径
  （`library unpack` 的 key 会过滤路径分隔符，防止 `../` 逃逸）。
- 破坏性操作只有 `line delete`，且只删幕内指定行；没有「清空工程」「删作品」这类命令。
- 外部 AI 拿到的是工程目录读写权，等于拿到文件系统权限 —— 这是用户自己选择把目录交给 AI，
  不是 CLI 偷偷扩权。
