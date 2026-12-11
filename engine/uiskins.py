"""P487 成组 UI 皮肤（模板）。

一套皮肤 = 一次把 theme / colors / dialogue / ui 四段一起换，不是单改一个颜色。
玩家在编辑器里选一套，或命令行 `py -m engine.uiskins --project 作品 --apply 名字`，
config.json 只记 `"ui_skin": 名字`，其余四段由这里展开后并入配置。

约定：
- 皮肤只是默认值，config.json 里显式写的键永远优先（expand 时用户值覆盖皮肤）。
- 套用（apply_to_file）会整段替换 theme/colors/dialogue，其余段不动，
  替换前把原文件存成 config.json.bak，反悔能捞回来。
- 名字与配色只描述观感，不写出处。
"""
from __future__ import annotations

import copy
import json
import os

# 圆角只走三档：12 / 10 / 8（0=直角，像素皮肤用），避免同一作里圆角乱飞
SKINS: dict[str, dict] = {
    # 浅色卡片：白底黑字、窄面板、无描边。复刻工程在用的这一套。
    "qingka": {
        "label": "浅色卡片",
        "hint": "白底黑字窄面板，角色台词和旁白同款；适合日常校园/恋爱向。",
        "theme": {
            "primary": "#0e639c", "primary_soft": "#3d7ea6", "accent": "#c9a227",
            "surface": "#f7f7f7", "surface_alt": "#ececec", "text": "#1a1a1a",
            "text_dim": "#6b6b6b", "border": "#d8d8d8", "danger": "#b03a48",
            "success": "#2f7d4f", "shadow": "#000000",
        },
        "colors": {
            "dialog_fg": "#1a1a1a", "dialog_fg_dim": "#6b6b6b", "text": "#1a1a1a",
            "disabled": "#9a9a9a", "highlight": "#8a6d1f",
            "selected_bg": "#e6e6e6", "selected_fg": "#111111",
            "selected_border": "#0e639c", "idle_bg": "#000000", "missing": "#dddddd",
        },
        "dialogue": {"default": {
            "height": 213, "offset_y": -21, "panel_width": 885, "bg_alpha": 255,
            "radius": 6, "border_width": 0, "panel": "#f7f7f7", "fg": "#1a1a1a",
            "name_y": 14, "name_gap": 18, "narration_y": 16, "name_chip": False,
        }},
        "ui": {"pixelated": False, "corner_radius": 8,
               "choices": {"bg": "#f7f7f7", "fg": "#1a1a1a", "radius": 6},
               "menu": {"radius": 8}, "quickbar": {"radius": 6, "alpha": 200}},
    },
    # 晨光：米白纸面、深灰字、1px 暖灰描边，比浅色卡片软一档。
    "chenguang": {
        "label": "晨光纸面",
        "hint": "米白底 + 1px 描边，字色偏暖灰；适合日常、治愈、慢节奏。",
        "theme": {
            "primary": "#0e639c", "primary_soft": "#4a86ad", "accent": "#b98a3c",
            "surface": "#fbf7f2", "surface_alt": "#f2ecE3".lower(), "text": "#2b2b2b",
            "text_dim": "#77706a", "border": "#e2d9cc", "danger": "#b0473f",
            "success": "#3a7d5c", "shadow": "#000000",
        },
        "colors": {
            "dialog_fg": "#2b2b2b", "dialog_fg_dim": "#77706a", "text": "#2b2b2b",
            "disabled": "#a8a19a", "highlight": "#8a6a2f",
            "selected_bg": "#efe7dc", "selected_fg": "#221f1c",
            "selected_border": "#0e639c", "idle_bg": "#000000", "missing": "#e6ded3",
        },
        "dialogue": {"default": {
            "height": 200, "offset_y": -24, "panel_width": 860, "bg_alpha": 250,
            "radius": 10, "border_width": 1, "panel": "#fbf7f2", "fg": "#2b2b2b",
            "name_y": 13, "name_gap": 16,
        }},
        "ui": {"pixelated": False, "corner_radius": 10,
               "choices": {"bg": "#fbf7f2", "fg": "#2b2b2b", "radius": 8},
               "menu": {"radius": 10}, "quickbar": {"radius": 8, "alpha": 190}},
    },
    # 像素：直角、硬描边、低分辨率块，配像素画风的立绘和背景。
    "xiangsu": {
        "label": "像素方块",
        "hint": "直角 + 2px 硬边 + 像素块渲染；配像素立绘/背景才不违和。",
        "theme": {
            "primary": "#5a8fd6", "primary_soft": "#33507a", "accent": "#d6b45a",
            "surface": "#14161c", "surface_alt": "#1d212a", "text": "#e9e9ec",
            "text_dim": "#8d93a0", "border": "#333a46", "danger": "#c8574f",
            "success": "#5aa06a", "shadow": "#000000",
        },
        "colors": {
            "dialog_fg": "#e9e9ec", "dialog_fg_dim": "#8d93a0", "text": "#e9e9ec",
            "disabled": "#5f6672", "highlight": "#f0d27a",
            "selected_bg": "#243040", "selected_fg": "#f2f2f5",
            "selected_border": "#5a8fd6", "idle_bg": "#0b0d11", "missing": "#2a2f39",
        },
        "dialogue": {"default": {
            "height": 176, "offset_y": -16, "panel_width": 0, "bg_alpha": 225,
            "radius": 0, "border_width": 2, "panel": "", "fg": "",
            "name_y": 10, "name_gap": 10,
        }},
        "ui": {"pixelated": True, "pixel_scale": 4, "corner_radius": 0,
               "choices": {"bg": "#14161c", "fg": "#e9e9ec", "radius": 0},
               "menu": {"radius": 0}, "quickbar": {"radius": 0, "alpha": 230}},
    },
    # 暗蓝：深底浅字、蓝作强调、12 圆角，适合夜戏、悬疑、科幻。
    "anlan": {
        "label": "暗蓝夜场",
        "hint": "深底浅字，蓝只做强调；适合夜戏、悬疑、科幻。",
        "theme": {
            "primary": "#0e639c", "primary_soft": "#2b4c66", "accent": "#7fb2d6",
            "surface": "#0f1520", "surface_alt": "#16202e", "text": "#dbe6f5",
            "text_dim": "#8d9cb3", "border": "#24405c", "danger": "#c26a6a",
            "success": "#5a9b7a", "shadow": "#000000",
        },
        "colors": {
            "dialog_fg": "#dbe6f5", "dialog_fg_dim": "#8d9cb3", "text": "#dbe6f5",
            "disabled": "#5c6a7e", "highlight": "#a9cbe8",
            "selected_bg": "#1b2a3d", "selected_fg": "#eaf2fb",
            "selected_border": "#0e639c", "idle_bg": "#080b11", "missing": "#1a2431",
        },
        "dialogue": {"default": {
            "height": 190, "offset_y": -20, "panel_width": 900, "bg_alpha": 235,
            "radius": 12, "border_width": 1, "panel": "#101720", "fg": "#dbe6f5",
            "name_y": 12, "name_gap": 14,
        }},
        "ui": {"pixelated": False, "corner_radius": 12,
               "choices": {"bg": "#16202e", "fg": "#dbe6f5", "radius": 10},
               "menu": {"radius": 12}, "quickbar": {"radius": 10, "alpha": 200}},
    },
}

