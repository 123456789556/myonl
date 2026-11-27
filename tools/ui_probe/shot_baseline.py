# -*- coding: utf-8 -*-
"""P283：把「界面看起来对不对」变成可比较的基线，而不是等人看图。

为什么有这一条：
    v1.2.79~v1.2.81 里三处硬伤（舞台边两条蓝竖条、顶栏按钮下沿一条空带、768 舞台压住
    「台词」小标）都不是 pytest 抓到的，是用户自己截图贴过来的。pytest 1640 绿只证明
    「文本断言没回退」；探针 26/26 绿只证明「按钮在不在、宽度够不够」。**像素级回退没人管**。

这份脚本只做一件事：四个视口各拍两屏（首页 / 编辑器），跟基线逐像素比，
差异超过阈值就 exit 1 并说出差了多少像素、差在哪一块。

跑法（本地，和探针一个套路）：
    python -m http.server 8880 --directory dist/web
    python tools/ui_probe/shot_baseline.py --base http://127.0.0.1:8880
    python tools/ui_probe/shot_baseline.py --base http://127.0.0.1:8880 --update   # 有意改了界面之后重录基线

阈值口径：单像素质差 > 12 才算「变了」；一个视口里超过 0.5% 的像素变了就判红。
     0.5% ≈ 390×844 上 1649 像素，够容纳字形抗锯齿抖动，挡得住一整条空白带（那是 2 万像素起）。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
BASE_DIR = Path(__file__).resolve().parent / "baseline"
RUN_DIR = ROOT / "dist" / "_baseline"

VIEWPORTS = [
    (390, 844, "m390"),
    (844, 390, "l844"),
    (768, 1024, "t768"),
    (1280, 800, "d1280"),
]

PIXEL_TOL = 12
DIFF_RATIO = 0.005

# 把动效和 toast 按住：截图要的是「静止后的样子」，不是某一帧
CALM = """
*{transition:none!important;animation:none!important;scroll-behavior:auto!important;caret-color:transparent!important}
.toast-wrap,#toastWrap{display:none!important}
#sbSave{visibility:hidden!important}       /* 状态栏「已保存 22:42」带时钟，不按住每录一次都会「变」 */
"""

FIX_CLOCK = """
()=>{const b=document.getElementById('mDraftBar'); if(b) b.textContent='已保存 00:00';}
"""


def shots(pg, base: str, tag: str, out: Path) -> list[tuple[str, Path]]:
    got: list[tuple[str, Path]] = []
    pg.goto(base + "/editor-single.html", wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(600)
    pg.add_style_tag(content=CALM)
    pg.evaluate(FIX_CLOCK)
    try:
        pg.wait_for_selector(".m-home-card", state="visible", timeout=15000)
    except Exception:
        pass
    pg.wait_for_timeout(900)
    p1 = out / (tag + "-01-home.png")
    pg.screenshot(path=str(p1))
    got.append((tag + "-01-home", p1))
    # 进编辑器（点作品卡即可，v1.2.81 起直接落逐句编辑；桌面端另有壳，点不到就留首页）
    pg.evaluate(
        "()=>{const c=[...document.querySelectorAll('.m-home-card')].filter(e=>e.offsetParent);if(c.length)c[0].click();}"
    )
    pg.wait_for_timeout(1400)
    pg.add_style_tag(content=CALM)
    pg.evaluate(FIX_CLOCK)
    p2 = out / (tag + "-02-editor.png")
    pg.screenshot(path=str(p2))
    got.append((tag + "-02-editor", p2))
    return got


def diff(a: Path, b: Path) -> tuple[int, float, tuple[int, int, int, int] | None]:
    ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    if ia.size != ib.size:
        return -1, 1.0, None
    d = ImageChops.difference(ia, ib).convert("L")
    mask = d.point(lambda v: 255 if v > PIXEL_TOL else 0)
    total = ia.size[0] * ia.size[1]
    n = total - mask.histogram()[0]      # 直方图第 0 桶 = 「没变」的像素数
    box = mask.getbbox()
    return n, n / total, box


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8880")
    ap.add_argument("--update", action="store_true")
    args = ap.parse_args()

    RUN_DIR.mkdir(parents=True, exist_ok=True)
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    fresh: list[tuple[str, Path]] = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        for w, h, tag in VIEWPORTS:
            pg = br.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
            fresh += shots(pg, args.base, tag, RUN_DIR)
            pg.close()
        br.close()

    if args.update:
        for name, src in fresh:
            Image.open(src).save(BASE_DIR / (name + ".png"))
        print("基线已重录 %d 张（%s）" % (len(fresh), BASE_DIR))
        return 0

    bad: list[str] = []
    for name, src in fresh:
        ref = BASE_DIR / (name + ".png")
        if not ref.is_file():
            bad.append("%s 没有基线（先跑一次 --update）" % name)
            continue
        n, ratio, box = diff(ref, src)
        if n < 0:
            bad.append("%s 尺寸变了（基线 %s / 这次 %s）" % (name, Image.open(ref).size, Image.open(src).size))
            continue
        flag = "BAD" if ratio > DIFF_RATIO else "ok "
        print("  %s %-14s 变了 %6d 像素（%.3f%%）%s" % (
            flag, name, n, ratio * 100, ("  区域 " + str(box)) if box else ""))
        if ratio > DIFF_RATIO:
            bad.append("%s 变了 %.2f%%（阈值 %.2f%%）区域 %s" % (name, ratio * 100, DIFF_RATIO * 100, box))

    if bad:
        print("\n像素基线红了 %d 处：" % len(bad))
        for b in bad:
            print("  - " + b)
        print("确认是这次有意改的 → 跑 --update 重录；不是 → 按上面的区域去找回退。")
        return 1
    print("\n像素基线全绿（%d 张，阈值 %.2f%%）" % (len(fresh), DIFF_RATIO * 100))
    return 0


if __name__ == "__main__":
    sys.exit(main())
