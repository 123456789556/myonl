"""P488 分享全流程：一条命令按顺序把作品做成「别人能打开」的东西。

要解决的是以前要手动串三个脚本：打包 → 单文件 → 起服务。
现在一条命令走完，顺序固定，任何一步失败就停在那一步并说清原因：

    1) 剧本过一遍语法（解析器就位才继续，后面出错免得白等）
    2) 竖屏网页包（电脑浏览器 / 局域网都能开的文件夹形态）
    3) 单文件成品（一个 .html，发微信、塞手机里点开就能玩）
    4) 汇总体积与缺失素材
    5) --serve 时起本地服务，打印电脑和手机各自该开哪个地址

用法：
    py -m engine.share --project 作品目录 [--script 剧本/ch1_1.gal] [-o 输出目录]
    py -m engine.share --project 作品目录 --serve --port 8899
"""
from __future__ import annotations

import argparse
import functools
import http.server
import os
import socket
import socketserver
import sys
import zipfile

from . import parser as parser_mod
from . import webpack

MB = 1024 * 1024


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _lan_ip() -> str:
    """拿本机局域网地址：手机要连的就是这个（连不上就退回 127.0.0.1）。"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.5)
        sock.connect(("223.5.5.5", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip if ip and not ip.startswith("127.") else "127.0.0.1"
    except OSError:
        return "127.0.0.1"


def _size_text(path: str) -> str:
    if os.path.isfile(path):
        return f"{os.path.getsize(path) / MB:.2f} MB"
    total = 0
    for base, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(base, name))
            except OSError:
                pass
    return f"{total / MB:.2f} MB"


def _zip_folder(folder: str, zip_path: str) -> str:
    """网页包压成 zip：发给别人时不用传一整个目录树。"""
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for base, _dirs, files in os.walk(folder):
            for name in files:
                full = os.path.join(base, name)
                zf.write(full, os.path.relpath(full, folder))
    return zip_path


def _serve(folder: str, port: int, title: str) -> None:
    """起一个只读静态服务。根目录直接就是网页包，手机输个 IP 就能玩，不用点第二层。

    坑：SimpleHTTPRequestHandler 只认构造参数 directory，写类属性会被忽略，
    以前这么写的结果是「服务起在引擎源码目录」，浏览器打开是一屏代码文件。
    """
    handler_cls = functools.partial(_QuietHandler, directory=folder)
    with socketserver.ThreadingTCPServer(("", port), handler_cls) as httpd:
        ip = _lan_ip()
        print("")
        print(f"服务已起：{title}")
        print(f"  电脑浏览器：http://127.0.0.1:{port}/")
        print(f"  手机浏览器：http://{ip}:{port}/   （同一 Wi-Fi 才通）")
        print("  按 Ctrl+C 停。")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n已停。")


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """默认会把每条请求打到控制台；分享时刷屏，关掉，只留出错的。"""

    def log_message(self, fmt, *args):  # noqa: D401 - 覆盖父类即可
        status = args[1] if len(args) > 1 else ""
        if str(status).startswith(("4", "5")):
            print(f"  [{status}] {args[0] if args else ''}")

    def end_headers(self):
        # 单文件成品是新的，别让浏览器拿缓存给你看旧版本
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def run(project_root: str, out_dir: str, script: str = "", title: str = "",
        profile: str = "") -> dict:
    """按顺序走四步，返回汇总。抛 OSError/ValueError 由调用方转成退出码。

    `profile` 决定出几包、按哪个设备降边（P498）：
      ""（默认）→ 一包 `网页包`，原样拷贝素材
      "desktop" / "mobile" → 一包 `网页包`，长边压到 2560 / 1600
      "both" → 两包：`网页包-电脑`（2560）+ `网页包-手机`（1600）
    """
    root = os.path.abspath(project_root)
    if not os.path.isdir(root):
        raise ValueError(f"工程目录不存在：{root}")
    out = os.path.abspath(out_dir)
    os.makedirs(out, exist_ok=True)
    name = title or str(os.path.basename(root.rstrip("\\/")) or "作品")

    # 1) 语法
    entry = script or _guess_script(root)
    ins = parser_mod.parse_file(os.path.join(root, entry) if not os.path.isabs(entry) else entry)
    print(f"[1/4] 剧本读过一遍：{entry}（{len(ins)} 条顶层指令）")

    # 2) 网页包（电脑 / 手机两套风格各出一包时，素材按各自屏幕降边）
    kind = str(profile or "").strip().lower()
    if kind in ("both", "all"):
        plans = [("desktop", "网页包-电脑"), ("mobile", "网页包-手机")]
    elif kind:
        plans = [(kind, "网页包")]
    else:
        plans = [("", "网页包")]
    stat_web: dict = {}
    packs: list[dict] = []
    for prof, dirname in plans:
        web_dir = os.path.join(out, dirname)
        stat = webpack.build_web(root, web_dir, title=name, script=entry, profile=prof)
        zip_path = _zip_folder(web_dir, os.path.join(out, f"{name}-{dirname}.zip"))
        packs.append({"profile": prof, "dir": web_dir, "zip": zip_path, "stat": stat})
        stat_web = stat_web or stat
        edge = stat.get("max_edge") or 0
        edge_text = f"长边压到 {edge}" if edge else "素材原样"
        saved = int(stat.get("saved_bytes") or 0)
        saved_text = f"，省下 {saved / MB:.1f} MB" if saved else ""
        print(f"[2/4] {dirname} 好了：{web_dir}（{_size_text(web_dir)}，"
              f"指令 {stat.get('instructions', '?')} 条 / 素材 {stat.get('images', '?')} 张，"
              f"{edge_text}{saved_text}）")
        print(f"      压缩包：{zip_path}（{_size_text(zip_path)}）")

    web_dir = packs[0]["dir"]
    zip_path = packs[0]["zip"]

    # 3) 单文件
    single = os.path.join(out, f"{name}.html")
    stat_one = webpack.build_single(root, single, title=name, script=entry)
    print(f"[3/4] 单文件成品：{single}（{_size_text(single)}）")
    if stat_one.get("saved"):
        print(f"      为压体积省下 {stat_one['saved'] / MB:.1f} MB（大图降边/转 JPEG）")

    # 4) 汇总：缺什么要当面说清，别让玩家打开是空舞台、别让音频指令假装有声音
    missing = []
    for key in ("missing", "missing_images"):
        val = stat_web.get(key)
        if isinstance(val, list) and val:
            missing.extend(str(v) for v in val)
    if missing:
        head = "、".join(dict.fromkeys(missing))
        print(f"[4/4] 缺素材 {len(missing)} 项：{head}")
    else:
        print("[4/4] 图片齐：网页包里没有缺图。")

    want_audio = sum(1 for i in ins if getattr(i, "head", "") in ("sound", "music", "voice"))
    got_audio = int(stat_web.get("audio") or 0)
    if want_audio:
        if got_audio:
            print(f"      音频指令 {want_audio} 条，进包 {got_audio} 个文件。")
        else:
            print(f"      音频指令 {want_audio} 条，进包 0 个 —— 这一版是无声的。")
            print("      原因：这个工程里找不到对应音频文件（名字对不上或缺文件），"
                  "先跑 --probe 看缺哪条，别猜。")

    return {"out": out, "web": web_dir, "zip": zip_path, "single": single,
            "missing": missing, "title": name, "packs": packs,
            "audio_asked": want_audio, "audio_packed": got_audio}


def _guess_script(root: str) -> str:
    """没指定入口剧本：优先 剧本/ 下第一个 .gal，再退到根目录的 script.gal。"""
    sdir = os.path.join(root, "剧本")
    if os.path.isdir(sdir):
        names = sorted(n for n in os.listdir(sdir) if n.lower().endswith(".gal"))
        if names:
            return os.path.join("剧本", names[0])
    if os.path.isfile(os.path.join(root, "script.gal")):
        return "script.gal"
    for name in sorted(os.listdir(root)):
        if name.lower().endswith(".gal"):
            return name
    raise ValueError("没找到剧本：用 --script 指定一个 .gal")


def main(argv=None) -> int:
    _utf8()
    ap = argparse.ArgumentParser(prog="engine.share", description="分享全流程：网页包 + 单文件 + 可选的本地服务")
    ap.add_argument("--project", required=True, help="作品目录（含 config.json）")
    ap.add_argument("-o", "--out", default="", help="输出目录（默认 <作品>/分享输出）")
    ap.add_argument("--script", default="", help="入口剧本（相对作品目录，默认自动找）")
    ap.add_argument("--title", default="", help="作品名（默认用目录名）")
    ap.add_argument("--serve", action="store_true", help="做完起本地服务，手机同 Wi-Fi 直接开")
    ap.add_argument("--port", type=int, default=8899, help="服务端口（默认 8899）")
    ap.add_argument("--profile", default="", choices=["", "desktop", "mobile", "both"],
                    help="出几包、按哪个设备降边：空=素材原样；desktop=剪到 2560；"
                         "mobile=剪到 1600；both=电脑包 + 手机包各一份")
    args = ap.parse_args(argv)
    out = args.out or os.path.join(args.project, "分享输出")
    try:
        info = run(args.project, out, script=args.script,
                   title=args.title, profile=args.profile)
    except (OSError, ValueError) as e:
        print(f"分享失败：{e}", file=sys.stderr)
        return 2
    if args.serve:
        try:
            _serve(info["web"], args.port, info["title"])
        except OSError as e:
            print(f"起服务失败（端口被占？换 --port）：{e}", file=sys.stderr)
            return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())