DEFAULT_SKIN = ""


def names() -> list[str]:
    return list(SKINS)


def get(name: str) -> dict:
    """取一套皮肤的补丁（深拷贝，调用方随便改）。未知名字返回空补丁，不抛。"""
    patch = SKINS.get(str(name or "").strip())
    return copy.deepcopy(patch) if patch else {}


def label_of(name: str) -> str:
    patch = SKINS.get(str(name or "").strip()) or {}
    return str(patch.get("label") or "")


def catalog() -> list[dict]:
    """给编辑器用的清单：名字 / 中文名 / 一句说明 / 这套会改哪几段。"""
    out = []
    for key, patch in SKINS.items():
        sections = [s for s in ("theme", "colors", "dialogue", "ui") if patch.get(s)]
        out.append({"name": key, "label": patch.get("label", key),
                    "hint": patch.get("hint", ""), "sections": sections})
    return out


def _merge(base: dict, over: dict) -> dict:
    """深合并，over 优先（list 直接替换，不做元素级拼接）。"""
    out = dict(base)
    for key, val in (over or {}).items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], val)
        else:
            out[key] = copy.deepcopy(val)
    return out


def _hex_to_rgb(val):
    """皮肤源码里用 #rrggbb 写颜色（好读好改），进配置前转成引擎认的 [r,g,b]。"""
    if not isinstance(val, str):
        return val
    text = val.strip()
    if len(text) != 7 or not text.startswith("#"):
        return val
    try:
        return [int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16)]
    except ValueError:
        return val


