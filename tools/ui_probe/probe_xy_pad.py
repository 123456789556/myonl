"""P405 行为探针：对话框位置方向盘。

和 probe_shell.py 分开跑：shell 探针是「一条页面走到底」的串联检查，跑到第 11 条时
页面已经叠过抽屉、历史面板、删除确认层；同页再点「外观」会被旧状态吃掉，新开
context 也复现。这个脚本每次独立起浏览器，只走「首页 → 作品 → 外观 → 对话框」，
锁三件最容易回退的事：

1. 方向盘真能拖：+40/-28 落到 126/-70，方向写「右 126 / 上 70」；
2. 两条旧滑杆行在分组里必须保持隐藏；
3. 退回再进，旧滑杆不复现，126/-70 还在。

用法：
    python tools/ui_probe/probe_xy_pad.py --base http://127.0.0.1:8877
退出码 0 全过，1 有断言失败。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGE = "/editor-single.html"


def rect(page, sel: str):
    box = page.locator(sel).first.bounding_box()
    if box is None:
        raise RuntimeError("%s 没有 bounding_box" % sel)
    return box


def offset_state(page) -> dict:
    return page.evaluate(
        "() => { const x=document.getElementById('uidOffsetX'), y=document.getElementById('uidOffsetY');"
        " const rows=[...document.querySelectorAll('.m-xy-row em')].map(e=>e.textContent);"
        " const rx=x.closest('.ui-dl.row'), ry=y.closest('.ui-dl.row');"
        " return {x:+x.value, y:+y.value, d:rows,"
        " hidden:[getComputedStyle(rx).display, getComputedStyle(ry).display],"
        " inputmode:document.querySelector('.m-xy-in')?.getAttribute('inputmode')}; }"
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8877")
    ap.add_argument("--shots", default="dist/_probe")
    ap.add_argument("--headful", action="store_true")
    args = ap.parse_args()
    shots = Path(args.shots)
    shots.mkdir(parents=True, exist_ok=True)

    fails = []

    def check(name: str, ok: bool, detail: str) -> None:
        print(("  OK   " if ok else "  BAD  ") + name + "  | " + detail)
        if not ok:
            fails.append(name)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.headful)
        ctx = browser.new_context(
            viewport={"width": 390, "height": 844},
            device_scale_factor=2,
        )
        page = ctx.new_page()
        page.goto(args.base + PAGE, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_selector(".m-home-card", state="visible", timeout=20000)
        page.wait_for_timeout(500)

        card = rect(page, ".m-home-card")
        page.mouse.click(card["x"] + 24, card["y"] + 24)
        page.wait_for_selector(".m-tabbar", state="visible", timeout=8000)
        page.wait_for_timeout(900)
        page.locator('.m-tab[data-tab="look"]:visible').first.click()
        page.wait_for_timeout(900)
        rows = page.locator(".m-group-row:visible").filter(has_text="对话框")
        if rows.count() == 0:
            raise RuntimeError("点外观后没有「对话框」分组")
        box = rows.first.bounding_box()
        if box is None:
            raise RuntimeError("对话框分组没有 bounding_box")
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.wait_for_selector(".m-xy-pad", state="visible", timeout=6000)
        page.wait_for_timeout(700)

        first = offset_state(page)
        check("方向盘在、两条旧滑杆行隐藏", first["hidden"] == ["none", "none"], str(first["hidden"]))
        check("数字框能输负号（inputmode 不是 numeric）", first["inputmode"] != "numeric", str(first["inputmode"]))

        pad = rect(page, ".m-xy-pad:visible")
        cx, cy = pad["x"] + pad["width"] / 2, pad["y"] + pad["height"] / 2
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.move(cx + 40, cy - 28, steps=4)
        page.mouse.up()
        page.wait_for_timeout(400)
        moved = offset_state(page)
        check(
            "拖 +40/-28 落到 126/-70，方向写右/上",
            124 <= moved["x"] <= 128
            and -72 <= moved["y"] <= -68
            and "右" in moved["d"][0]
            and "上" in moved["d"][1],
            str(moved),
        )
        page.screenshot(path=str(shots / "m07-xy-pad.png"))

        page.locator(".m-subpage .m-subhead .m-back").first.click()
        page.wait_for_timeout(800)
        rows2 = page.locator(".m-group-row:visible").filter(has_text="对话框")
        if rows2.count() == 0:
            raise RuntimeError("退回后没有「对话框」分组")
        box2 = rows2.first.bounding_box()
        if box2 is None:
            raise RuntimeError("重开时对话框分组没有 bounding_box")
        page.mouse.click(box2["x"] + box2["width"] / 2, box2["y"] + box2["height"] / 2)
        page.wait_for_selector(".m-xy-pad", state="visible", timeout=6000)
        page.wait_for_timeout(500)
        reopen = offset_state(page)
        check(
            "退回再进旧滑杆不复现，126/-70 还在",
            reopen["hidden"] == ["none", "none"] and reopen["x"] == moved["x"] and reopen["y"] == moved["y"],
            str(reopen),
        )

        # 归中：0/0 之后按钮自己灰掉。
        page.locator(".m-xy-reset:visible").first.click()
        page.wait_for_timeout(300)
        reset = offset_state(page)
        off = page.locator(".m-xy-reset:visible").first.is_disabled()
        check("归中回 0/0 且按钮变灰", reset["x"] == 0 and reset["y"] == 0 and off, str(reset) + " disabled=" + str(off))

        ctx.close()
        browser.close()

    print("\n方向盘行为探针：%s" % ("全过" if not fails else "%d 条不符 -> %s" % (len(fails), fails)))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())

