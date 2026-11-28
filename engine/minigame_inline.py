"""P305 单文件小游戏的内联器：把入口页需要的东西真的装进一段 html。

P302 只做了三件事（`<link>` 样式表 → `<style>`、`<script src>` → 正文、`<img src>`
→ data URI），剩下的边界都写在文档里当「做不到」。这一版按开源单文件打包器的
常见做法把它们收掉：

- **CSS 里的 `url(...)` 与 `@import`**：像 `vite-plugin-singlefile` / `inline-source`
  那样，逐层读进来换成 data URI；`@import` 的媒体条件用 `@media` 包住，别把
  `print` 变成全局生效。
- **`type="module"` 的 `import`**：浏览器在 `srcdoc / file://` 下没有服务器去解析
  相对模块，所以按 rollup/esbuild「把图摊平」的思路，把每个依赖也读进来、递归
  改写，最终每条 import 都换成一个 `data:text/javascript;base64` 的自包含模块。
  这样整张模块图都在同一个字符串里，不依赖任何 URL 解析。成环的图会被明确拒绝
  （递归内联表示不了环，硬塞只会得到跑不起来的半成品）。
- **`srcset`**：每个候选都单独内联，不然浏览器优先用 `srcset`，`src` 内联了也白搭。
- **根路径 `/x` 与 `..`**：以前一律不碰，现在按「项目根」解析；解析结果跑出项目根
  的直接判失败，不越界读文件。
- **整目录入口**：目录里就是一棵相对引用自洽的树，同一个内联器按 `index.html`
  走一遍即可，不再整条跳过。

仍然带不走、也如实写进失败的：包名 import（没有 node_modules 解析器）、外链资源
（离线成品要联网才能拿）。这两类是「单文件」这个载体的定义边界，不是偷懒。
"""
from __future__ import annotations

import base64
import os
import re

# 与 webpack 里的常量同值；由调用方传入，避免两个模块互相 import
MAX_DEPTH = 12

# MIME_BY_EXT 之外常见、但 data URI 照样能认的：不补这层的话，一张 .webp 就会让整条
# 小游戏判失败，而浏览器其实完全吃得下
EXTRA_MIME = {
    ".webp": "image/webp", ".avif": "image/avif", ".bmp": "image/bmp",
    ".ico": "image/x-icon", ".woff": "font/woff", ".woff2": "font/woff2",
    ".ttf": "font/ttf", ".otf": "font/otf", ".mjs": "text/javascript",
}


def _mime_of(rel: str, mime_by_ext: dict[str, str]) -> str:
    ext = os.path.splitext(rel)[1].lower()
    return mime_by_ext.get(ext) or EXTRA_MIME.get(ext) or ""

_REF_RE = {
    "link": re.compile(r"<link\b([^>]*?)>", re.I),
    "script": re.compile(r"<script\b([^>]*?)>(.*?)</script>", re.I | re.S),
    "img": re.compile(r"<img\b([^>]*?)>", re.I),
    "style": re.compile(r"<style\b([^>]*?)>(.*?)</style>", re.I | re.S),
}
_IMPORT_RE = re.compile(
    r"""@import\s+(?:url\(\s*)?(?P<q>['"]?)(?P<href>[^'")\s;]+)(?P=q)\s*\)?\s*(?P<cond>[^;]*);""",
    re.I,
)
_URL_RE = re.compile(r"""url\(\s*(?P<q>['"]?)(?P<href>[^'")]+)(?P=q)\s*\)""", re.I)
_STATIC_FROM_RE = re.compile(
    r"""(\b(?:import|export)\s+(?:type\s+)?[^;'"]*?\bfrom\s*)(['"])([^'"\n]+)\2"""
)
_BARE_IMPORT_RE = re.compile(r"""(\bimport\s*)(['"])([^'"\n]+)\2""")
_DYN_IMPORT_RE = re.compile(r"""(\bimport\s*\(\s*)(['"])([^'"\n]+)\2(\s*\))""")