def _normalize(cfg: dict) -> dict:
    """只动 theme / colors 两段：这两段引擎收 [r,g,b]，字符串会静默回落默认色。"""
    for section in ("theme", "colors"):
        node = cfg.get(section)
        if not isinstance(node, dict):
            continue
        cfg[section] = {k: _hex_to_rgb(v) for k, v in node.items()}
    return cfg


def expand(raw: dict) -> dict:
    """把 config.json 里的 ui_skin 展开成具体配置段；没写 ui_skin 就原样返回。

    皮肤是兜底，config.json 里显式写过的键仍然优先——这样玩家选完皮肤还能手改单点。
    """
    cfg = dict(raw or {})
    name = cfg.get("ui_skin")
    if not isinstance(name, str) or not name.strip():
        return cfg
    patch = get(name)
    if not patch:
        return cfg
    patch.pop("label", None)
    patch.pop("hint", None)
    return _normalize(_merge(patch, cfg))


def apply_to_file(project_root: str, name: str) -> dict:
    """把一套皮肤写进 <project_root>/config.json，返回写进去的内容。

    改的是 theme / colors / dialogue 三段（整段换成皮肤的值，避免旧值把皮肤盖住），
    其余键（窗口标题、素材登记、小游戏…）原样保留。改之前存 config.json.bak。
    """
    path = os.path.join(str(project_root), "config.json")
    data: dict = {}
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, ValueError):
            data = {}
        try:
            with open(path, "rb") as src, open(path + ".bak", "wb") as dst:
                dst.write(src.read())
        except OSError:
            pass
    data["ui_skin"] = str(name).strip()
    for section in ("theme", "colors", "dialogue"):
        data.pop(section, None)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return data


def _main(argv=None) -> int:
    import argparse
    import sys

    ap = argparse.ArgumentParser(prog="engine.uiskins", description="成组 UI 皮肤：列出 / 套用")
    ap.add_argument("--project", help="作品目录（含 config.json）")
    ap.add_argument("--apply", help="套用哪套皮肤（先 --list 看名字）")
    ap.add_argument("--list", action="store_true", help="列出全部皮肤")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if args.list or not args.apply:
        for item in catalog():
            print(f"{item['name']:<10} {item['label']:<8} {item['hint']}")
        return 0
    if not args.project:
        print("错误：套用皮肤要同时给 --project", file=sys.stderr)
        return 2
    if args.apply not in SKINS:
        print(f"错误：没有这套皮肤 {args.apply}（可选项：{', '.join(names())}）", file=sys.stderr)
        return 2
    apply_to_file(args.project, args.apply)
    print(f"已套用：{label_of(args.apply)}（{args.apply}）→ {args.project}\\config.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())