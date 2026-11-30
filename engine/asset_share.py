# -*- coding: utf-8 -*-
"""P309/P310：作品封面与跨作品借素材。

封面存在工程根 `.editor_config.json` 的 `cover` 键里（素材名，不带扩展名），
跟工程一起搬走；没有封面 / 封面文件被删就退回「名字带 bg 的图 → icon.png → 第一张图」。

借素材只读 `games/` 的直接子目录：列出别的作品里有什么，复制一份过来；
不覆盖同名目标（409），不做移动。缩略图仍走 `/api/thumb`，只是多认 project 参数。
"""
from __future__ import annotations

import json
import os
import shutil
from typing import Any, Protocol

_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
_BORROW_CATS = ("images", "audio", "fonts", "videos", "anims")
_AUDIO_EXTS = (".wav", ".ogg", ".mp3", ".m4a", ".flac", ".opus")
_FONT_EXTS = (".ttf", ".otf", ".ttc")
_COVER_KEY = "cover"
_UI_TEXTURES = {"paper", "textbox"}   # P313：编辑器垫底的灰纹理，不是作者素材，不借


def _find(root: str, category: str, name: str) -> str | None:
    from .editor_asset_api import _find_asset_file
    return _find_asset_file(root, category, name)


def _safe_part(value: Any) -> str:
    """作品名 / 素材名：单段、无分隔符、无空字节。"""
    text = str(value or "").strip()
    if not text or len(text) > 160 or "\x00" in text:
        return ""
    if "/" in text or "\\" in text or text in (".", ".."):
        return ""
    return text


def _project_dir(games: str | None, folder: str) -> str:
    if not games:
        return ""
    base = os.path.realpath(games)
    proj = os.path.realpath(os.path.join(base, folder))
    if os.path.dirname(proj) != base or not os.path.isdir(proj):
        return ""
    return proj


def _auto_cover(root: str) -> str:
    """没有作者指定封面时，按老规矩选一张（给前端显示「当前用的是哪张」）。"""
    img_dir = os.path.join(root, "images")
    if not os.path.isdir(img_dir):
        return ""
    names = sorted(n for n in os.listdir(img_dir)
                   if os.path.splitext(n)[1].lower() in _IMAGE_EXTS)
    for name in names:
        if "bg" in name.lower():
            return os.path.splitext(name)[0]
    if os.path.isfile(os.path.join(root, "icon.png")):
        return "icon"
    return os.path.splitext(names[0])[0] if names else ""


def cover_name(root: str) -> str:
    """作者指定的封面素材名；文件不在就当没设。"""
    try:
        with open(os.path.join(root, ".editor_config.json"), "r", encoding="utf-8") as f:
            conf = json.load(f)
    except (OSError, ValueError):
        return ""
    name = _safe_part(conf.get(_COVER_KEY) if isinstance(conf, dict) else "")
    if not name:
        return ""
    for ext in _IMAGE_EXTS:
        if os.path.isfile(os.path.join(root, "images", name + ext)):
            return name
    return ""


