"""体积上限：先看平台，再看载体。

上限以前散在四个地方（webpack.py 的 40 / 80 MB、pack.js 里同名的两个常量、
gal_offline.js 的 30 / 300 MB、asset_scan.py 的分档表），改一处忘一处，就会出现
「电脑上导得出来、手机上装不上去」这种前后不一致。

这里只放数字和判定，别处都从这里取。

三条口径（2026-12-10 定）：

- 单文件 HTML：两端都是 40 MB 提醒、80 MB 硬线。这是浏览器要先读完整个
  <script> 才出第一句的物理限制，把数字调大不会让它变快。超过 512 MB 直接
  不给导——那已经不是慢，是进程会被拖死。
- 手机 APK：素材外置后按 2 GB 算天花板（1.5 GB 起提醒）。再大不是装不上，
  而是安装和首次启动的时间会劝退玩家，该分章了。
- 电脑文件夹包（网页版 ZIP）：10 GB（8 GB 起提醒）。素材按 URL 按需取，
  首屏只读剧本和播放器，所以不吃单文件那条线的约束。
"""

MOBILE = "mobile"
DESKTOP = "desktop"

SINGLE_SOFT = 40 << 20                     # 单文件：开始明显变慢
SINGLE_HARD = 80 << 20                     # 单文件：大概率白屏
SINGLE_REFUSE = 512 << 20                  # 单文件：不给导，改走文件夹包

MOBILE_APK_WARN = 1536 << 20               # 1.5 GB：安装与首启变慢
MOBILE_APK_MAX = 2 << 30                   # 2 GB：手机包上限

DESKTOP_FOLDER_WARN = 8 << 30              # 8 GB：压包和拷贝会很久
DESKTOP_FOLDER_MAX = 10 << 30              # 10 GB：交给分章或下载器

# (上限字节数, 档位名, 给作者的话)；None = 没有上限
_MOBILE_BANDS = [
    (30 << 20, "single", "单个 .html 直接发（打开速度参考，不是体积门槛）"),
    (MOBILE_APK_MAX, "apk", "打成 APK 装到手机上；素材外置，2 GB 以内最稳"),
    (4 << 30, "external", "APK + 外置资源包，首次启动解压，超过 4 GB 就别装手机了"),
    (None, "download", "这个量级要分章，或者做一个下载器——手机这套撑不住了"),
]

_DESKTOP_BANDS = [
    (30 << 20, "single", "单个 .html 直接发；再大就走网页版 ZIP"),
    (DESKTOP_FOLDER_MAX, "folder", "导出网页版 ZIP，素材外置、按需加载，上限 10 GB"),
    (None, "split", "超过 10 GB 就分章发，一个包别装整部作品"),
]


def human(n: int) -> str:
    if n < 1024:
        return "%d B" % n
    if n < 1024 * 1024:
        return "%.1f KB" % (n / 1024)
    if n < 1024 * 1024 * 1024:
        return "%.1f MB" % (n / (1024 * 1024))
    return "%.2f GB" % (n / (1024 * 1024 * 1024))


def bands(platform: str = MOBILE) -> list:
    """按平台取分档表。不认识的平台按手机算——手机才是约束更紧的那一端。"""
    return _DESKTOP_BANDS if platform == DESKTOP else _MOBILE_BANDS


def band_for(total: int, platform: str = MOBILE):
    """返回 (档位名, 给作者的话)。"""
    table = bands(platform)
    for limit, name, advice in table:
        if limit is None or total <= limit:
            return name, advice
    return table[-1][1], table[-1][2]


def single_warning(size: int):
    """单文件的告警等级。返回 (level, message)，level 取 "" / soft / hard / refuse。"""
    if size > SINGLE_REFUSE:
        return "refuse", (
            f"单文件 {human(size)}：浏览器要先把这个文件整个读进内存才出第一句，"
            f"这个量级做不到。改导「网页版 ZIP」，素材外置、按需加载，"
            f"电脑上到 10 GB 都行。"
        )
    if size > SINGLE_HARD:
        return "hard", (
            f"单文件 {human(size)}：这个量级浏览器很可能打不开。"
            f"功能不砍、素材不压，改走网页版 ZIP 或 APK 更稳。"
        )
    if size > SINGLE_SOFT:
        return "soft", (
            f"单文件 {human(size)}：低端机打开会慢。功能优先，不用为这条线删素材；"
            f"嫌慢就改走网页版 ZIP（素材外置）。"
        )
    return "", ""


def mobile_apk_warning(size: int):
    """手机包告警。返回 (level, message)，level 取 "" / soft / hard。"""
    if size > MOBILE_APK_MAX:
        return "hard", (
            f"素材 {human(size)}：超过手机包 2 GB 上限，装上去首启会非常久。"
            f"该分章了——一章一个作品，观感不会碎。"
        )
    if size > MOBILE_APK_WARN:
        return "soft", (
            f"素材 {human(size)}：接近手机包上限，安装和首次启动会明显变慢。"
            f"能接受就继续，嫌久就分章。"
        )
    return "", ""


def folder_warning(size: int):
    """电脑文件夹包告警。返回 (level, message)，level 取 "" / soft / hard。"""
    if size > DESKTOP_FOLDER_MAX:
        return "hard", (
            f"素材 {human(size)}：超过 10 GB 上限。压包和拷贝都会很久，"
            f"分章发更实际。"
        )
    if size > DESKTOP_FOLDER_WARN:
        return "soft", (
            f"素材 {human(size)}：压包和首拷贝会很久，但能导、能跑。"
        )
    return "", ""