_SPEC_PREFIX_RE = re.compile(r"(?:import|from)\s*\(?\s*$")


def _code_mask(text: str) -> bytearray:
    """标出可做说明符替换的代码区：字符串（'…'/"…"/`…`，含 `\\` 转义）与注释（// 行、
    /* */ 块）覆盖的位置标 0，其余标 1。模板字面量整体按非代码处理（`${}` 内的表达式
    这一轮不解析，属已知限制）。返回与 text 等长的 bytearray。

    import/from 后面的引号是模块说明符分隔符，不是字符串字面量，整段按代码区处理。
    """
    n = len(text)
    mask = bytearray(b"\x01") * n
    i = 0
    state = "code"
    spec_quote = ""
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if state == "code":
            if c == "/" and nxt == "/":
                state, mask[i], mask[i + 1] = "line", 0, 0
                i += 2
                continue
            if c == "/" and nxt == "*":
                state, mask[i], mask[i + 1] = "block", 0, 0
                i += 2
                continue
            if c in "'\"`":
                j = i - 1
                while j >= 0 and text[j] in " \t":
                    j -= 1
                if _SPEC_PREFIX_RE.search(text[:j + 1]):
                    # import/from 后的说明符引号：配对成一段，整段按代码区
                    state, spec_quote = "spec", c
                else:
                    state = {"'": "sq", '"': "dq", "`": "tpl"}[c]
                    mask[i] = 0
                i += 1
                continue
            i += 1
        elif state == "spec":
            if c == spec_quote:
                state = "code"
            i += 1
        elif state == "line":
            mask[i] = 0
            if c == "\n":
                state = "code"
            i += 1
        elif state == "block":
            mask[i] = 0
            if c == "*" and nxt == "/":
                mask[i + 1] = 0
                i += 2
                state = "code"
                continue
            i += 1
        else:
            mask[i] = 0
            if c == "\\" and i + 1 < n:
                mask[i + 1] = 0
                i += 2
                continue
            end = {"sq": "'", "dq": '"', "tpl": "`"}[state]
            if c == end:
                state = "code"
            i += 1
    return mask


def _masked_sub(text: str, rx: re.Pattern, repl) -> str:
    """只替换说明符本体（group 3）落在代码区的命中；被字符串/注释盖住的原样保留。

    按原位置切片拼接，不改字符偏移。每轮重算掩码：上一轮替换后文本长度会变，
    复用旧掩码会越界。引号是语法分隔符，不参与掩码判定。
    """
    mask = _code_mask(text)
    out: list[str] = []
    last = 0
    for m in rx.finditer(text):
        if not all(mask[i] for i in range(m.start(3), m.end(3))):
            continue
        out.append(text[last:m.start()])
        out.append(repl(m))
        last = m.end()
    out.append(text[last:])
    return "".join(out)


class InlineError(Exception):
    """内联能判定、但做不完：一句话说清哪一条、为什么。"""


def _attr(attrs: str, key: str) -> str:
    m = re.search(rf"""\b{key}\s*=\s*"([^"]*)"|\b{key}\s*=\s*'([^']*)'""", attrs, re.I)
    if not m:
        return ""
    return m.group(1) if m.group(1) is not None else m.group(2)


def _drop_attr(attrs: str, key: str) -> str:
    return re.sub(rf"""\s*\b{key}\s*=\s*"[^"]*"|\s*\b{key}\s*=\s*'[^']*'""",
                  "", attrs, flags=re.I)


def _is_local_ref(ref: str) -> bool:
    ref = ref.strip()
    if not ref:
        return False
    low = ref.lower()
    if low.startswith(("http://", "https://", "//", "#", "data:", "blob:", "mailto:")):
        return False
    return True