def set_cover(root: str, name: str) -> dict:
    """写 / 清封面。只让写 images 里真实存在的图，避免 config 里挂一个空名字。"""
    path = os.path.join(root, ".editor_config.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            conf = json.load(f)
    except (OSError, ValueError):
        conf = {}
    if not isinstance(conf, dict):
        conf = {}
    clean = _safe_part(name)
    if clean:
        found = any(os.path.isfile(os.path.join(root, "images", clean + ext))
                    for ext in _IMAGE_EXTS)
        if not found:
            return {"ok": False, "message": "图片库里没有「" + clean + "」"}
        conf[_COVER_KEY] = clean
    else:
        conf.pop(_COVER_KEY, None)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(conf, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return {"ok": True, "cover": clean}


def _names(root: str, category: str) -> list[str]:
    if category == "images":
        d, exts, strip = os.path.join(root, "images"), _IMAGE_EXTS, True
    elif category == "audio":
        d, exts, strip = os.path.join(root, "audio"), _AUDIO_EXTS, True
    elif category == "fonts":
        d, exts, strip = os.path.join(root, "fonts"), _FONT_EXTS, True
    else:
        d, exts, strip = os.path.join(root, "images", category), (".png", ".webp"), False
    if not os.path.isdir(d):
        return []
    out = []
    for n in sorted(os.listdir(d)):
        p = os.path.join(d, n)
        if not os.path.isfile(p) or os.path.splitext(n)[1].lower() not in exts:
            continue
        if strip:
            stem = os.path.splitext(n)[0]
        else:
            # 帧序列：`名字_001.png` → 名字；单帧 a.png 也算一张视频/动画
            stem = n.rsplit("_", 1)[0] if "_" in n else os.path.splitext(n)[0]
        if stem and stem not in out:
            out.append(stem)
    return out[:300]


def list_borrowable(games: str | None, current: str) -> list[dict]:
    """别的作品里能借的素材（不含当前工程；隐藏目录跳过）。"""
    if not games or not os.path.isdir(games):
        return []
    base = os.path.realpath(games)
    cur = os.path.realpath(current or "")
    have = {cat: set(_names(cur, cat)) for cat in _BORROW_CATS}
    out = []
    for entry in sorted(os.listdir(base)):
        if entry.startswith("."):
            continue
        proj = os.path.join(base, entry)
        if not os.path.isdir(proj):
            continue
        if os.path.realpath(proj) == cur:
            continue
        item: dict[str, Any] = {"project": entry}
        for cat in _BORROW_CATS:
            # P313：同名已经在当前作品里的不再列——借过来也只会 409，白占一屏
            names = [n for n in _names(proj, cat) if n not in have[cat]]
            if cat == "images":
                names = [n for n in names if n not in _UI_TEXTURES]
            item[cat] = names
        if any(item[cat] for cat in _BORROW_CATS):
            out.append(item)
    return out


def copy_asset(games: str | None, current: str, project: Any, category: Any, name: Any) -> dict:
    """把别的作品里的一个素材复制到当前工程；同名已存在时报 409，不覆盖。"""
    proj_name = _safe_part(project)
    asset = _safe_part(name)
    cat = str(category or "").strip()
    if not proj_name or not asset or cat not in _BORROW_CATS:
        raise ValueError("作品名或素材名不合法")
    cur = os.path.realpath(current or "")
    src_root = _project_dir(games, proj_name)
    if not src_root or src_root == cur:
        raise ValueError("没有这个作品")
    if cat == "images":
        dest = os.path.join(cur, "images")
    elif cat == "audio":
        dest = os.path.join(cur, "audio")
    elif cat == "fonts":
        dest = os.path.join(cur, "fonts")
    else:
        dest = os.path.join(cur, "images", cat)
    os.makedirs(dest, exist_ok=True)
    if cat in ("images", "audio", "fonts"):
        exts = _IMAGE_EXTS if cat == "images" else _AUDIO_EXTS if cat == "audio" else _FONT_EXTS
        srcs = [os.path.join(src_root, cat, asset + e) for e in exts]
        srcs = [p for p in srcs if os.path.isfile(p)]
    else:
        src_dir = os.path.join(src_root, "images", cat)
        srcs = []
        if os.path.isdir(src_dir):
            for n in sorted(os.listdir(src_dir)):
                if n.startswith(asset + "_") and os.path.splitext(n)[1].lower() in (".png", ".webp"):
                    p = os.path.join(src_dir, n)
                    if os.path.isfile(p):
                        srcs.append(p)
    if not srcs:
        raise ValueError("这个作品里没有「" + asset + "」")
    exists = []
    for p in srcs:
        target = os.path.join(dest, os.path.basename(p))
        if os.path.exists(target):
            exists.append(os.path.basename(p))
    if exists:
        return {"ok": False, "code": "ASSET_EXISTS", "message": "当前作品里已经有同名素材",
                "exists": exists}
    copied = []
    for p in srcs:
        target = os.path.join(dest, os.path.basename(p))
        shutil.copy2(p, target)
        copied.append(os.path.basename(target))
    return {"ok": True, "category": cat, "name": asset, "copied": copied}


class _EditorHost(Protocol):
    def _read_json(self) -> dict[str, Any]: ...

    def _send_json(self, status: int, payload: dict[str, Any]) -> None: ...

    def _games_dir(self) -> str | None: ...

    def _current_project_root(self) -> str: ...

    # _find_asset_file 是 editor.py 的模块级函数，不是宿主方法；这里按需 import。

    def send_response(self, code: int, message: str | None = None) -> None: ...

    def send_header(self, keyword: str, value: str) -> None: ...

    def end_headers(self) -> None: ...

    wfile: Any

    def _image_reply(self, path: str) -> None: ...


class AssetShareMixin:
    """挂回 _EditorHandler：首页封面、跨作品列表 / 复制、缩略图。"""

    def _image_reply(self: _EditorHost, path: str) -> None:
        ext = os.path.splitext(path)[1].lower()
        ctype = {".png": "image/png", ".jpg": "image/jpeg",
                 ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(ext, "image/png")
        try:
            with open(path, "rb") as f:
                blob = f.read()
        except OSError:
            self._send_json(404, {"ok": False, "message": "没有这张图"})
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(blob)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(blob)

    def _serve_thumb(self: _EditorHost, parsed=None) -> None:
        """缩略图：folder=首页作品封面；project+category+name=借素材预览。"""
        from urllib.parse import parse_qs
        q = parse_qs(parsed.query if parsed else "")
        folder = _safe_part((q.get("folder") or [""])[0])
        project = _safe_part((q.get("project") or [""])[0])
        cat = str((q.get("category") or [""])[0]).strip()
        asset = _safe_part((q.get("name") or [""])[0])
        if project:
            src = _project_dir(self._games_dir(), project)
            cand = _find(src, cat, asset) if src and asset else None
            if not cand:
                self._send_json(404, {"ok": False, "message": "没有这张图"})
                return
            self._image_reply(cand)
            return
        proj = _project_dir(self._games_dir(), folder)
        if not proj:
            self._send_json(404, {"ok": False, "message": "没有这张图"})
            return
        cand = ""
        cover = cover_name(proj)
        if cover:
            cand = _find(proj, "images", cover) or ""
        if not cand:
            auto = _auto_cover(proj)
            if auto == "icon":
                self._send_json(404, {"ok": False, "message": "没有这张图"})
                return
            elif auto:
                cand = _find(proj, "images", auto) or ""
        if not cand or not os.path.isfile(cand):
            self._send_json(404, {"ok": False, "message": "没有这张图"})
            return
        self._image_reply(cand)

    def _get_cover(self: _EditorHost, parsed=None) -> None:
        root = self._current_project_root()
        current = cover_name(root)
        self._send_json(200, {"ok": True, "cover": current, "auto": _auto_cover(root)})

    def _set_cover(self: _EditorHost, parsed=None) -> None:
        data = self._read_json()
        root = self._current_project_root()
        try:
            result = set_cover(root, str(data.get("name") or ""))
        except OSError as exc:
            self._send_json(500, {"ok": False, "message": "封面没写进去：" + str(exc)})
            return
        self._send_json(200 if result.get("ok") else 400, result)

    def _get_borrow(self: _EditorHost, parsed=None) -> None:
        games = self._games_dir()
        current = self._current_project_root()
        self._send_json(200, {"ok": True,
                              "projects": list_borrowable(games, current)})

    def _post_borrow(self: _EditorHost, parsed=None) -> None:
        data = self._read_json()
        games = self._games_dir()
        current = self._current_project_root()
        try:
            result = copy_asset(games, current, data.get("project"),
                                data.get("category"), data.get("name"))
        except ValueError as exc:
            self._send_json(400, {"ok": False, "message": str(exc)})
            return
        except OSError as exc:
            self._send_json(500, {"ok": False, "message": "复制失败：" + str(exc)})
            return
        self._send_json(200 if result.get("ok") else 409, result)
