"""素材清单、读取、导入与网址抓取（P349 从 editor.py 拆出）。

路由仍登记在 editor.py 的 _ROUTES；本 mixin 只提供处理体。
"""
from __future__ import annotations

import base64
import binascii
import os
import re
import urllib.error
import urllib.request
from typing import TYPE_CHECKING, Any, Callable
from urllib.parse import parse_qs, unquote, urlparse

from .asset_probe import probe_blob, probe_path
from .editor_preview import _preview_cache_clear
from .editor_project import _ASSET_NAME, _safe_within

if TYPE_CHECKING:
    from .editor import EditorApp

_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
_AUDIO_EXTS = (".wav", ".ogg", ".mp3")
_VIDEO_EXTS = (".mp4", ".webm", ".mov")
_FONT_EXTS = (".ttf", ".otf")
_FRAME_SEQ = re.compile(r"^(.*)_\d{3}$")              # 帧序列命名：名称_001.png
_IMPORT_NAME = re.compile(r"^[0-9A-Za-z_一-鿿]+\.[A-Za-z0-9]+$")  # 导入文件名：白名单主体 + 扩展名
_IMPORT_MAX_BYTES = 256 * 1024 * 1024                  # 单文件上限 256MB（解码后；功能优先，不再卡 64MB）
_IMPORT_DIRS = {"images": "images", "audio": "audio", "fonts": "fonts",
                "movies": "videos"}  # movies 是跨端包里的真视频，桌面上放 videos/
_IMPORT_EXTS = {"images": _IMAGE_EXTS, "audio": _AUDIO_EXTS, "fonts": _FONT_EXTS,
                "movies": _VIDEO_EXTS}
_EXEC_EXTS = {".exe", ".py", ".sh", ".bat", ".cmd", ".com", ".dll", ".msi", ".ps1"}
_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".webp": "image/webp", ".wav": "audio/wav", ".ogg": "audio/ogg",
         ".mp3": "audio/mpeg", ".ttf": "font/ttf", ".otf": "font/otf",
         ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}


def _list_asset_names(root: str, subdir: str, exts, strip_seq: bool = False) -> list:
    """列出子目录素材名（去扩展名；strip_seq 时按 _001 规则去编号）。缺目录 → 空列表。"""
    d = os.path.join(root, subdir)
    try:
        entries = os.listdir(d)
    except OSError:
        return []
    names = []
    for fn in entries:
        if not os.path.isfile(os.path.join(d, fn)):
            continue
        stem, ext = os.path.splitext(fn)
        if ext.lower() not in exts:
            continue
        if strip_seq:
            m = _FRAME_SEQ.match(stem)
            if m:
                stem = m.group(1)
        if stem and stem not in names:
            names.append(stem)
    return sorted(names)


def _scan_assets(root: str) -> dict:
    """素材清单：只列文件名（去扩展名），不读文件内容。"""
    return {
        "images": _list_asset_names(root, "images", _IMAGE_EXTS),
        "videos": _list_asset_names(root, os.path.join("images", "videos"),
                                    _IMAGE_EXTS, strip_seq=True),
        "anims": _list_asset_names(root, os.path.join("images", "anims"),
                                   _IMAGE_EXTS, strip_seq=True),
        "audio": _list_asset_names(root, "audio", _AUDIO_EXTS),
        "movies": _list_asset_names(root, "videos", _VIDEO_EXTS),
        "fonts": _list_asset_names(root, "fonts", _FONT_EXTS),
    }


def _find_asset_file(root: str, category: str, name: str) -> str | None:
    """按类别与素材名定位实际文件（videos/anims 取首帧做缩略图）；找不到返回 None。"""
    if category == "images":
        d, pats = os.path.join(root, "images"), [name + e for e in _IMAGE_EXTS]
    elif category == "videos":
        d = os.path.join(root, "images", "videos")
        pats = [f"{name}_001{e}" for e in (".png", ".webp")]
    elif category == "anims":
        d = os.path.join(root, "images", "anims")
        pats = [f"{name}_001{e}" for e in (".png", ".webp")]
    elif category == "audio":
        d, pats = os.path.join(root, "audio"), [name + e for e in _AUDIO_EXTS]
    elif category == "movies":
        d, pats = os.path.join(root, "videos"), [name + e for e in _VIDEO_EXTS]
    elif category == "fonts":
        d, pats = os.path.join(root, "fonts"), [name + e for e in _FONT_EXTS]
    else:
        return None
    base = os.path.realpath(root)
    for fn in pats:
        p = os.path.join(d, fn)
        if not os.path.isfile(p):
            continue
        try:
            if os.path.commonpath([base, os.path.realpath(p)]) != base:
                continue    # 素材符号链接指到工程外，不认
        except ValueError:
            continue
        return p
    return None


