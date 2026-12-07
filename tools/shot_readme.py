"""重截 README 展示图（当前界面，一次性生成全部引用到的文件）。

用法：
    py -3 tools/shot_readme.py
    py -3 tools/shot_readme.py <试玩页 html 路径>   # 默认 dist/_shot/newbie_demo_shot.html
前置：本机 8877 端口有编辑器的静态服务（dist/web 目录）；截图用本机 Edge。
输出：docs/images/ 下 README 引用的 8 张图，文件名与正文一致，链接不会断。
"""
from __future__ import annotations

import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "images"
URL = "http://127.0.0.1:8877/editor-single.html"
PLAYER = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "_shot" / "newbie_demo_shot.html"

BG = (11, 16, 32)
FG = (210, 220, 235)
FONT = r"C:\Windows\Fonts\msyh.ttc"


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT, size)


def _label(im: Image.Image, text: str, size: int = 22) -> Image.Image:
    """在截图下方加一条深色说明，不裁原图。"""
    pad = 10
    cap = 42
    canvas = Image.new("RGB", (im.width, im.height + cap + pad), BG)
    canvas.paste(im, (0, 0))
    d = ImageDraw.Draw(canvas)
    d.text((12, im.height + 8), text, font=_font(size), fill=FG)
    return canvas


def _paste_row(images: list[Image.Image], labels: list[str], out: pathlib.Path) -> None:
    gap = 24
    pad = 24
    cap = 42
    width = sum(i.width for i in images) + gap * (len(images) - 1) + pad * 2
    height = max(i.height for i in images) + cap + pad * 2
    canvas = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(canvas)
    x = pad
    for im, text in zip(images, labels):
        y = pad + (max(i.height for i in images) - im.height) // 2
        canvas.paste(im, (x, y))
        d.text((x + 10, height - cap - pad + 4), text, font=_font(22), fill=FG)
        x += im.width + gap
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, optimize=True)
    print(f"{out.relative_to(ROOT)}  {out.stat().st_size} bytes")


def _home(browser, w: int, h: int, storage: str | None = None) -> Image.Image:
    pg = browser.new_page(viewport={"width": w, "height": h}, has_touch=True, is_mobile=w < 900)
    if storage:
        pg.add_init_script(storage)
    pg.goto(URL, wait_until="load")
    pg.wait_for_timeout(1200)
    shot = OUT / "preview" / f"readme-home-{w}x{h}.png"
    shot.parent.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(shot))
    pg.close()
    return Image.open(shot).convert("RGB")


def _open_editor(browser, w: int, h: int, storage: str | None = None):
    pg = browser.new_page(viewport={"width": w, "height": h}, has_touch=True, is_mobile=w < 900)
    if storage:
        pg.add_init_script(storage)
    pg.goto(URL, wait_until="load")
    pg.wait_for_timeout(1100)
    pg.locator(".m-home-card").first.click()
    pg.wait_for_timeout(850)
    # 宽屏会先落到作品概览，窄屏直接进剧本页；两种都统一点「继续编辑」进入
    if pg.get_by_text("继续编辑").count():
        pg.get_by_text("继续编辑").first.click()
        pg.wait_for_timeout(900)
    return pg


def _edit_shot(browser, w: int, h: int, storage: str | None, out_name: str, tab: str = "script") -> None:
    pg = _open_editor(browser, w, h, storage)
    try:
        pg.click(f'.m-tab[data-tab="{tab}"]', timeout=4000)
    except Exception:
        pass
    pg.wait_for_timeout(900)
    out = OUT / out_name
    pg.screenshot(path=str(out))
    pg.close()
    print(f"{out.relative_to(ROOT)}  {out.stat().st_size} bytes")


def _player_shots(browser) -> None:
    pg = browser.new_page(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    pg.goto(PLAYER.as_uri(), wait_until="load")
    pg.wait_for_timeout(1100)
    # 首次设置：跳过（坐标入口在画布里，文字不是 DOM，不能按 text 找）
    pg.mouse.click(60, 533)
    pg.wait_for_timeout(800)
    # 章节标题 → 第一段画面；标题浮层淡出要等够，别截到半透明大字
    pg.mouse.click(195, 600)
    pg.wait_for_timeout(3200)
    game = OUT / "m-game.jpg"
    pg.screenshot(path=str(game), type="jpeg", quality=88)
    print(f"{game.relative_to(ROOT)}  {game.stat().st_size} bytes")
    pg.mouse.click(349, 26)
    pg.wait_for_timeout(800)
    menu = OUT / "m-menu.jpg"
    pg.screenshot(path=str(menu), type="jpeg", quality=88)
    print(f"{menu.relative_to(ROOT)}  {menu.stat().st_size} bytes")
    pg.close()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)

        # 1) 竖屏四档：当前首页
        sizes = [(360, 800), (390, 844), (412, 915), (360, 640)]
        imgs = [_home(browser, w, h) for w, h in sizes]
        _paste_row(imgs, [f"{w}×{h}" for w, h in sizes], OUT / "showcase-portrait.png")

        # 2) 横屏两档：800×360 / 1024×768 首页
        land = [(800, 360), (1024, 768)]
        imgs = [_home(browser, w, h) for w, h in land]
        _paste_row(imgs, [f"{w}×{h}" for w, h in land], OUT / "showcase-landscape.png")

        # 3) 1024×768：剧本页；两侧栏略收，给正文表单留出完整按钮
        _edit_shot(browser, 1024, 768,
                   "localStorage.setItem('myonl:off:railW:v1','180');"
                   "localStorage.setItem('myonl:off:prevW:v1','170');",
                   "showcase-landscape-script.png")

        # 4) 1024×768：默认宽度下的分叉流程，节点和缩略图都看得清
        _edit_shot(browser, 1024, 768, None, "showcase-landscape-flow.png")

        # 5) 844×390：列表
        _edit_shot(browser, 844, 390, "localStorage.setItem('myonl:off:sceneView:v1','list');",
                   "showcase-landscape-list.png")

        # 6) 390×844：浅色 / 深色首页并排
        light = _home(browser, 390, 844, "localStorage.setItem('gal_editor_theme','light');")
        dark = _home(browser, 390, 844, "localStorage.setItem('gal_editor_theme','dark');")
        _paste_row([light, dark], ["浅色 · 电子书纸", "深色 · 终端"], OUT / "showcase-theme.png")

        # 9) 手机成品：游戏画面 / 菜单
        _player_shots(browser)
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