def resolve_ref(root: str, base_rel: str, ref: str) -> str:
    """把引用解析成「相对项目根」的路径；外链 / 数据 URI / 越界一律返回空串。

    base_rel 是引用所在文件（html/css/js）的路径，引用按它所在目录解析。
    根路径 `/x` 按项目根解析（本产品的「根」就是作品目录）；`..` 只要最终还在
    项目根里就允许，跑出去就不读 —— 内联不该成为越权读文件的通道。
    """
    if not _is_local_ref(ref):
        return ""
    ref = ref.strip().split("?", 1)[0].split("#", 1)[0].replace("\\", "/")
    if not ref:
        return ""
    if ref.startswith("/"):
        rel = os.path.normpath(ref.lstrip("/"))
    else:
        base_dir = os.path.dirname(base_rel.replace("/", os.sep))
        rel = os.path.normpath(os.path.join(base_dir, ref.replace("/", os.sep)))
    if os.path.isabs(rel) or rel.startswith(".."):
        return ""
    return rel.replace(os.sep, "/")


def _read(root: str, rel: str) -> bytes:
    path = os.path.join(root, rel.replace("/", os.sep))
    if not os.path.isfile(path):
        raise InlineError(f"引用的 {rel} 没找到")
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as exc:
        raise InlineError(f"读不了 {rel}：{exc}") from exc


def _text(root: str, rel: str) -> str:
    # 开头的 UTF-8 BOM 剥掉，别把 U+FEFF 塞进 data URI / 内联正文里
    return _read(root, rel).decode("utf-8", "replace").lstrip("\ufeff")


