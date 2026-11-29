# MYONL · Agent 接入口（机器说明书）

这个仓库是一个 Galgame / 视频创作器。**给 AI 的入口只有一条命令行**：

```
python tools/myonl_cli.py <命令> --project <作品目录>
```

默认输出 JSON（单行、UTF-8、无多余提示）。所有命令成功 `{"ok":true,...}` + 退出码 0；
失败 `{"ok":false,"code":"...","msg":"...","...":补充}` + 退出码 1。不要解析中文。

## 硬规矩

1. **先 `inspect`，再动手**。它只给摘要（幕、句数、字数、角色、变量、小游戏），不吐正文。`characters` 只认 `@character` 登记的名字和 `@[名字]` 这种显式角色写法；`@ 整句旁白` 不算角色。
2. **改剧本只用 `line` 命令**，按「幕 + 幕内第几行」改。不要整篇重写 `script.gal`，
   那既费 token 又会把注释和缩进弄丢。
3. 只看一幕用 `scene text --scene X`，不要读整个文件。
4. 改完跑 `check`，它等于打包一遍但不产出文件，失败原因在 JSON 里。
5. 不要碰 `engine/`、`editor/`、`web/` 里的源码；你是内容作者，不是引擎作者。
6. **体积不设上限，功能优先**。不要为了「文件小」缩图、删素材、砍镜头或拆章；单文件打开慢是载体事实，嫌慢就改打 APK（几百 MB 也能装）。桌面安装包同理：不做未经验证的瘦身，更不许为瘦身砍功能。

## 工程结构

```
<作品目录>/
  script.gal    剧本（纯文本，@ 开头是指令，@ 空格开头是台词）
  config.json   配置（窗口标题、主题、小游戏注册表……只写要覆盖的键）
  images/       图片，按名字引用：@bg 教室 → images/教室.png（也认 .jpg/.webp）
  audio/        音频：@music 主题 → audio/主题.ogg（也认 .mp3/.wav）
  videos/       真视频：@video 片头 file → videos/片头.mp4
```

## 命令

| 命令 | 作用 | 关键参数 |
|---|---|---|
| `inspect` | 工程摘要 | `--project` |
| `scene list` | 幕列表 | — |
| `scene text` | 取一幕正文 | `--scene 名字` |
| `scene add` | 追加一幕 | `--label`、`--text` |
| `scene patch` | 按 unified diff 改一幕（行号按幕内正文算） | `--scene`、`--file` 或 stdin |
| `line list` | 一幕逐行（含类型：dialogue/directive/blank/comment） | `--scene` |
| `line set` | 改第 n 行 | `--scene`、`--n`、`--text` |
| `line insert` | 在第 n 行前插入（n=行数+1 表示末尾） | `--scene`、`--n`、`--text` |
| `line delete` | 删第 n 行 | `--scene`、`--n` |
| `check` | 只体检打包，不产出；`suggestions` 给最近素材名 | — |
| `build` | 导出网页包 / 单文件 | `--web 目录` 或 `--single 文件` |
| `library list` | 看手机作品库结构（只读） | `--file` |
| `library unpack` | 手机作品库 → 电脑工程目录（素材解码落盘） | `--file`、`--out` |
| `library pack` | 电脑工程目录 → 手机能导入的作品库 JSON | `--project`、`--out` |
| `library pack --base` | 只回传改过的作品与素材；手机端合并，不覆盖整库 | `--project`、`--out`、`--base` |

## MCP 薄壳

`tools/myonl_mcp.py` 是 stdio MCP server，工具名是 `myonl_inspect`、`myonl_scene_patch`、
`myonl_line_set`、`myonl_check`、`myonl_library_pack` 等，参数与上表同名。
它不实现第二套逻辑：每个 tool 都转成一次 `myonl_cli.py` 调用，输出仍是同一份 JSON。
Claude / Cursor 等客户端配置 `command: python`, `args: ["tools/myonl_mcp.py"]` 即可。


`--human` 只是给人看的，机器一律用默认 JSON。

## 常见错误码

`PROJECT_NOT_FOUND` / `SCRIPT_NOT_FOUND` / `SCENE_NOT_FOUND`（附 `scenes` 候选）/
`LINE_OUT_OF_RANGE`（附 `lines` 实际行数）/ `SCENE_EXISTS` / `TARGET_REQUIRED` /
`LIB_NOT_LIB` / `LIB_BAD_JSON`。

## 边界（载体决定，不是没做）

- **手机**：作品在 localStorage / IndexedDB 里，没有可写文件系统。要把手机上的作品拿到电脑改，
  让用户在手机「导出全部作品 .json」，再 `library unpack --file … --out …`；改完 `library pack`
  生成 JSON，用户在手机「导入作品库」选它。这是唯一闭环，别指望直接读手机存储。
- **不联网**：本工具不发任何网络请求，不读 API Key。AI 的模型调用由你在外面那层负责。
- **单文件导出**：小游戏里的包名 `import`（`import "three"`）和 http 外链资源带不走，
  `check`/`build` 会在 `unsupported` 里如实写出来。

## 最少一次完整用法

```
python tools/myonl_cli.py inspect --project games/教程示例
python tools/myonl_cli.py line set --project games/教程示例 --scene 教室 --n 2 --text "@ 林晚 改过的台词。"
python tools/myonl_cli.py check --project games/教程示例
```
