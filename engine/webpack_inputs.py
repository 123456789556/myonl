"""P466 网页打包的输入选择与素材解析（从 webpack.py 拆出来的）。

打包器要先把「玩什么、要哪些图」弄清楚，才能谈输出：
主剧本怎么选（config.script → script.gal → 剧本/ 里的合集入口）、
按 IR 收集图片名、分层立绘在打包时拼成平铺图、没转换完的 Nova 代码自检。
这些都与「生成 index.html / pack.json」无关，独立成模块。

webpack.py 通过 `from .webpack_inputs import ...` 引入，对外名字不变。
"""
from __future__ import annotations

import json
import os
import re


def _pick_script(root: str, override: str = "") -> str:
    """找主剧本。

    P466：原来只有一条规则——先 root/script.gal，再取根目录名字最小的 .gal。
    复刻工程把真剧本放在 `剧本/` 里，根目录还留着一份转换中途的 script.gal，
    导出就静默挑走那份旧稿，手机上玩的是半成品（还带没转换完的 Nova 代码）。
    现在按可靠度排：

    1. 调用方显式给的 `override`（命令行 --script，用来单独导一段 demo）；
    2. config.json 的 `script`（相对路径，作者说了算）；
    3. root/script.gal；
    4. `剧本/*.gal`：只有一份就用它；多份时优先带 @include 的那份（合集入口），
       仍分不出就报错并列出候选——宁可停下，也不替作者猜。
    """
    named = str(override or "").strip()
    if named:
        path = named if os.path.isabs(named) else os.path.join(root, named)
        if not os.path.isfile(path):
            raise FileNotFoundError(f"--script 指向的剧本不存在：{named}")
        return path

    cfg = _load_config(root)
    named = str(cfg.get("script") or "").strip()
    if named:
        path = named if os.path.isabs(named) else os.path.join(root, named)
        if os.path.isfile(path):
            return path
        raise FileNotFoundError(
            f"config.json 里的 script 指向 {named}，但工程里没有这个文件")

    direct = os.path.join(root, "script.gal")
    if os.path.isfile(direct):
        return direct

    sub = os.path.join(root, "剧本")
    if os.path.isdir(sub):
        cands = sorted(f for f in os.listdir(sub) if f.endswith(".gal"))
        if len(cands) == 1:
            return os.path.join(sub, cands[0])
        if len(cands) > 1:
            inc = []
            for f in cands:
                try:
                    with open(os.path.join(sub, f), encoding="utf-8") as fh:
                        if "@include" in fh.read():
                            inc.append(f)
                except OSError:
                    continue
            if len(inc) == 1:
                return os.path.join(sub, inc[0])
            raise FileNotFoundError(
                "剧本/ 里有多份 .gal，分不出主剧本：" + "、".join(cands)
                + "。在 config.json 写 \"script\": \"剧本/文件名.gal\" 指定入口。")

    cands = sorted(f for f in os.listdir(root) if f.endswith(".gal"))
    if not cands:
        raise FileNotFoundError(f"{root} 里没有剧本（需要 script.gal 或 *.gal）")
    return os.path.join(root, cands[0])


def _load_config(root: str) -> dict:
    path = os.path.join(root, "config.json")
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _collect_image_names(ins: list, cfg: dict) -> list[str]:
    """从 IR + 配置里收集要用到的图片名（去重，保持出现顺序）。"""
    names: list[str] = []

    def add(n):
        n = str(n or "").strip()
        if n and n not in names:
            names.append(n)

    for item in ins:
        _walk(item, add)
    for group in ("default", "nvl"):
        dlg = (cfg.get("dialogue") or {}).get(group) or {}
        add(dlg.get("panel_image"))
        add(dlg.get("panel_texture"))
    return names


