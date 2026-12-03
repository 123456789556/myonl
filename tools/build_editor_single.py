"""把编辑器打成一个独立 HTML —— 手机上不接电脑也能编。

编辑器本来就是纯前端（HTML + CSS + JS），没有后端时靠 editor/gal_offline.js
在浏览器里顶替 /api/*。所以只要把所有 js/css 内联进一个文件，
手机浏览器（或 APK 的 assets）打开它就能编游戏。

和内联之前的行为差别只有一个：没有 Python 后端，
作品存在这台设备的 localStorage 里，还能导出 .gal。

用法： py -3 tools/build_editor_single.py [输出路径]
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EDITOR = ROOT / "editor"

# 单文件 HTML 仍要 fetch 同级这四个运行时脚本（editor/gal_offline.js 的 playerSources）。
# 只写 HTML 不刷新它们，离线包就会拿上一次构建的旧内核解析/播放，改了等于没改。
RUNTIME_SCRIPTS = ("myonl-expr.js", "myonl-core.js", "myonl-layout.js", "myonl-player.js")


def _read(name: str) -> str:
    return (EDITOR / name).read_text(encoding="utf-8")


# P354：P352 把 editor.css / mobile.css 拆成 @import 组件后，单文件打包只内联了
# 入口那 7 行 @import，样式在离线 HTML 里全部 404。入口不再等于成品，
# 打包时必须把 @import 递归展开；否则「构建成功」只是文件生成成功，打开是裸 HTML。
_CSS_IMPORT_URL = re.compile(
    r'@import\s+url\(\s*(["\']?)([^)"\']+)\1\s*\)\s*;', re.I)
_CSS_IMPORT_STR = re.compile(
    r'@import\s+(["\'])([^"\']+)\1\s*;', re.I)


def _resolve_css(raw: str, base: Path) -> Path:
    clean = raw.split("?", 1)[0].split("#", 1)[0]
    target = (EDITOR / clean.lstrip("/")) if clean.startswith("/") else (base / clean)
    target = target.resolve()
    try:
        target.relative_to(EDITOR.resolve())
    except ValueError:
        raise SystemExit("单文件打包：样式 @import 跑出 editor/：%s" % raw)
    if not target.is_file():
        raise SystemExit("单文件打包：找不到 @import 的样式 %s" % raw)
    return target


def _expand_css(path: Path, seen: set[Path] | None = None) -> str:
    """把一份 CSS 里的 @import 递归换成被导入文件的正文。

    单文件没有 /css/ 目录可请求，只留 @import 就是空样式。
    循环导入直接跳过，和浏览器「已加载过就不再拉」的行为一致。
    """
    seen = set() if seen is None else seen
    path = path.resolve()
    if path in seen:
        return ""
    seen.add(path)
    text = path.read_text(encoding="utf-8")

    def repl(m: re.Match) -> str:
        target = _resolve_css(m.group(2), path.parent)
        body = _expand_css(target, seen)
        rel = target.relative_to(EDITOR.resolve()).as_posix()
        return "/* ==== %s ==== */\n%s" % (rel, body)

    text = _CSS_IMPORT_URL.sub(repl, text)
    text = _CSS_IMPORT_STR.sub(repl, text)
    return text


def build(out_file: Path) -> dict:
    # 更新日志是生成物，构建时从 CHANGELOG 重算，禁止拿上次的旧数据打包。
    sys.path.insert(0, str(ROOT / "tools"))
    import sync_release_notes
    sync_release_notes.main([])

    html = _read("index.html")

    # <script src="/x.js?v=p98"></script> → 内联
    def inline_js(m: re.Match) -> str:
        fname = m.group(1)
        # 找文件的三条路：editor/ 根、editor/mobile/（P194 起手机端单独住）、engine/（内核共用）
        path = EDITOR / fname
        if not path.is_file():
            path = EDITOR / "mobile" / fname
        if not path.is_file():
            path = ROOT / "engine" / fname
        if not path.is_file():
            raise SystemExit("单文件打包：找不到 %s，别让它静默变成 404" % fname)
        body = path.read_text(encoding="utf-8")
        body = body.replace("</script>", "<\\/script>")   # 防止提前闭合
        return "<script>\n/* ==== %s ==== */\n%s\n</script>" % (fname, body)

    html, n_js = re.subn(
        r'<script src="/((?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_]+\.js)(?:\?v=[^"]*)?"[^>]*></script>',
        inline_js,
        html,
    )

    # <link rel="stylesheet" href="/editor.css"> → 内联（P197c 起允许 mobile/ 这种子目录路径）
    def inline_css(m: re.Match) -> str:
        fname = m.group(1)
        path = EDITOR / fname
        if not path.is_file():
            raise SystemExit("单文件打包：找不到样式 %s" % fname)
        body = _expand_css(path)
        if _CSS_IMPORT_URL.search(body) or _CSS_IMPORT_STR.search(body):
            raise SystemExit("单文件打包：%s 里还有没展开的 @import" % fname)
        return "<style>\n%s\n</style>" % body

    html, n_css = re.subn(
        r'<link[^>]*href="/((?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.css)(?:\?v=[^"]*)?"[^>]*>',
        inline_css,
        html,
    )

    # 剩下的指向本站的绝对资源（图标/manifest/字体）在单文件里不存在，
    # 去掉它们，免得手机上每次打开都刷一串 404。
    html = re.sub(r'<link[^>]*href="/(?:icon-\d+\.png|manifest\.webmanifest)"[^>]*>', "", html)

    # 版本号写进单文件：手机上没有后端，拿不到 /api/version，
    # 设置页要显示"这台设备上是哪一版"就只能靠这里烙进去。
    ver = "dev"
    vfile = ROOT / "engine" / "_version.py"
    if vfile.is_file():
        mv = re.search(r'^VERSION\s*=\s*"([^"]+)"', vfile.read_text(encoding="utf-8"), re.M)
        if mv:
            ver = mv.group(1)
    html = html.replace("__MYONL_VERSION__", ver)

    title = "MYONL 编辑器"
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    if m:
        title = m.group(1).strip()

    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(html, encoding="utf-8")
    for name in RUNTIME_SCRIPTS:
        src = ROOT / "web" / name
        if not src.is_file():
            raise SystemExit("单文件打包：找不到运行时脚本 web/%s" % name)
        shutil.copyfile(src, out_file.parent / name)
    return {"path": str(out_file), "bytes": out_file.stat().st_size,
            "scripts": n_js, "styles": n_css, "title": title,
            "runtime": list(RUNTIME_SCRIPTS)}


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    out = Path(argv[0]) if argv else (ROOT / "dist" / "web" / "editor-single.html")
    info = build(out)
    print("已生成 %s（%.2f MB，内联 %d 个脚本 / %d 个样式）"
          % (info["path"], info["bytes"] / 1048576, info["scripts"], info["styles"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
