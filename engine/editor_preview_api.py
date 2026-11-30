"""P351：剧本检查、预览渲染、补全与卡片转文本（从 editor.py 按路由拆出）。

路由仍登记在 editor.py 的 `_ROUTES`；这里只提供 `_check` / `_preview` /
`_complete` / `_render` 四个处理体与补全候选辅助。
"""
from __future__ import annotations

import os
import re
import tempfile
from typing import Any, Protocol
from urllib.parse import parse_qs

from .editor_asset_api import _scan_assets
from .editor_preview import (
    _PreviewCancelled,
    _completions,
    _preview_cache_get,
    _preview_cache_key,
    _preview_cache_put,
    _preview_is_stale,
    _preview_lock,
    _preview_note_seq,
    _preview_png,
)
from .editor_project import (
    _cleanup_stale_tmp,
    _parse_rel,
    _preview_canvas_size,
    _project_orientation,
    _rel_edit_dir,
    _remove_quiet,
)
from .parser import GalSyntaxError, dump_text, parse_text


class _PreviewHost(Protocol):
    app: Any

    def _read_json(self) -> dict[str, Any]: ...

    def _send_json(self, status: int, payload: dict[str, Any]) -> None: ...

    def _send_png(self, png: bytes) -> None: ...

    def _send_no_content(self) -> None: ...

    def _current_project_root(self) -> str: ...


# 行首指令 → 补全联动的素材类别
_ASSET_COMPLETE = [
    (re.compile(r"^@bg\s"), "images"),
    (re.compile(r"^@video\s"), "videos"),
    (re.compile(r"^@music\s"), "audio"),
    (re.compile(r"^@sfx\s"), "audio"),
    (re.compile(r"^@voice\s"), "audio"),
    (re.compile(r"^@fg\s"), "images"),
    (re.compile(r"^@cg\s"), "images"),
]
_SHOW_EXPR = re.compile(r"^@show\s+(\S+)\s")


def _asset_completions(line: str, assets: dict) -> list:
    """按行首指令给出素材候选；@show 在表情位给出「角色_」前缀的表情后缀。"""
    for pat, cat in _ASSET_COMPLETE:
        if pat.search(line):
            return list(assets.get(cat, []))
    m = _SHOW_EXPR.search(line)
    if m:
        prefix = m.group(1) + "_"
        return [n[len(prefix):] for n in assets.get("images", []) if n.startswith(prefix)]
    return []


def _tail_token(line: str) -> str:
    """正在输入的素材名片段；行尾空白或刚写完指令名时为空串。"""
    if not line or line[-1] in " \t":
        return ""
    parts = line.split()
    return parts[-1] if len(parts) > 1 else ""


