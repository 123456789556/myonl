"""作品体积体检。

为什么单独一层：作品要能长大。现在导出是"所有素材 base64 内联进单个 HTML"，
小作品没问题，一旦语音、高清 CG、视频进来，这条路会在某个体积上直接崩掉
（浏览器加载几 GB 的 HTML 没有商量余地）。

所以先把"这个作品现在有多大、用哪种载体打开更稳"算清楚，
让导出流程按档位说话，而不是闷头生成一个打不开的文件。

**体积不是配额，也不是功能取舍标准。** 下面的分档只描述"这个量级用哪种载体更稳"，
不要求作者压素材、砍画质、删镜头；功能该有就有，包该大就大。分层依据是载体实测：

- 单文件 HTML：30 MB 以上打开明显变慢，手机低端机更差（参考线，不是禁止线）
- 手机 APK：素材外置后 2 GB 是天花板，1.5 GB 起提醒
- 电脑文件夹包（网页版 ZIP）：10 GB，素材按需加载

数字本身不在这里，统一从 size_policy 取，免得四个地方各写一套。
"""

import os

from .size_policy import band_for as _band_for
from .size_policy import bands as _bands
from .size_policy import human as human_size
from .size_policy import MOBILE

# 兼容旧引用：默认按手机出档位
BANDS = _bands(MOBILE)

# 剧本本体永远很小，单独统计，不参与"能不能单文件发"的判断
SCRIPT_NAMES = {"script.gal", "config.json"}

ASSET_DIRS = {
    "images": "图片",
    "audio": "音频",
    "video": "视频",
}


def human_size(n: int) -> str:  # 兼容旧名，实现已挪到 size_policy
    from .size_policy import human
    return human(n)


def band_for(total: int, platform: str = MOBILE):
    return _band_for(total, platform)


def scan(root: str, platform: str = MOBILE) -> dict:
    """扫一遍作品目录。

    返回的 bytes 只算素材（图片/音频/视频/其它），不含剧本与配置——
    因为剧本再长也就几百 KB，把它算进"能不能单文件发"的判断只会误导人。
    """
    counts = {}
    bytes_by_kind = {}
    total_assets = 0
    script_bytes = 0
    largest = {"path": "", "bytes": 0}

    for dirpath, dirnames, filenames in os.walk(root):
        # 跳过编辑器和导出产物，它们不是作品内容
        dirnames[:] = [d for d in dirnames if d not in (
            ".git", "dist", "node_modules", "__pycache__",
        )]
        for name in filenames:
            path = os.path.join(dirpath, name)
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            if name in SCRIPT_NAMES or rel.startswith("docs/"):
                script_bytes += size
                continue

            kind = "其它"
            for d, label in ASSET_DIRS.items():
                if ("/" + d + "/") in ("/" + rel) or rel.startswith(d + "/"):
                    kind = label
                    break
            counts[kind] = counts.get(kind, 0) + 1
            bytes_by_kind[kind] = bytes_by_kind.get(kind, 0) + size
            total_assets += size
            if size > largest["bytes"]:
                largest = {"path": rel, "bytes": size}

    band, advice = band_for(total_assets, platform)
    desktop_band, desktop_advice = band_for(total_assets, "desktop")
    return {
        "root": root,
        "platform": platform,
        "asset_bytes": total_assets,
        "asset_human": human_size(total_assets),
        "script_bytes": script_bytes,
        "script_human": human_size(script_bytes),
        "counts": counts,
        "bytes_by_kind": bytes_by_kind,
        "largest": largest,
        "largest_human": human_size(largest["bytes"]) if largest["path"] else "",
        "band": band,
        "advice": advice,
        # 同一个作品在电脑上能走多远：手机档位窄、电脑档位宽，两个都给出去，
        # 界面上才不会拿手机的线去吓一个准备发电脑版的人。
        "desktop_band": desktop_band,
        "desktop_advice": desktop_advice,
    }
