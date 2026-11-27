# -*- coding: utf-8 -*-
"""P290 桌面工程复制 / 改名（磁盘层纯函数，不含 HTTP）。

与手机端 ``dupOne`` / ``renameProject`` 同一套命名规则：复用
``engine/naming.py`` 的 ``safe_name`` / ``unique_name``，本模块不另写一套
洗名或后缀。

- 复制：``games/<源>/`` 整目录拷到 ``games/<唯一名>/``，config / settings /
  pack 三份配置里的作品名同步改成新名；中途失败清理半成品目录。
- 改名：目录重命名 + 三份配置名字同步；撞名默认硬报错（不自动加后缀），
  显式 ``confirm=True`` 才按 ``_2`` / ``_3`` 递增；报错 / 取消时源目录保持原样。
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from . import naming


class ProjectOpError(ValueError):
    """复制 / 改名业务错误：中文提示，供 API 统一回 400。"""


# 配置文件里跟随工程名的字段：文件名 → 键名（与 newgame._write_project_meta 同口径）
_NAME_FIELDS = {
    "config.json": "window_title",
    "settings.json": "title",
    "pack_config.json": "game_name",
}


def _resolve(games_dir: str, folder: str) -> Path:
    """校验 folder 是 games_dir 的直接子目录；挡 ``../``、绝对路径、分隔符绕路。"""
    folder = str(folder or "").strip()
    if not folder or folder in (".", "..") or "/" in folder or "\\" in folder:
        raise ProjectOpError("工程名不合法")
    base = os.path.realpath(games_dir)
    target = os.path.realpath(os.path.join(base, folder))
    if os.path.dirname(target) != base:
        raise ProjectOpError("工程名不合法")
    return Path(target)


def list_folders(games_dir: str) -> list[str]:
    """games_dir 下已有工程目录名（判重集合用）。"""
    base = Path(games_dir)
    if not base.is_dir():
        return []
    return [p.name for p in base.iterdir() if p.is_dir()]


def _rewrite_name(root: Path, new_name: str) -> None:
    """把三份配置里的作品名同步成 new_name；文件缺失跳过，JSON 坏了报错。"""
    for fname, key in _NAME_FIELDS.items():
        f = root / fname
        if not f.is_file():
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProjectOpError(f"{fname} 不是合法 JSON：{exc}") from exc
        if isinstance(data, dict) and key in data:
            data[key] = new_name
            f.write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )


def _require_project(src: Path) -> None:
    if not src.is_dir():
        raise ProjectOpError(f"没有这个工程：{src.name}")
    if not (src / "script.gal").is_file():
        raise ProjectOpError(f"没有这个工程：{src.name}")


def duplicate_project(games_dir: str, folder: str) -> dict:
    """复制 ``games/<folder>/`` 整目录；副本基名 ``原名_副本``，撞名走 ``_2`` 顺延。"""
    base = Path(games_dir)
    if not base.is_dir():
        raise ProjectOpError("还没有打开工程")
    src = _resolve(str(base), folder)
    _require_project(src)
    taken = list_folders(str(base))
    new_name = naming.unique_name(naming.safe_name(src.name) + "_副本", taken)
    dest = base / new_name
    if dest.exists():
        raise ProjectOpError(f"「{new_name}」已存在，换个名字吧")
    try:
        shutil.copytree(src, dest)
    except OSError as exc:
        shutil.rmtree(dest, ignore_errors=True)
        raise ProjectOpError(f"复制失败：{exc}") from exc
    try:
        _rewrite_name(dest, new_name)
    except ProjectOpError:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    return {"folder": new_name, "name": new_name}


def rename_project(games_dir: str, folder: str, new_name: str,
                   confirm: bool = False) -> dict:
    """目录改名 + 配置同步。撞名：``confirm=False`` 硬报错；``confirm=True`` 才递增后缀。

    ``unchanged``：洗名后和原名相同，磁盘不动，原样返回。
    """
    base = Path(games_dir)
    if not base.is_dir():
        raise ProjectOpError("还没有打开工程")
    src = _resolve(str(base), folder)
    _require_project(src)
    washed = naming.safe_name(new_name)
    if naming.safe_name(src.name) == washed:
        return {"folder": src.name, "name": src.name, "unchanged": True}
    taken = [p for p in list_folders(str(base)) if p != src.name]
    taken_keys = {naming.safe_name(t).lower() for t in taken}
    target_name = washed
    if washed.lower() in taken_keys:
        if not confirm:
            raise ProjectOpError("已经有同名作品了")
        target_name = naming.unique_name(washed, taken)
    dest = base / target_name
    if dest.exists():
        raise ProjectOpError(f"「{target_name}」已存在，换个名字吧")
    try:
        os.rename(src, dest)
    except OSError as exc:
        raise ProjectOpError(f"改名失败：{exc}") from exc
    try:
        _rewrite_name(dest, target_name)
    except ProjectOpError:
        # 配置写不进去：退回旧目录，不留半成品
        os.rename(dest, src)
        raise
    return {"folder": target_name, "name": target_name}