class PreviewApiMixin:
    def _check(self: _PreviewHost, parsed=None) -> None:
        data = self._read_json()
        text = data.get("text", "")
        rel = data.get("path")
        # 新一轮检查开始即视为旧预览过期，服务端可在帧间放弃旧渲染
        _preview_note_seq(data.get("client"), data.get("seq"))
        try:
            if rel:
                # 多文件工程：以正在编辑的文件目录为 @include 基准
                instrs = _parse_rel(text, self.app.project_root, rel)
            else:
                instrs = parse_text(text)
        except ValueError as e:
            self._send_json(400, {"ok": False, "message": str(e)})
            return
        except GalSyntaxError as e:
            # A1：新字段 summary/detail/hint + 旧字段 message/file/line
            self._send_json(200, {"ok": False, **e.to_dict()})
            return
        self._send_json(200, {"ok": True, "count": len(instrs),
                              "instructions": instrs})

    def _preview(self: _PreviewHost, parsed=None) -> None:
        data = self._read_json()
        text = data.get("text", "")
        frames = data.get("frames", 30)
        rel = data.get("path")
        client = data.get("client")
        seq = data.get("seq")
        # 同一标签页新序号一到，旧预览即为过期；渲染循环每帧检查一次
        _preview_note_seq(client, seq)
        stale = lambda: _preview_is_stale(client, seq)
        # 预览画布跟着工程方向走：竖屏工程（手机优先）不能拿 1280×720 去缩放，
        # 那会把画面压扁，还会让人以为背景没渲染
        proj_root = self._current_project_root()
        portrait = data.get("portrait")
        orient = _project_orientation(proj_root)
        if orient == "portrait":
            portrait = True
        elif orient == "landscape":
            portrait = False
        size = _preview_canvas_size(proj_root, bool(portrait))
        try:
            # 临时剧本写在正在编辑的文件目录内，使 @include 基准正确
            base_dir = _rel_edit_dir(self.app.project_root, rel) if rel \
                else self.app.project_root
        except ValueError as e:
            self._send_json(400, {"ok": False, "message": str(e)})
            return
        # 素材根必须是剧本所在目录：工程根可能是一整个仓库（--script games/xxx/script.gal），
        # 拿仓库根当素材根会去找 repo/images/bg_夜站，预览直接黑屏。
        cache_key = _preview_cache_key(text, base_dir, base_dir, frames, size)
        cached = _preview_cache_get(cache_key)
        if cached is not None:
            self._send_png(cached)
            return
        # 排队前再判一次：已被更新输入取代的请求不再解析/写临时文件
        if stale():
            self._send_no_content()
            return
        try:
            if rel:
                _parse_rel(text, self.app.project_root, rel)
            else:
                parse_text(text)  # 先语法检查，解析失败直接 422
        except GalSyntaxError as e:
            self._send_json(422, {"ok": False, **e.to_dict()})
            return
        _cleanup_stale_tmp(base_dir, min_age=0.2)
        fd, tmp_path = tempfile.mkstemp(suffix=".gal", dir=base_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            try:
                acquired = False
                try:
                    # 等待渲染锁时持续轮询取消标记：已被新输入取代的请求不必排到队头
                    while True:
                        if _preview_lock.acquire(timeout=0.05):
                            acquired = True
                            break
                        if stale():
                            self._send_no_content()
                            return
                    # 排队期间用户已继续编辑：不再白跑这次渲染
                    if stale():
                        self._send_no_content()
                        return
                    png = _preview_png(tmp_path, base_dir, frames,
                                       cancel=stale, size=size)
                finally:
                    if acquired:
                        _preview_lock.release()
            except _PreviewCancelled:
                self._send_no_content()
                return
            except Exception as e:
                self._send_json(500, {"ok": False, "message": f"预览渲染失败：{e}"})
                return
        finally:
            _remove_quiet(tmp_path)
        _preview_cache_put(cache_key, png)
        self._send_png(png)

    def _complete(self: _PreviewHost, parsed=None) -> None:
        if parsed is not None and parsed.query:  # GET /api/complete?line=...&text=...
            q = parse_qs(parsed.query)
            line = (q.get("line") or [""])[0]
            full_text = (q.get("text") or [""])[0]
        else:
            data = self._read_json()
            line = data.get("line", "")
            full_text = data.get("text", "")
        items = _completions(line, full_text)
        # 素材候选按行首指令并入（@bg→images / @voice→audio / @show→表情后缀）
        try:
            assets = _scan_assets(self.app.data_root)
        except OSError:
            assets = {}
        token = _tail_token(line)
        for name in _asset_completions(line, assets):
            if token and not name.lower().startswith(token.lower()):
                continue
            if name not in items:
                items.append(name)
        self._send_json(200, {"items": items})

    def _render(self: _PreviewHost, parsed=None) -> None:
        """卡片视图 → .gal 文本。序列化只在后端一份（复用 parser.dump_text）。"""
        data = self._read_json()
        instructions = data.get("instructions")
        if not isinstance(instructions, list):
            self._send_json(200, {"ok": False, "message": "instructions 必须是数组"})
            return
        cleaned = []
        for i, ins in enumerate(instructions, 1):
            if not isinstance(ins, dict):
                self._send_json(200, {"ok": False,
                                      "message": f"第 {i} 条指令不是对象，无法生成文本"})
                return
            if not ins.get("op"):
                self._send_json(200, {"ok": False,
                                      "message": f"第 {i} 条指令缺少类型（op）"})
                return
            # 剔除运行时/解析期字段，只保留序列化需要的键（line/file/_body_id 不进文本）
            cleaned.append({k: v for k, v in ins.items()
                            if k not in ("line", "file", "_body_id")})
        try:
            text = dump_text(cleaned) if cleaned else ""
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            self._send_json(200, {"ok": False, "message": f"生成剧本失败：{e}"})
            return
        self._send_json(200, {"ok": True, "text": text})