def _walk(node, add) -> None:
    if isinstance(node, dict):
        op = node.get("op")
        if op == "bg":
            add(node.get("image"))
        elif op == "cg":
            # P63：CG 是全屏大图，之前根本没收集，导到手机端就是一张空白
            add(node.get("name"))
        elif op == "show":
            char = str(node.get("char") or "")
            expr = str(node.get("expr") or "")
            add(f"{char}_{expr}" if char and expr else char)
        elif op == "ui":
            # P480：@ui 的 UI 贴图（原作 ui_img 层），@ui 无 不是素材名
            nm = str(node.get("name") or "")
            if not node.get("reset") and nm not in ("无", "none"):
                add(nm)
        elif op == "fg":
            # P73：前景贴图（雨雪/光效/蒙版），手机端已能画，图片必须一起带走
            # @fg 无 是「清掉前景」，不是素材名，别当缺失报给作者
            nm = str(node.get("name") or "")
            if not node.get("reset") and nm not in ("无", "none"):
                add(nm)
        for key in ("body", "else", "options", "ins"):
            val = node.get(key)
            if isinstance(val, list):
                for child in val:
                    _walk(child, add)
            elif isinstance(val, dict):
                _walk(val, add)
    elif isinstance(node, list):
        for child in node:
            _walk(child, add)


def _collect_show_specs(ins) -> dict:
    """把 @show 的 (角色, 表情, 分层表) 记下来，键是打包用的图片名 `角色_表情`。

    桌面渲染器认 `images/layers/角色/部位_素材.png` 运行时合成；网页端只有一张
    平铺图可用，所以打包时要替它把层拼好（见 _sprite_source）。
    """
    specs: dict[str, tuple] = {}

    def walk(node):
        if isinstance(node, list):
            for n in node:
                walk(n)
            return
        if not isinstance(node, dict):
            return
        if node.get("op") == "show":
            char = str(node.get("char") or "")
            expr = str(node.get("expr") or "")
            if char and expr:
                layers = node.get("layers")
                specs[f"{char}_{expr}"] = (char, expr,
                                           layers if isinstance(layers, dict) else {})
        for v in node.values():
            if isinstance(v, (list, dict)):
                walk(v)

    walk(ins)
    return specs


_LAYER_ORDER = ("身体", "皮肤", "表情")


def _sprite_source(root: str, name: str, spec, out_dir: str):
    """找不到平铺 `images/角色_表情.png` 时，用分层素材现拼一张给网页端。

    返回写好的文件路径，拼不出来返回 None。只处理单层/多层两种情况：
    层文件先找 `部位_素材`，再回退 `部位_默认`，一层都没有就放弃。
    """
    if not spec:
        return None
    char, expr, layers = spec
    if not layers:
        layers = {"身体": expr}
    parts = []
    order = list(_LAYER_ORDER) + [p for p in layers if p not in _LAYER_ORDER]
    for part in order:
        if part not in layers:
            continue
        for cand in (f"{part}_{layers[part]}", f"{part}_默认"):
            path = os.path.join(root, "images", "layers", char, cand + ".png")
            if os.path.isfile(path):
                parts.append(path)
                break
    if not parts:
        return None
    try:
        from PIL import Image
    except ImportError:                       # 没装 Pillow 就别假装拼好了
        return None
    try:
        base = Image.open(parts[0]).convert("RGBA")
        for p in parts[1:]:
            layer = Image.open(p).convert("RGBA")
            if layer.size != base.size:
                layer = layer.resize(base.size)
            base.alpha_composite(layer)
        dst = os.path.join(out_dir, name + ".png")
        base.save(dst)
    except OSError:
        return None
    return dst


_NOVA_LEFTOVER = re.compile(r"<\|")


def _nova_leftovers(ins) -> list:
    """扫有没有没转换完的 Nova 脚本行混进台词（`@<| label 'x' |>` 这种）。

    复刻工程最容易出的错就是这个：原文 dump 里的 `@<| ... |>` 被当成旁白收进剧本，
    桌面上看着像一行怪字，网页端更是直接卡在那一句。宁可导出时吵一句。
    """
    hits = []

    def walk(node):
        if isinstance(node, list):
            for n in node:
                walk(n)
            return
        if not isinstance(node, dict):
            return
        if node.get("op") in ("say", "text"):
            t = str(node.get("text") or "")
            if _NOVA_LEFTOVER.search(t):
                hits.append((node.get("file"), node.get("line"), t[:40]))
        for v in node.values():
            if isinstance(v, (list, dict)):
                walk(v)

    walk(ins)
    return hits