def _save_import(root: str, category: str, filename: str, data_b64: str,
                 overwrite: bool = False) -> dict:
    """校验并归档导入素材；一律返回 dict（不抛异常，错误走 ok:False 中文消息）。

    overwrite=False（默认）：同名自动加 _1/_2 后缀，不覆盖已有素材；
    overwrite=True：覆盖同名文件（前端三选「覆盖」时使用）。
    """
    if category not in _IMPORT_DIRS:
        return {"ok": False,
                "message": f"不支持的素材类别：{category}（支持 images / audio / fonts）"}
    if not isinstance(filename, str) or not filename:
        return {"ok": False, "message": "文件名不能为空"}
    if ".." in filename or "/" in filename or "\\" in filename:
        return {"ok": False, "message": "文件名不能包含路径（不允许 .. / \\ 等）"}
    if not _IMPORT_NAME.fullmatch(filename):
        return {"ok": False, "message": "文件名只支持中文/字母/数字/下划线，加扩展名"}
    stem, ext = os.path.splitext(filename)
    ext = ext.lower()
    if ext in _EXEC_EXTS:
        return {"ok": False, "message": f"不允许导入可执行文件（{ext}）"}
    if ext not in _IMPORT_EXTS[category]:
        exts = "、".join(_IMPORT_EXTS[category])
        return {"ok": False,
                "message": f"{category} 类素材只支持扩展名：{exts}，收到的是 {ext or '（无扩展名）'}"}
    if not isinstance(data_b64, str) or not data_b64:
        return {"ok": False, "message": "文件内容为空"}
    if data_b64.startswith("data:") and "," in data_b64[:80]:
        data_b64 = data_b64.split(",", 1)[1]  # 容忍 data:URL 前缀
    if len(data_b64) > _IMPORT_MAX_BYTES * 2:
        return {"ok": False,
                "message": f"文件过大：上限 {_IMPORT_MAX_BYTES // 1024 // 1024}MB"}
    try:
        blob = base64.b64decode(data_b64, validate=True)
    except (ValueError, binascii.Error):
        return {"ok": False, "message": "文件内容不是合法的 base64 数据"}
    if len(blob) > _IMPORT_MAX_BYTES:
        return {"ok": False,
                "message": f"文件过大：上限 {_IMPORT_MAX_BYTES // 1024 // 1024}MB"}
    # P338：不只看后缀。图片真解码一次，音视频/字体认真实文件头，
    # 坏文件挡在写盘前，别等预览/播放时才报。
    probed = probe_blob(category, ext, blob)
    if not probed.get("ok"):
        return {"ok": False, "message": probed.get("message") or "素材校验失败"}
    subdir = _IMPORT_DIRS[category]
    try:
        target_dir = _safe_within(root, subdir)  # realpath 前缀校验（P7 安全模式）
    except ValueError as e:
        return {"ok": False, "message": str(e)}
    try:
        os.makedirs(target_dir, exist_ok=True)
    except OSError as e:
        return {"ok": False, "message": f"创建素材目录失败：{e}"}
    final = filename
    existed = os.path.exists(os.path.join(target_dir, final))
    if not overwrite:
        n = 0
        while os.path.exists(os.path.join(target_dir, final)):  # 同名冲突自动加后缀
            n += 1
            final = f"{stem}_{n}{ext}"
    try:
        with open(os.path.join(target_dir, final), "wb") as f:
            f.write(blob)
    except OSError as e:
        return {"ok": False, "message": f"写入文件失败：{e}"}
    resp = {"ok": True, "name": os.path.splitext(final)[0], "path": f"{subdir}/{final}"}
    resp["asset"] = {k: probed.get(k) for k in ("bytes", "width", "height", "duration", "mime")}
    resp["asset"]["added_at"] = int(os.path.getmtime(os.path.join(target_dir, final)))
    resp["asset"]["source"] = "copied"
    if not overwrite and final != filename:
        resp["renamed_from"] = filename  # 同名冲突时告知前端提示
    if overwrite and existed:
        resp["overwritten"] = True
    return resp


