# -*- coding: utf-8 -*-
"""P351：工程生命周期与桌面工程操作处理体（工作台 / 切换 / 新建 / 方向 / 体积）。

P290 的复制 / 改名 / 选目录也留在这里；全部以 mixin 挂回 _EditorHandler。

从 engine/editor.py 抬出来，只为让那个已经 3000 行的大文件不再涨；
逻辑与规则没动：命名统一走 engine/naming.py，磁盘操作走 engine/project_ops.py。
以 mixin 形式挂回 _EditorHandler，路由仍在 editor.py 的 _ROUTES 注册表里。
"""
from __future__ import annotations

import os
from typing import Any, Protocol
from urllib.parse import parse_qs

from . import naming, project_ops, script_stats
from .asset_refs import used_asset_names as _used_asset_names
from .asset_share import cover_name
from .editor_project import _project_orientation, _load_project_config, _write_project_config
from .newgame import create_game


class _EditorHost(Protocol):
    """宿主（_EditorHandler）必须提供的三个能力，只用于类型检查。"""

    def _read_json(self) -> dict[str, Any]: ...

    def _games_dir(self) -> str | None: ...

    def _current_project_root(self) -> str: ...

    def _app_root(self) -> str | None: ...

    app: Any

    _ORIENTATIONS: tuple[str, ...]

    def _send_json(self, status: int, payload: dict[str, Any]) -> None: ...


