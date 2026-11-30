"""网页版导出与本地预览：分目录包、zip 大素材包、预览文件服务。

从 editor.py 拆出来，避免主文件继续膨胀（P173 单文件预算只许降）。
路由仍登记在 editor.py 的 _ROUTES 注册表，方法由本 mixin 提供。
"""
from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, Callable
from urllib.parse import quote, unquote

from .editor_project import _safe_within

if TYPE_CHECKING:
    from .editor import EditorApp


class WebExportMixin:
    # 宿主契约：运行时由 _EditorHandler 提供，这里只给类型检查看。
    app: EditorApp
    _read_json: Callable[[], dict[str, Any]]
    _send_json: Callable[[int, dict[str, Any]], None]
    send_response: Callable[..., None]
    send_header: Callable[[str, str], None]
    end_headers: Callable[[], None]
    wfile: Any
    def _export_web(self, parsed=None) -> None:
        """P54：把当前工程编译成「手机网页包」（竖屏/横屏都能跑）。

        和打包 exe 是两条腿：exe 给桌面、静态网页包给手机和 itch.io 这类平台。
        编译器在 engine/webpack.py，播放器在 web/，这里只负责串起来 + 给个预览地址。
        同一趟顺手压 zip：大素材走外置包，HTML 不内联 base64。
        """
        from . import webpack as webpack_mod
        from .webrelease import zip_web_folder

        data = self._read_json()
        root = str(getattr(self.app, "project_root", "") or "")
        if not root or not os.path.isdir(root):
            self._send_json(400, {"ok": False, "message": "还没打开工程，无法导出"})
            return
        folder = os.path.basename(os.path.normpath(root))
        pack_root_fn = getattr(self.app, "pack_root", None)   # 类型上 app 可能是 None
        if not callable(pack_root_fn):
            self._send_json(500, {"ok": False, "message": "编辑器没有发行根，无法导出"})
            return
        base = str(pack_root_fn())
        out = os.path.join(base, "dist", "web", folder)
        zip_path = os.path.join(base, "dist", "web-zip", folder + ".zip")
        title = str(data.get("title") or "").strip()
        try:
            stat = webpack_mod.build_web(root, out, title=title)
            zstat = zip_web_folder(out, zip_path, title=title)
        except Exception as e:   # noqa: BLE001 — 统一回一句人话
            self._send_json(500, {"ok": False, "message": f"导出手机版失败：{e}"})
            return
        self._send_json(200, {
            "ok": True,
            "out": stat["out"],
            "url": "/web-preview/" + folder + "/index.html",
            "zip_url": "/web-zip/" + folder + ".zip",
            "zip_bytes": zstat["bytes"],
            "zip_mb": round(zstat["bytes"] / (1024 * 1024), 2),
            "zip_files": zstat["files"],
            "instructions": stat["instructions"],
            "images": stat["images"],
            "missing": stat["missing"],
            "unsupported": stat["unsupported"],
        })

    def _serve_web_preview(self, path: str) -> None:
        """服务「导出手机版」的产物目录，让作者点一下就真在浏览器里跑起来。

        只认 /web-preview/<工程文件夹>/<相对路径>，且整条路径必须落在
        <pack_root>/web 里，防止 ../ 之类的越界读取。
        """
        rel = path[len("/web-preview/"):]
        pack_root_fn = getattr(self.app, "pack_root", None)
        base = os.path.join(str(pack_root_fn()) if callable(pack_root_fn) else "", "dist", "web")
        try:
            target = _safe_within(base, unquote(rel))
        except ValueError:
            self._send_json(400, {"error": "预览路径不合法"})
            return
        if not os.path.isfile(target):
            self._send_json(404, {"error": "预览文件不存在，先点一次「导出手机版」"})
            return
        ext = os.path.splitext(target)[1].lower()
        mime = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                ".json": "application/json; charset=utf-8", ".png": "image/png",
                ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
                ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".wav": "audio/wav"}.get(
                    ext, "application/octet-stream")
        try:
            with open(target, "rb") as f:
                body = f.read()
        except OSError as e:
            self._send_json(500, {"error": f"读预览文件失败：{e}"})
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_web_zip(self, path: str) -> None:
        """下载大素材网页版 zip：/web-zip/<工程文件夹>.zip"""
        rel = path[len("/web-zip/"):]
        pack_root_fn = getattr(self.app, "pack_root", None)
        base = os.path.join(str(pack_root_fn()) if callable(pack_root_fn) else "",
                            "dist", "web-zip")
        try:
            target = _safe_within(base, unquote(rel))
        except ValueError:
            self._send_json(400, {"error": "路径不合法"})
            return
        if not os.path.isfile(target) or not target.lower().endswith(".zip"):
            self._send_json(404, {"error": "还没有这个网页版 ZIP，先点一次「导出手机版」"})
            return
        try:
            with open(target, "rb") as f:
                body = f.read()
        except OSError as exc:
            self._send_json(500, {"error": f"读文件失败：{exc}"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition",
                         "attachment; filename*=UTF-8''" + quote(os.path.basename(target), safe=""))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