class AssetApiMixin:
    # 宿主契约：运行时由 _EditorHandler 提供，这里只给类型检查看。
    app: EditorApp
    _read_json: Callable[[], dict[str, Any]]
    _send_json: Callable[[int, dict[str, Any]], None]
    _current_project_root: Callable[[], str]
    send_response: Callable[..., None]
    send_header: Callable[[str, str], None]
    end_headers: Callable[[], None]
    wfile: Any

    def _get_assets(self, parsed=None) -> None:
        """素材清单（只列文件名，不读内容）。

        优先扫「当前剧本所在目录」：`--script games/x/script.gal` 启动时
        `app.data_root` 还指着仓库根，扫出来是全空的 —— 前端拿着空清单会
        把每条 @bg / @show 都标成「缺素材」，而图其实都在工程目录里。
        """
        try:
            assets = _scan_assets(self._current_project_root())
            if not any(assets.values()):
                assets = _scan_assets(self.app.data_root)
        except OSError as e:
            self._send_json(500, {"ok": False, "message": f"扫描素材失败：{e}"})
            return
        self._send_json(200, {"ok": True, "assets": assets})

    def _get_assets_meta(self, parsed=None) -> None:
        """P338：单个素材的大小/尺寸/时长/加入时间（素材卡详情用）。

        目录和 `/api/assets` 保持同源；老素材坏掉也返回一条，`valid:false`，
        不让一张坏图把整页 500 掉。
        """
        q = parse_qs(parsed.query if parsed is not None else "")
        cat = (q.get("category") or ["images"])[0]
        try:
            root = self._current_project_root()
            assets = _scan_assets(root)
            if not any(assets.values()):
                root, assets = self.app.data_root, _scan_assets(self.app.data_root)
        except OSError as e:
            self._send_json(500, {"ok": False, "message": f"扫描素材失败：{e}"})
            return
        if cat not in assets:
            self._send_json(400, {"ok": False, "message": f"没有这个素材类别：{cat}"})
            return
        meta = {}
        for name in assets[cat]:
            path = _find_asset_file(root, cat, name)
            if not path:
                continue
            info = probe_path(path, cat)
            info["source"] = "copied"
            meta[name] = info
        self._send_json(200, {"ok": True, "category": cat, "meta": meta})

    def _resolve_asset(self, category: str, name: str) -> str | None:
        """按类别取素材文件：先当前作品目录，再数据目录。

        `--script games/x/script.gal` 启动时这两个根不是一回事，
        素材列表已经按作品目录扫，取图也必须用同一个根，否则列表有、点开 404。
        """
        roots = [self._current_project_root()]
        if self.app is not None:
            roots.append(self.app.data_root)
        for root in roots:
            if not root:
                continue
            found = _find_asset_file(root, category, name)
            if found:
                return found
        return None

    def _get_asset(self, path: str) -> None:
        """读单个素材字节（缩略图/试听）。

        支持 `/api/asset/<名>`（依次在 images/videos/anims/audio/fonts 找）
        与 `/api/asset/<类别>/<名>`（明确类别，同名时用）。
        """
        rest = unquote(path[len("/api/asset/"):])
        category, _, name = rest.partition("/")
        if name:
            if category not in ("images", "videos", "anims", "audio", "movies", "fonts"):
                self._send_json(400, {"ok": False,
                                      "message": "素材地址应为 /api/asset/<名> 或 /api/asset/<类别>/<名>"})
                return
            found = self._resolve_asset(category, name) if _ASSET_NAME.fullmatch(name) else None
        else:
            if not _ASSET_NAME.fullmatch(category):
                self._send_json(400, {"ok": False, "message": f"非法素材名：{category}"})
                return
            name = category
            found = None
            for cat in ("images", "videos", "anims", "audio", "movies", "fonts"):
                found = self._resolve_asset(cat, name) or found
                if found:
                    break
        if not found:
            self._send_json(404, {"ok": False, "message": f"素材不存在：{name}"})
            return
        ext = os.path.splitext(found)[1].lower()
        try:
            size = os.path.getsize(found)
            f = open(found, "rb")
        except OSError as e:
            self._send_json(500, {"ok": False, "message": f"读取素材失败：{e}"})
            return
        with f:
            self.send_response(200)
            self.send_header("Content-Type", _MIME.get(ext, "application/octet-stream"))
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", "max-age=30")
            self.end_headers()
            while True:
                chunk = f.read(64 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def _import_asset(self, parsed=None) -> None:
        """导入素材：POST JSON {category, filename, data_b64, overwrite?}。"""
        data = self._read_json()
        category = data.get("category")
        filename = data.get("filename")
        data_b64 = data.get("data_b64", data.get("data"))
        if not isinstance(category, str) or not isinstance(filename, str) \
                or not isinstance(data_b64, str):
            self._send_json(400, {"ok": False,
                                  "message": "category / filename / data_b64 必须是字符串"})
            return
        result = _save_import(
            self.app.data_root,
            category,
            filename,
            data_b64,
            bool(data.get("overwrite", False)),
        )
        if result.get("ok"):
            # 素材变化会影响预览画面，清空内容哈希缓存
            _preview_cache_clear()
        self._send_json(200 if result.get("ok") else 400, result)

    def _import_url(self, parsed=None) -> None:
        """从网址把素材抓下来存进素材库：POST JSON {category?, url, filename?, overwrite?}。

        为什么不让前端自己 fetch：多数图床不带 CORS 头，浏览器读不到二进制；
        手机上更会被直接拦掉。后端没有这个限制。
        抓下来就是本地文件，导出时照样内嵌成单文件——不依赖对方服务器还活着。
        """
        data = self._read_json()
        url = (data.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            self._send_json(400, {"ok": False, "message": "只收 http:// 或 https:// 开头的网址"})
            return
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (compatible; MYONL/1.2)",
            })
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
                ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        except urllib.error.HTTPError as e:
            self._send_json(400, {"ok": False, "message": f"下载失败：服务器返回 {e.code}"})
            return
        except Exception as e:
            self._send_json(400, {"ok": False, "message": f"下载失败：{e}"})
            return
        if not raw:
            self._send_json(400, {"ok": False, "message": "下载到的是空文件"})
            return
        if len(raw) > _IMPORT_MAX_BYTES:
            self._send_json(400, {"ok": False,
                                  "message": f"文件超过 {_IMPORT_MAX_BYTES // 1024 // 1024} MB，先压小再来"})
            return
        # 类型：先看服务器给的 Content-Type，认不出再退回网址后缀
        ext = ""
        if ctype.startswith("image/"):
            sub = ctype.split("/", 1)[1]
            ext = {"jpeg": "jpg", "svg+xml": ""}.get(sub, sub if sub.isalnum() else "")
        elif ctype.startswith("audio/"):
            sub = ctype.split("/", 1)[1]
            ext = sub if sub.isalnum() else ""
        path_ext = os.path.splitext(urlparse(url).path)[1].lower().lstrip(".")
        if path_ext in ("png", "jpg", "jpeg", "webp", "wav", "ogg", "mp3", "ttf", "otf"):
            ext = "jpg" if path_ext == "jpeg" else path_ext
        if ext in ("png", "jpg", "webp", "wav", "ogg", "mp3", "ttf", "otf"):
            category = "audio" if ext in ("wav", "ogg", "mp3") else (
                "fonts" if ext in ("ttf", "otf") else "images")
        else:
            self._send_json(400, {
                "ok": False,
                "message": f"认不出这个网址是什么文件（Content-Type: {ctype or '未知'}）。"
                           "请直接给图片或音频的直链。",
            })
            return
        name = (data.get("filename") or "").strip()
        if not name:
            base = os.path.basename(unquote(urlparse(url).path)) or "从网址导入"
            stem = os.path.splitext(base)[0][:60] or "从网址导入"
            # 素材名只允许中文/字母/数字/下划线（剧本里 @bg 名字 按空格切分），
            # 网址里的减号、点、括号一律换成下划线
            stem = re.sub(r"[^\w\u4e00-\u9fff]+", "_", stem).strip("_") or "从网址导入"
            name = f"{stem}.{ext}"
        elif "." not in name:
            name = f"{name}.{ext}"
        result = _save_import(
            self.app.data_root, category, name,
            base64.b64encode(raw).decode("ascii"), bool(data.get("overwrite", False)),
        )
        if result.get("ok"):
            _preview_cache_clear()
            result["bytes"] = len(raw)
        self._send_json(200 if result.get("ok") else 400, result)