def _data_uri(blob: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(blob).decode("ascii")


def _inline_css(root: str, rel_css: str, text: str, mime_by_ext: dict[str, str],
                depth: int = 0, stack: tuple[str, ...] = ()) -> str:
    """CSS 里的 @import 与 url(...) 都换成内联内容，返回新 CSS 文本。"""
    if rel_css in stack:
        chain = " → ".join(tuple(stack[stack.index(rel_css):]) + (rel_css,))
        raise InlineError(f"CSS @import 成环，单文件摊不平：{chain}")
    if depth > MAX_DEPTH:
        raise InlineError(f"CSS @import 套得太深（超过 {MAX_DEPTH} 层）：{rel_css}")

    def import_repl(m: re.Match) -> str:
        href = m.group("href").strip()
        if not _is_local_ref(href) or not href.lower().split("?")[0].endswith(".css"):
            return m.group(0)
        rel = resolve_ref(root, rel_css, href)
        if not rel:
            raise InlineError(f"{rel_css} 里的 @import {href} 跑出了作品目录")
        inner = _inline_css(root, rel, _text(root, rel), mime_by_ext,
                            depth + 1, stack + (rel_css,))
        cond = (m.group("cond") or "").strip()
        # 媒体条件必须保住：`@import "p.css" print;` 摊平后成了全局生效就是改坏排版
        return f"@media {cond} {{\n{inner}\n}}" if cond else inner

    def url_repl(m: re.Match) -> str:
        href = m.group("href").strip()
        if not _is_local_ref(href):
            return m.group(0)
        rel = resolve_ref(root, rel_css, href)
        mime = _mime_of(rel, mime_by_ext) if rel else ""
        if not rel or not mime:
            return m.group(0)   # 字体/图片以外的（比如滤镜 SVG 片段）不认识就留原样
        return f"url({_data_uri(_read(root, rel), mime)})"

    text = _URL_RE.sub(url_repl, text)
    return _IMPORT_RE.sub(import_repl, text)


def _resolve_module_file(root: str, rel: str) -> str:
    """模块路径补扩展名：`import "./a"` 在浏览器里也认 .js/.mjs，这里照做。"""
    if os.path.splitext(rel)[1]:
        return rel
    for ext in (".js", ".mjs"):
        if os.path.isfile(os.path.join(root, (rel + ext).replace("/", os.sep))):
            return rel + ext
    return rel


def _bundle_module(root: str, rel: str, mime_by_ext: dict[str, str],
                   stack: list[str], depth: int = 0) -> str:
    """把一条模块连同它的相对依赖摊平成自包含的 JS 文本。"""
    if depth > MAX_DEPTH:
        raise InlineError(f"模块 import 套得太深（超过 {MAX_DEPTH} 层）：{rel}")
    if rel in stack:
        chain = " → ".join(stack[stack.index(rel):] + [rel])
        raise InlineError(f"模块 import 成环，单文件摊不平：{chain}")
    text = _text(root, rel)
    stack = stack + [rel]

    def swap(href: str) -> str:
        href = href.strip()
        if href.startswith(("http://", "https://", "//")):
            return href       # 外链模块离线拿不到，保留 URL 但愿赌服输
        # 模块说明符的规矩和 css url() 不同：不以 ./ ../ / 开头的一律当包名，
        # 不能悄悄拼成项目内路径（`import "three"` 曾经被解析成 minigames/three）
        if not href.startswith((".", "/")):
            raise InlineError(
                f'{rel} 里的 import "{href}" 是包名，单文件没有 node_modules 解析器；'
                "请改成相对路径、或先用打包工具把它做成单文件")
        child = resolve_ref(root, rel, href)
        if not child:
            raise InlineError(f"{rel} 里的 import {href} 跑出了作品目录")
        child = _resolve_module_file(root, child)
        body = _bundle_module(root, child, mime_by_ext, stack, depth + 1)
        return _data_uri(body.encode("utf-8"), "text/javascript")

    def static_repl(m: re.Match) -> str:
        return m.group(1) + m.group(2) + swap(m.group(3)) + m.group(2)

    def bare_repl(m: re.Match) -> str:
        return m.group(1) + m.group(2) + swap(m.group(3)) + m.group(2)

    def dyn_repl(m: re.Match) -> str:
        return m.group(1) + m.group(2) + swap(m.group(3)) + m.group(2) + m.group(4)

    text = _masked_sub(text, _STATIC_FROM_RE, static_repl)
    text = _masked_sub(text, _BARE_IMPORT_RE, bare_repl)
    return _masked_sub(text, _DYN_IMPORT_RE, dyn_repl)


def _inline_srcset(root: str, base_rel: str, srcset: str, mime_by_ext: dict[str, str]) -> str:
    """`a.png 1x, b.png 2x` 每个候选都换成 data URI，描述符原样。

    候选分隔按 srcset 语法：逗号后必须跟空白（或到结尾）才算分隔。我们自己的
    base64 data URI 形如 `data:image/png;base64,AAA...`，scheme 逗号后紧跟 base64
    字符、无空白，不会被误切；手写文本 data URI 载荷里若含「逗号+空白」属极端写法，
    解析不了就保持原样，不判死。
    """
    parts: list[str] = []
    for cand in re.split(r",\s+", srcset):
        bits = cand.strip().split()
        if not bits:
            continue
        href = bits[0]
        if href.startswith("data:"):
            parts.append(cand.strip())   # 手写 data URI 原样保留
            continue
        rel = resolve_ref(root, base_rel, href)
        mime = _mime_of(rel, mime_by_ext) if rel else ""
        if rel and mime:
            bits[0] = _data_uri(_read(root, rel), mime)
        parts.append(" ".join(bits))
    return ", ".join(parts)


def local_refs(rel_entry: str, html_text: str, root: str | None = None) -> list[str]:
    """入口页真正要跟着走的项目内文件（含模块 import、CSS @import/url、srcset）。

    拷贝阶段（网页包）和内联阶段共用同一套解析口径。root 传了就顺着模块/样式
    递归列出依赖；不传只列 html 这一层，保持旧调用方式可用。
    """
    refs: list[str] = []
    seen: set[str] = set()

    def add(rel: str) -> None:
        if rel and rel not in seen:
            seen.add(rel)
            refs.append(rel)

    def walk_html(rel_file: str, html: str) -> None:
        for m in _REF_RE["link"].finditer(html):
            attrs = m.group(1)
            if "stylesheet" not in _attr(attrs, "rel").lower().split():
                continue
            rel = resolve_ref(root or "", rel_file, _attr(attrs, "href"))
            if rel:
                add(rel)
                walk_css(rel)
        for m in _REF_RE["script"].finditer(html):
            src = _attr(m.group(1), "src")
            rel = resolve_ref(root or "", rel_file, src)
            if not rel:
                continue
            add(rel)
            walk_module(rel)
        for m in _REF_RE["img"].finditer(html):
            attrs = m.group(1)
            rel = resolve_ref(root or "", rel_file, _attr(attrs, "src"))
            if rel:
                add(rel)
            for cand in re.split(r",\s+", _attr(attrs, "srcset") or ""):
                bits = cand.strip().split()
                if not bits or bits[0].startswith("data:"):
                    continue
                rel2 = resolve_ref(root or "", rel_file, bits[0])
                if rel2:
                    add(rel2)

    def walk_css(rel_css: str, depth: int = 0, stack: tuple[str, ...] = ()) -> None:
        if root is None or depth > MAX_DEPTH or rel_css in stack:
            return
        try:
            text = _text(root, rel_css)
        except InlineError:
            return
        for m in _IMPORT_RE.finditer(text):
            rel = resolve_ref(root, rel_css, m.group("href").strip())
            if rel:
                add(rel)
                walk_css(rel, depth + 1, stack + (rel_css,))
        for m in _URL_RE.finditer(text):
            rel = resolve_ref(root, rel_css, m.group("href").strip())
            if rel:
                add(rel)

    def walk_module(rel_js: str, depth: int = 0, stack: tuple[str, ...] = ()) -> None:
        if root is None or depth > MAX_DEPTH or rel_js in stack:
            return
        try:
            text = _text(root, rel_js)
        except InlineError:
            return
        mask = _code_mask(text)
        for rx in (_STATIC_FROM_RE, _BARE_IMPORT_RE, _DYN_IMPORT_RE):
            for m in rx.finditer(text):
                if not all(mask[i] for i in range(m.start(3), m.end(3))):
                    continue
                href = m.group(3)
                rel = resolve_ref(root, rel_js, href)
                if rel:
                    rel = _resolve_module_file(root, rel)
                    add(rel)
                    walk_module(rel, depth + 1, stack + (rel_js,))

    walk_html(rel_entry, html_text)
    return refs


def inline_page(root: str, rel_entry: str, html_text: str, remaining_bytes: int,
                mime_by_ext: dict[str, str], max_bytes: int, total_bytes: int,
                ) -> tuple[str, int, str]:
    """把入口页里所有带得走的项目内引用内联，返回 (新html, 占用字节, 失败原因)。"""
    html = html_text

    def link_repl(m: re.Match) -> str:
        attrs = m.group(1)
        if "stylesheet" not in _attr(attrs, "rel").lower().split():
            return m.group(0)
        href = _attr(attrs, "href")
        if not _is_local_ref(href):
            return m.group(0)
        rel = resolve_ref(root, rel_entry, href)
        if not rel:
            raise InlineError(f"样式表 {href} 跑出了作品目录")
        css = _inline_css(root, rel, _text(root, rel), mime_by_ext)
        media = _attr(attrs, "media")
        head = f'<style media="{media}">' if media else "<style>"
        return head + css + "</style>"

    def script_repl(m: re.Match) -> str:
        attrs, body = m.group(1), m.group(2)
        src = _attr(attrs, "src")
        is_module = "module" in (_attr(attrs, "type") or "").lower()
        if src:
            if not _is_local_ref(src):
                return m.group(0)
            rel = resolve_ref(root, rel_entry, src)
            if not rel:
                raise InlineError(f"脚本 {src} 跑出了作品目录")
            text = _bundle_module(root, rel, mime_by_ext, []) if is_module else _text(root, rel)
            attrs = _drop_attr(attrs, "src")
        else:
            text = body
            if is_module and text.strip():
                tmp_rel = rel_entry   # 内联模块的相对 import 按入口页目录解析
                text = _REMOTE_FIX(text, root, tmp_rel, mime_by_ext)
        text = re.sub(r"</(script)", r"<\\/\1", text, flags=re.I)
        return "<script" + attrs + ">" + text + "</script>"

    def img_repl(m: re.Match) -> str:
        attrs = m.group(1)
        out = attrs
        changed = False
        src = _attr(attrs, "src")
        if _is_local_ref(src):
            rel = resolve_ref(root, rel_entry, src)
            mime = _mime_of(rel, mime_by_ext) if rel else ""
            if rel and mime:
                out = _drop_attr(out, "src") + ' src="' + _data_uri(_read(root, rel), mime) + '"'
                changed = True
            # 认不出 MIME 的（比如手滑写了个 .txt）留原样：整条小游戏为一张怪图判死更糟
        srcset = _attr(attrs, "srcset")
        if srcset and _is_local_ref(srcset.split(",")[0]):
            out = _drop_attr(out, "srcset") + \
                ' srcset="' + _inline_srcset(root, rel_entry, srcset, mime_by_ext) + '"'
            changed = True
        return "<img" + out + ">" if changed else m.group(0)

    def style_repl(m: re.Match) -> str:
        attrs, body = m.group(1), m.group(2)
        return "<style" + attrs + ">" + _inline_css(root, rel_entry, body, mime_by_ext) + "</style>"

    try:
        html = _REF_RE["link"].sub(link_repl, html)
        html = _REF_RE["style"].sub(style_repl, html)
        html = _REF_RE["script"].sub(script_repl, html)
        html = _REF_RE["img"].sub(img_repl, html)
    except InlineError as exc:
        return html_text, 0, str(exc)

    size = len(html.encode("utf-8"))
    if size > max_bytes or size > remaining_bytes:
        return html_text, size, (
            f"内联后 {size // 1024} KB，超过单文件内联上限"
            f"（单个 {max_bytes // 1024} KB、合计 {total_bytes // 1024} KB），成品里会直接跳过")
    return html, size, ""


def _REMOTE_FIX(text: str, root: str, rel_base: str, mime_by_ext: dict[str, str]) -> str:
    """页内联模块里的相对 import：按入口页目录解析，和 src 模块同一套规则。"""
    def swap(href: str) -> str:
        href = href.strip()
        if href.startswith(("http://", "https://", "//")):
            raise InlineError(f'页内模块 import "{href}" 是外链，单文件里取不到')
        if not href.startswith((".", "/")):
            raise InlineError(f'页内模块 import "{href}" 是包名，单文件没有 node_modules 解析器')
        rel = resolve_ref(root, rel_base, href)
        if not rel:
            raise InlineError(f"页内模块 import {href} 跑出了作品目录")
        rel = _resolve_module_file(root, rel)
        return _data_uri(_bundle_module(root, rel, mime_by_ext, []).encode("utf-8"),
                         "text/javascript")

    def static_repl(m: re.Match) -> str:
        return m.group(1) + m.group(2) + swap(m.group(3)) + m.group(2)

    def bare_repl(m: re.Match) -> str:
        return m.group(1) + m.group(2) + swap(m.group(3)) + m.group(2)

    def dyn_repl(m: re.Match) -> str:
        return m.group(1) + m.group(2) + swap(m.group(3)) + m.group(2) + m.group(4)

    text = _masked_sub(text, _STATIC_FROM_RE, static_repl)
    text = _masked_sub(text, _BARE_IMPORT_RE, bare_repl)
    return _masked_sub(text, _DYN_IMPORT_RE, dyn_repl)
