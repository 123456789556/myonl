# -*- coding: utf-8 -*-
"""P307：剧本里「引用了哪些素材」的唯一口径。

为什么要单独一个文件：
    电脑端作品卡、CLI 的 inspect 缺口、手机端导出前提示，三处都要回答
    「这个剧本用了什么、还缺什么」。以前各写一套正则，口径迟早分叉；
    P307 收口到这里，engine/editor.py 与 tools/myonl_cli.py 都只调用。

只认真指令：行首 @，且不是台词（@ 空格）和注释；@label/@set 这类参数不算素材。
"""
from __future__ import annotations

import re
from pathlib import Path

# (正则, 素材子目录, 认的扩展名)；show 单独处理（角色_表情）
REF_RES: tuple[tuple[re.Pattern[str], str, tuple[str, ...]], ...] = (
    (re.compile(r"^@(?:bg|cg|fg)\s+(\S+)"), "images", (".png", ".jpg", ".jpeg", ".webp", ".gif")),
    (re.compile(r"^@(?:music|sfx|voice)\s+(\S+)"), "audio", (".ogg", ".mp3", ".wav")),
    (re.compile(r"^@video\s+(\S+)"), "videos", (".mp4", ".webm", ".mov")),
)
SHOW_RE = re.compile(r"^@show\s+(\S+)\s+(\S+)")


def refs_of(text: str) -> list[str]:
    """剧本引用到的素材名（去重、去扩展名、跳过「无/none」）。"""
    out: list[str] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        s = raw.strip()
        if not s.startswith("@") or s.startswith("@ "):
            continue
        name = ""
        for pat, _sub, _exts in REF_RES:
            m = pat.match(s)
            if m:
                name = m.group(1).split("#")[0].strip()
                break
        else:
            m = SHOW_RE.match(s)
            if m:
                name = m.group(1) + "_" + m.group(2)
        name = re.sub(r"\.(png|jpe?g|webp|gif|ogg|mp3|wav|mp4|webm|mov)$", "", name, flags=re.I)
        if name and name not in ("无", "none") and name not in seen:
            seen.add(name)
            out.append(name)
    return out


def used_asset_names(text: str) -> set[str]:
    return set(refs_of(text))


def scene_gaps(root: str | Path, lines: list[str], start: int, end: int) -> list[dict]:
    """[start, end) 这几行里引用了、但工程里找不到的素材。

    只查文件在不在，不解析指令语义；命中规则与 webpack.py 同口径：
    图片 images/、音频 audio/、真视频 videos/、帧序列 images/videos/名_001.png。
    """
    base = Path(root)
    gaps: list[dict] = []
    for i in range(start, end):
        s = lines[i].strip()
        if not s.startswith("@") or s.startswith("@ "):
            continue
        for pat, sub, exts in REF_RES:
            m = pat.match(s)
            if not m:
                continue
            name = m.group(1).split("#")[0].strip()
            if sub == "videos":
                hit = any((base / "videos" / (name + e)).is_file() for e in (".mp4", ".webm", ".mov")) \
                    or any((base / "images" / "videos" / (name + "_001" + e)).is_file()
                           for e in (".png", ".webp"))
                need = f"videos/{name}.mp4 或 images/videos/{name}_001.png"
            else:
                hit = any((base / sub / (name + e)).is_file() for e in exts)
                need = f"{sub}/{name}" + exts[0]
            if not hit:
                gaps.append({"n": i - start + 1, "need": need})
            break
        else:
            m = SHOW_RE.match(s)
            if m:
                key = m.group(1) + "_" + m.group(2)
                hit = any((base / "images" / (key + e)).is_file()
                          for e in (".png", ".jpg", ".jpeg", ".webp"))
                adir = base / "images" / "anims"
                if not hit and adir.is_dir():
                    hit = any(p.is_file() for p in adir.glob(key + "_*"))
                if not hit:
                    gaps.append({"n": i - start + 1, "need": f"images/{key}.png"})
    return gaps
