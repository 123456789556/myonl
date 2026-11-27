# -*- coding: utf-8 -*-
"""P292：桌面三栏的「几何体检」——把「列被挤成一条缝」变成能跑出来的红。

为什么有这一条：
    F6 这类问题（切一下视图右栏就挪 15px、某一栏被挤到 45px）从来不会被 pytest 抓到，
    也不一定被像素基线抓到（基线只覆盖 1280 桌面 + 手机两档，且变化要够大才红）。
    每次都要人肉量。这里把「一栏到底有多宽」固定成阈值，窄到读不了就红。

跑法：
    python -m http.server 8880 --bind 127.0.0.1 --directory dist/web
    python tools/ui_probe/layout_audit.py --base http://127.0.0.1:8880

判红四条（都是「读不了/看不见」级别的硬伤，不是审美）：
    1) 场景表单 #sceneForm 可见时宽度 ≥ 240px（1280 下实测 245 是历史最低线）
    2) 场景列表 #sceneList 可见时宽度 ≥ 160px
    3) 左右栏不重叠：left-pane 右沿 ≤ right-pane 左沿
    4) 页面不许横向溢出：documentElement.scrollWidth ≤ innerWidth + 1
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

VIEWPORTS = [(1024, 768), (1280, 800), (1440, 900), (1680, 1050)]

MIN_FORM = 240
MIN_LIST = 160

PROBE = """
() => {
  const r = (sel) => {
    const el = document.querySelector(sel);
    if (!el) return null;
    const b = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    if (b.width === 0 || b.height === 0 || cs.visibility === 'hidden' || cs.display === 'none') return null;
    return [Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)];
  };
  const main = document.querySelector('.main');
  const kids = main ? [...main.children].filter((c) => {
    const b = c.getBoundingClientRect();
    return b.width > 0 && b.height > 0;
  }).map((c) => {
    const b = c.getBoundingClientRect();
    return {cls: (c.className || '').toString().split(' ')[0] || c.id,
            rect: [Math.round(b.left), Math.round(b.width)]};
  }) : [];
  const left = [...(main ? main.children : [])].find((c) => (c.className || '').toString().includes('left-pane'));
  const right = [...(main ? main.children : [])].find((c) => (c.className || '').toString().includes('right-pane'));
  const lb = left ? left.getBoundingClientRect() : null;
  const rb = right ? right.getBoundingClientRect() : null;
  return {
    form: r('#sceneForm'), list: r('#sceneList'), page: r('#scenePage'),
    left: lb ? [Math.round(lb.left), Math.round(lb.right)] : null,
    right: rb ? [Math.round(rb.left), Math.round(rb.right)] : null,
    kids,
    scrollW: document.documentElement.scrollWidth, innerW: innerWidth,
  };
}
"""


def audit(pg, w: int, h: int) -> list[str]:
    bad: list[str] = []
    pg.set_viewport_size({"width": w, "height": h})
    pg.goto(pg.url if pg.url.startswith("http") else "about:blank")
    pg.wait_for_timeout(300)
    pg.goto(BASE + "/editor-single.html", wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(900)
    pg.click("#mbScene")
    pg.wait_for_timeout(900)
    d = pg.evaluate(PROBE)

    form, lst = d.get("form"), d.get("list")
    if form and form[2] < MIN_FORM:
        bad.append("%dx%d 场景表单只有 %dpx（下限 %d），读不了" % (w, h, form[2], MIN_FORM))
    if lst and lst[2] < MIN_LIST:
        bad.append("%dx%d 场景列表只有 %dpx（下限 %d）" % (w, h, lst[2], MIN_LIST))
    if d.get("left") and d.get("right") and d["left"][1] > d["right"][0] + 1:
        bad.append("%dx%d 左右栏重叠：左栏右沿 %d > 右栏左沿 %d" % (
            w, h, d["left"][1], d["right"][0]))
    if d["scrollW"] > d["innerW"] + 1:
        bad.append("%dx%d 横向溢出：scrollWidth %d > 视口 %d" % (w, h, d["scrollW"], d["innerW"]))

    print("  %-10s 编辑区 %s 表单 %s 列表 %s 左栏 %s 右栏 %s" % (
        "%dx%d" % (w, h),
        d["page"] and d["page"][2], form and form[2], lst and lst[2],
        d.get("left") and d["left"][1], d.get("right") and d["right"][0]))
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8880")
    args = ap.parse_args()
    global BASE
    BASE = args.base

    bad_all: list[str] = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": VIEWPORTS[0][0], "height": VIEWPORTS[0][1]},
                         device_scale_factor=1)
        for w, h in VIEWPORTS:
            bad_all += audit(pg, w, h)
        pg.close()
        br.close()

    if bad_all:
        print("\n几何体检红了 %d 处：" % len(bad_all))
        for b in bad_all:
            print("  - " + b)
        return 1
    print("\n几何体检全绿（%d 档视口，表单 ≥%d / 列表 ≥%d / 不重叠 / 不横向溢出）" % (
        len(VIEWPORTS), MIN_FORM, MIN_LIST))
    return 0


BASE = "http://127.0.0.1:8880"

if __name__ == "__main__":
    sys.exit(main())
