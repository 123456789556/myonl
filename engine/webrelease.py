"""把编译好的分目录网页包压成 zip（大素材发行）。

单独一个文件：webpack.py 已经到 P173 预算上限，压包不是编译逻辑，不该再往里塞。
zip 里额外写 pack.js 并把 index.html 的引用改过去：双击 index.html 走 file:// 时
浏览器会拦 fetch("pack.json")，脚本标签却可以读本地文件。
"""
from __future__ import annotations

import json
import os
import zipfile

# 已经压缩过的格式再 deflate 一遍：CPU 白烧，体积几乎不变。
# 一个几百 MB 的语音库压一遍要多花几分钟到几十分钟，换来的通常是 0%。
_STORED_EXT = {
    ".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif",
    ".mp3", ".ogg", ".m4a", ".aac", ".opus",
    ".mp4", ".webm", ".mov", ".mkv",
    ".zip", ".gz", ".woff2",
}


def zip_web_folder(folder: str, zip_path: str, *, title: str = "") -> dict:
    """把已经编好的分目录网页包压成一个 .zip。

    HTML 只留播放器和剧本，图片/音频/视频按相对路径留在 zip 里；解压后双击
    index.html 即可离线打开。不走 base64 内联，素材再大也不会把首屏 HTML 撑爆。
    """
    folder = str(folder)
    zip_path = str(zip_path)
    if not os.path.isdir(folder):
        raise FileNotFoundError(f"网页包目录不存在：{folder}")
    os.makedirs(os.path.dirname(os.path.abspath(zip_path)), exist_ok=True)

    with open(os.path.join(folder, "pack.json"), encoding="utf-8") as f:
        pack = json.load(f)
    pack_js = "window.__MYONL_PACK__=" + json.dumps(
        pack, ensure_ascii=False, separators=(",", ":")) + ";"
    pack_js = pack_js.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")

    with open(os.path.join(folder, "index.html"), encoding="utf-8") as f:
        html = f.read()
    needle = '<script src="myonl-core.js"></script>'
    if "pack.js" not in html:
        if needle in html:
            html = html.replace(needle, '<script src="pack.js"></script>\n' + needle, 1)
        else:  # 模板改过也不许静默产出打不开的包
            raise ValueError("index.html 里找不到 myonl-core.js，无法接 pack.js")

    files = 0
    total = 0
    tmp = zip_path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)

    def _put(zf, rel, src):
        """媒体直存、文本压缩。存进去的字节和磁盘一致，解压后不变。"""
        ext = os.path.splitext(rel)[1].lower()
        if ext in _STORED_EXT:
            zf.write(src, rel, compress_type=zipfile.ZIP_STORED)
        else:
            zf.write(src, rel, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)

    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6,
                         allowZip64=True) as zf:
        for root, _dirs, names in os.walk(folder):
            for name in sorted(names):
                src = os.path.join(root, name)
                rel = os.path.relpath(src, folder).replace(os.sep, "/")
                if rel == "pack.js":
                    continue  # 以这次根据 pack.json 重新生成的为准
                total += os.path.getsize(src)
                if rel == "index.html":
                    zf.writestr(rel, html, compress_type=zipfile.ZIP_DEFLATED,
                                compresslevel=6)
                else:
                    _put(zf, rel, src)
                files += 1
        zf.writestr("pack.js", pack_js)
        files += 1
        zf.writestr(
            "README.txt",
            "MYONL 网页版（素材外置）\n\n"
            "解压后双击 index.html 用浏览器打开。\n"
            "图片、音频、视频都在 assets/ 里；把整个文件夹一起发给别人，不要只发 index.html。\n"
            "素材再大也走这条；单文件 HTML 仍适合小作品。\n",
        )
        files += 1
    os.replace(tmp, zip_path)
    return {
        "out": zip_path,
        "bytes": os.path.getsize(zip_path),
        "files": files,
        "source_bytes": total,
        "title": title,
    }