class ProjectApiMixin:
    # P67：游戏画面方向（不是编辑器自己的方向）—— 导出/预览时按它提示玩家
    _ORIENTATIONS = ("any", "portrait", "landscape")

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

    def _new_game(self: _EditorHost, parsed=None) -> None:
        """新建游戏：POST JSON {name, base_dir?} → base_dir/<name>/ 骨架，并切换当前项目打开它。

        base_dir 缺省时自动推断（当前项目在 games/ 下则建为同级兄弟，否则建 games/）。
        """
        data = self._read_json()
        name = data.get("name", "")
        base_dir = (data.get("base_dir") or "").strip()
        # 基准目录：优先用前端传入的 base_dir；否则自动推断
        if base_dir and os.path.isdir(base_dir):
            base = base_dir
        else:
            proj = os.path.realpath(self.app.project_root)
            parent = os.path.dirname(proj)
            base = parent if os.path.basename(parent) == "games" \
                else os.path.join(proj, "games")
        # P46：主题/对齐选项（缺省 black/left，非法值由 create_game 报中文错误）
        theme = str(data.get("theme") or "black")
        align = str(data.get("align") or "left")
        try:
            # 编辑器里的「新建游戏」= 极简空包：一行可改可删的旁白（@ hello world!），
            # 不预置任何素材；要成品观感可改用 standard 模板。
            root = create_game(name, base, template="hello",
                               theme=theme, align=align)
        except ValueError as e:
            self._send_json(400, {"ok": False, "message": str(e)})
            return
        except OSError as e:
            self._send_json(500, {"ok": False, "message": f"生成游戏失败：{e}"})
            return
        # 自动打开新游戏：切换项目根与默认剧本（素材栏/预览随之指向新目录）
        self.app.project_root = os.path.realpath(str(root))
        self.app.script_path = os.path.join(self.app.project_root, "script.gal")
        self.app.data_root = self.app.project_root
        self._send_json(200, {"ok": True, "path": self.app.project_root,
                              "message": f"已创建游戏「{name}」并打开"})

    def _games_dir(self: _EditorHost) -> str | None:
        """工程所在的 games 目录：当前工程本身在 games/ 下时取它的父目录，否则取 <工程>/games。"""
        root = self._app_root()
        if not root:
            return None
        proj = os.path.realpath(root)
        parent = os.path.dirname(proj)
        return parent if os.path.basename(parent) == "games" else os.path.join(proj, "games")

    def _home(self: _EditorHost, parsed=None) -> None:
        """工作台卡片数据：每个工程的名字 / 句数 / 字数 / 指令数 / 素材数 / 修改时间。

        says/chars 与编辑器同口径（script_stats），ins 保留给切换弹窗的“指令”。
        """
        games = self._games_dir()
        # 当前工程按剧本所在目录算（`--script` 启动时 project_root 还是仓库根）
        cur = os.path.basename(self._current_project_root())
        rows = []
        if games and os.path.isdir(games):
            for child in sorted(os.listdir(games)):
                d = os.path.join(games, child)
                script = os.path.join(d, "script.gal")
                if not os.path.isdir(d) or not os.path.isfile(script):
                    continue
                try:
                    with open(script, encoding="utf-8", errors="replace") as f:
                        text = f.read()
                except OSError:
                    text = ""
                ins = sum(1 for ln in text.splitlines() if (s := ln.strip()).startswith("@") and not s.startswith("@label"))  # P219：@label 是分幕用的，不算一句
                st = script_stats.stats(text)
                says, chars = st["says"], st["chars"]
                # P307：素材按「这个剧本引用了几个」算，不按文件夹里有几个文件
                assets = len(_used_asset_names(text))
                rows.append({
                    "folder": child,
                    "name": child,
                    "ins": ins, "says": says, "chars": chars,
                    "assets": assets,
                    "cover": cover_name(d),   # P311：换作品弹窗要看到封面，不再只是一行名字
                    "mtime": os.path.getmtime(script),
                    "current": child == cur,
                })
        rows.sort(key=lambda r: (-r["mtime"], r["folder"]))
        self._send_json(200, {"ok": True, "current": cur, "games_dir": games or "",
                              "orientation": _project_orientation(self._current_project_root()),
                              "projects": rows})

    def _current_project_root(self: _EditorHost) -> str:
        """当前工程的根目录 = 剧本所在目录。

        不能用 `app.project_root`：`--script` 启动时它仍是启动时的当前目录，
        会把配置写到仓库根而不是 games/<工程>。
        """
        try:
            return os.path.dirname(os.path.realpath(self.app.script_path))
        except (AttributeError, TypeError):
            return self.app.project_root

    def _get_orientation(self: _EditorHost, parsed=None) -> None:
        self._send_json(200, {"ok": True,
                              "orientation": _project_orientation(self._current_project_root())})

    def _set_orientation(self: _EditorHost, parsed=None) -> None:
        """POST {orientation} → 写进工程 config.json 的顶层 orientation。"""
        data = self._read_json()
        value = str(data.get("orientation") or "").strip().lower()
        if value not in self._ORIENTATIONS:
            self._send_json(400, {"ok": False, "message": "只支持 any / portrait / landscape"})
            return
        root = self._current_project_root()
        cfg = _load_project_config(root)
        if not isinstance(cfg, dict):
            cfg = {}
        cfg["orientation"] = value
        try:
            _write_project_config(root, cfg)
        except OSError as exc:
            self._send_json(500, {"ok": False, "message": f"写配置失败：{exc}"})
            return
        self._send_json(200, {"ok": True, "orientation": value})

    def _serve_asset_scan(self: _EditorHost, parsed=None) -> None:
        """作品体积体检：素材总大小、能不能单文件发。

        P178：作品要能长大。现在导出是"素材全 base64 内联进单个 HTML"，
        小作品没问题，语音和高清 CG 一进来就会在某个体积上崩掉。
        先把"多大、还能不能这么发"算清楚，让导出流程按档位说话。
        只认 games/ 的直接子目录，路径不合法一律拒绝。
        """
        q = parse_qs(parsed.query if parsed else "")
        folder = str((q.get("folder") or [""])[0]).strip()
        games = self._games_dir()
        if not folder or "/" in folder or "\\" in folder or folder in (".", ".."):
            self._send_json(400, {"ok": False, "message": "folder 不对"})
            return
        base = os.path.realpath(games or "")
        proj = os.path.realpath(os.path.join(base, folder))
        if os.path.dirname(proj) != base or not os.path.isdir(proj):
            self._send_json(404, {"ok": False, "message": "没有这个作品"})
            return
        from .asset_scan import scan as _scan_assets
        body = dict(ok=True, **_scan_assets(proj))
        self._send_json(200, body)

    def _switch_project(self: _EditorHost, parsed=None) -> None:
        """切换工程：POST {folder}。工作台卡片点进去 → 当前项目改指到 games/<folder>。"""
        data = self._read_json()
        folder = str(data.get("folder") or "").strip()
        games = self._games_dir()
        if not games:
            self._send_json(400, {"ok": False, "message": "还没有打开工程"})
            return
        base = os.path.realpath(games)
        target = os.path.realpath(os.path.join(base, folder))
        # 只允许 games/ 的直接子目录名：挡住 ../、绝对路径、以及「甲/../乙」这类绕路写法
        if not folder or folder in (".", "..") or "/" in folder or "\\" in folder:
            self._send_json(400, {"ok": False, "message": "工程名不合法"})
            return
        if os.path.dirname(target) != base:
            self._send_json(400, {"ok": False, "message": "工程名不合法"})
            return
        if not os.path.isfile(os.path.join(target, "script.gal")):
            self._send_json(404, {"ok": False, "message": f"没有这个工程：{folder}"})
            return
        self.app.project_root = target
        self.app.script_path = os.path.join(target, "script.gal")
        self.app.data_root = target
        self._send_json(200, {"ok": True, "folder": folder, "message": f"已打开「{folder}」"})
