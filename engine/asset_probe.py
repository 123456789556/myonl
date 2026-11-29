# -*- coding: utf-8 -*-
"""P338：素材导入的深度体检与素材卡元数据。

以前只认扩展名：`evil.png` 里塞一段文本也能进工程，直到预览才红。
这里只做一件事：在落盘前把文件真正打开一次（图片走 Pillow 解码，音频/视频/字体
认容器头），并把大小、尺寸、时长、加入时间算出来给素材卡看。

边界：音频/视频不做逐帧解码（桌面没有随包解码器），只认真实容器头；
手机端由 WebView 再解一次，能播才收。别把这里的 `valid` 当成“能播”。
"""
from __future__ import annotations

import io
import os
import wave

_IMAGE_FORMATS = {"png": "PNG", "jpg": "JPEG", "jpeg": "JPEG", "webp": "WEBP"}
_EXT_MIME = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
    "wav": "audio/wav", "ogg": "audio/ogg", "mp3": "audio/mpeg",
    "mp4": "video/mp4", "webm": "video/webm", "mov": "video/quicktime",
    "ttf": "font/ttf", "otf": "font/otf",
}


def _mime(ext: str) -> str:
    return _EXT_MIME.get(ext.lstrip(".").lower(), "application/octet-stream")


def _audio_header_ok(ext: str, blob: bytes) -> bool:
    if ext == "wav":
        return len(blob) >= 12 and blob[:4] == b"RIFF" and blob[8:12] == b"WAVE"
    if ext == "ogg":
        return len(blob) >= 4 and blob[:4] == b"OggS"
    if ext == "mp3":
        if blob[:3] == b"ID3":
            return True
        return len(blob) >= 2 and blob[0] == 0xFF and (blob[1] & 0xE0) == 0xE0
    return False


def _video_header_ok(ext: str, blob: bytes) -> bool:
    if ext in ("mp4", "mov"):
        return len(blob) >= 12 and blob[4:8] == b"ftyp"
    if ext == "webm":
        return blob[:4] == b"\x1a\x45\xdf\xa3"
    return False


def _font_header_ok(blob: bytes) -> bool:
    head = blob[:4]
    return head in (b"\x00\x01\x00\x00", b"true", b"typ1", b"OTTO", b"ttcf")


def _wav_seconds(blob: bytes) -> float | None:
    try:
        with wave.open(io.BytesIO(blob), "rb") as w:
            n = w.getnframes()
            rate = w.getframerate()
            return round(n / rate, 2) if rate else None
    except (wave.Error, EOFError, OSError, ValueError):
        return None


def probe_blob(category: str, ext: str, blob: bytes) -> dict:
    """解码/认头并返回元数据；不改文件、不抛异常。

    `ok:False` 时带中文 `message`，调用方直接回给用户。
    """
    ext = ext.lower().lstrip(".")
    base = {"bytes": len(blob), "mime": _mime(ext), "width": None,
            "height": None, "duration": None}
    if category == "images":
        want = _IMAGE_FORMATS.get(ext)
        if not want:
            return {**base, "ok": False, "message": f"不支持的图片格式：{ext or '（无扩展名）'}"}
        try:
            from PIL import Image
            with Image.open(io.BytesIO(blob)) as im:
                fmt, size = im.format, im.size
                im.verify()
            if fmt != want:
                return {**base, "ok": False,
                        "message": f"扩展名是 .{ext}，文件内容其实是 {fmt}；改回正确后缀再导入"}
            with Image.open(io.BytesIO(blob)) as im:
                im.load()
                size = im.size
        except Exception as e:
            return {**base, "ok": False,
                    "message": f"这张图打不开，文件可能损坏或不是真图片（{e}）"}
        return {**base, "ok": True, "width": size[0], "height": size[1]}
    if category == "audio":
        if not _audio_header_ok(ext, blob):
            return {**base, "ok": False,
                    "message": f"这段音频的文件头不对，不是真的 {ext or '音频'} 文件"}
        if ext == "wav":
            base["duration"] = _wav_seconds(blob)
        return {**base, "ok": True}
    if category == "movies":
        if not _video_header_ok(ext, blob):
            return {**base, "ok": False,
                    "message": f"这段视频的容器头不对，不是真的 {ext or '视频'} 文件"}
        return {**base, "ok": True}
    if category == "fonts":
        if not _font_header_ok(blob):
            return {**base, "ok": False, "message": "字体文件头不对，不是真的 ttf / otf"}
        return {**base, "ok": True}
    return {**base, "ok": False, "message": f"不支持的素材类别：{category}"}


def probe_path(path: str, category: str) -> dict:
    """素材卡用：读磁盘文件的元数据。老素材坏了也返回结果，不抛异常。"""
    try:
        st = os.stat(path)
        ext = os.path.splitext(path)[1].lower().lstrip(".")
    except OSError as e:
        return {"valid": False, "reason": str(e), "bytes": 0, "added_at": None,
                "width": None, "height": None, "duration": None, "mime": ""}
    meta = {"valid": True, "reason": "", "bytes": st.st_size,
            "added_at": int(st.st_mtime), "width": None, "height": None,
            "duration": None, "mime": _mime(ext),
            "path": os.path.basename(path)}
    try:
        if category in ("images", "videos", "anims"):
            from PIL import Image
            with Image.open(path) as im:
                meta["width"], meta["height"] = im.size
        elif category == "audio":
            with open(path, "rb") as f:
                head = f.read(16)
            if not _audio_header_ok(ext, head):
                raise ValueError("音频文件头不对")
            if ext == "wav":
                with wave.open(path, "rb") as w:
                    rate = w.getframerate()
                    meta["duration"] = round(w.getnframes() / rate, 2) if rate else None
        elif category == "movies":
            with open(path, "rb") as f:
                if not _video_header_ok(ext, f.read(16)):
                    raise ValueError("视频容器头不对")
        elif category == "fonts":
            with open(path, "rb") as f:
                if not _font_header_ok(f.read(4)):
                    raise ValueError("字体文件头不对")
    except Exception as e:
        meta["valid"] = False
        meta["reason"] = str(e)
    return meta
