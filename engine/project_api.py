# -*- coding: utf-8 -*-
"""P290：桌面端工程操作处理体（复制 / 改名 / 选目录）。

从 engine/editor.py 抬出来，只为让那个已经 3000 行的大文件不再涨；
逻辑与规则没动：命名统一走 engine/naming.py，磁盘操作走 engine/project_ops.py。
以 mixin 形式挂回 _EditorHandler，路由仍在 editor.py 的 _ROUTES 注册表里。
"""
from __future__ import annotations

import os
from typing import Any, Protocol

from . import naming
from . import project_ops


class _EditorHost(Protocol):
    """宿主（_EditorHandler）必须提供的三个能力，只用于类型检查。"""

    def _read_json(self) -> dict[str, Any]: ...

    def _games_dir(self) -> str | None: ...

    def _send_json(self, status: int, payload: dict[str, Any]) -> None: ...


class ProjectApiMixin:
    # ---- P290：桌面工程复制 / 改名（规则收口 engine/naming.py，磁盘操作 project_ops）----
    # 宿主签名用 Protocol 声明，避免 mixin 自己再写一遍 IO（写重了会和宿主的不一致）

    def _duplicate_project(self: _EditorHost, parsed=None) -> None:
        """复制 games/<folder>/ 整目录到唯一名工程；副本名走共享 `_2` 后缀规则。"""
        data = self._read_json()
        games = self._games_dir()
        if not games:
            self._send_json(400, {"ok": False, "message": "还没有打开工程"})
            return
        try:
            result = project_ops.duplicate_project(games, str(data.get("folder") or ""))
        except project_ops.ProjectOpError as exc:
            self._send_json(400, {"ok": False, "message": str(exc)})
            return
        self._send_json(200, {"ok": True, **result})

    def _rename_project(self: _EditorHost, parsed=None) -> None:
        """工程改名（目录 + 配置同步）。撞名默认硬报错；confirm=true 才递增后缀。"""
        data = self._read_json()
        folder = str(data.get("folder") or "").strip()
        games = self._games_dir()
        if not games:
            self._send_json(400, {"ok": False, "message": "还没有打开工程"})
            return
        try:
            result = project_ops.rename_project(
                games, folder, str(data.get("name") or ""),
                bool(data.get("confirm") or False))
        except project_ops.ProjectOpError as exc:
            # 撞名时把后端按共享规则算出的候选名带给前端，供「存为 原名_2」二次确认
            taken = [p for p in project_ops.list_folders(games) if p != folder]
            suggest = naming.unique_name(naming.safe_name(data.get("name") or ""), taken)
            self._send_json(400, {"ok": False, "message": str(exc), "suggest": suggest})
            return
        # 改名成功后前端整页重载（与切工程同口径），内存态不在此回写
        self._send_json(200, {"ok": True, **result})

    def _browse(self: _EditorHost, parsed=None) -> None:
        """弹出系统目录选择器，返回用户所选文件夹绝对路径。

        用于「新建游戏」时选择保存位置。服务端进程弹对话框（pywebview/浏览器均可）。
        无桌面会话或用户取消时返回空 path，前端降级为手动输入。
        """
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            sel = filedialog.askdirectory(title="选择游戏保存位置")
            root.destroy()
        except Exception as e:
            self._send_json(200, {"ok": False, "path": "",
                                  "message": f"无法弹出目录选择器：{e}"})
            return
        if not sel:
            self._send_json(200, {"ok": True, "path": "", "message": "已取消选择"})
            return
        self._send_json(200, {"ok": True, "path": os.path.realpath(sel)})
