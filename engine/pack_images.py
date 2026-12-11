"""P498：按目标设备给素材降边——包可以大，但不该带用不上的像素。

背景原图 4096×2048，一张解到内存就是 33 MB。桌面画布 1280×720 用 2560 长边已经
够 retina；手机 390 CSS 宽、DPR 3 也就 1170 物理像素，1600 长边绰绰有余。
把这两档定成 profile，导出时顺手把超边的图缩掉、转 WebP，逻辑尺寸不变。

不碰 .gif / .svg（会动、会矢量缩放），只在 PNG/JPEG/BMP 上动手；
压不小 10% 就原样拷贝，绝不因为压缩让导出失败。
"""
from __future__ import annotations

import os
import shutil

SHRINKABLE = {".png", ".jpg", ".jpeg", ".bmp"}

# profile → 长边上限（0 = 不降边，原样拷）
PROFILES = {
    "": 0,
    "auto": 0,
    "desktop": 2560,
    "mobile": 1600,
}

QUALITY = 82


def edge_for(profile: str) -> int:
    """把 profile 名换成像素上限；不认识的 profile 当 0（不降边）处理。"""
    key = str(profile or "").strip().lower()
    return int(PROFILES.get(key, 0))


def shrink_into(src: str, assets_dir: str, name: str, ext: str,
                max_edge: int) -> tuple[str, int] | None:
    """把 src 缩进 assets_dir，成功返回 (落盘文件名, 省下的字节数)；不该缩返回 None。

    调用方拿到 None 就自己 shutil.copyfile——这里不替它拷，免得两处都写盘。
    """
    if not max_edge or ext.lower() not in SHRINKABLE:
        return None
    try:
        size = os.path.getsize(src)
    except OSError:
        return None
    try:
        import io

        from PIL import Image
    except ImportError:
        return None
    try:
        blob = open(src, "rb").read()
        im = Image.open(io.BytesIO(blob))
        if max(im.size) > max_edge:
            im.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=QUALITY, method=4)
        small = buf.getvalue()
    except Exception:   # noqa: BLE001 — 读不动/存不了就退回原图，导出不许因此失败
        return None
    if len(small) >= size * 0.9:
        return None
    dst_name = name + ".webp"
    with open(os.path.join(assets_dir, dst_name), "wb") as fh:
        fh.write(small)
    return dst_name, size - len(small)


def copy_or_shrink(src: str, assets_dir: str, name: str, ext: str,
                   max_edge: int) -> tuple[str, int]:
    """拷贝或降边，统一返回 (落盘文件名, 省下字节)。"""
    got = shrink_into(src, assets_dir, name, ext, max_edge)
    if got:
        return got
    dst_name = name + ext
    shutil.copyfile(src, os.path.join(assets_dir, dst_name))
    return dst_name, 0
