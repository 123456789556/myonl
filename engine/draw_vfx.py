"""P481/P482 的两个画面特效取样：亮噪点、旋转拖影（从 render_scene.py 搬出来）。

搬出来的原因：render_scene.py 有 700 行上限，加完 @vfx 后到了 759。
这两个函数本来就是纯像素活、不碰任何状态机，做成「给一张表面、返回一张叠加层」
的纯函数最省事，桌面端不用改逻辑，测试也能直接调。
"""

from __future__ import annotations

import random

import pygame

NOISE_SEED = 481          # 固定种子：每台机器、每次运行都是同一套颗粒
NOISE_TILE = 128
NOISE_MS = 70             # 每 70ms 换一帧，看着像老电影颗粒在跳


def build_noise_tiles(count: int = 4) -> list[pygame.Surface]:
    """一套亮噪点瓦片：黑底上撒亮点，用加法平铺到画面上。"""
    rnd = random.Random(NOISE_SEED)
    tiles = []
    for _ in range(count):
        tile = pygame.Surface((NOISE_TILE, NOISE_TILE))
        tile.fill((0, 0, 0))
        for _ in range(240):
            x, y = rnd.randrange(NOISE_TILE), rnd.randrange(NOISE_TILE)
            v = rnd.randrange(90, 200)
            tile.set_at((x, y), (v, v, v))
        tiles.append(tile)
    return tiles


def draw_noise(scene: pygame.Surface, tiles: list[pygame.Surface],
               strength: float, now: int) -> None:
    """把噪点瓦片按强度加上去。强度只改 alpha，不重算像素（手机端也不卡）。"""
    if not tiles:
        return
    alpha = int(90 * min(1.0, strength))
    if alpha <= 0:
        return
    tile = tiles[(now // NOISE_MS) % len(tiles)]
    tile.set_alpha(alpha)
    w, h = scene.get_size()
    for y in range(0, h, NOISE_TILE):
        for x in range(0, w, NOISE_TILE):
            scene.blit(tile, (x, y), special_flags=pygame.BLEND_ADD)


def draw_roll(scene: pygame.Surface, surf: pygame.Surface, strength: float) -> pygame.Surface:
    """旋转拖影：整帧按四个角度各转一次，缩到 1/3 算，再用加法叠回。

    这里必须用加法（BLEND_ADD）而不是普通混合：普通混合等于拿旋转副本盖住原图，
    黑底会把整幅画面压暗（0.3 那一档实测明显发灰）；加法只加不减，
    原图像素一点不少，旋转露出的黑角加 0 也看不出来（第一版四角发黑就是这么来的）。

    surf 是调用方缓存的同尺寸临时表面，传进来复用，避免每帧新建。
    """
    w, h = scene.get_size()
    if surf is None or surf.get_size() != (w, h):
        surf = pygame.Surface((w, h))
    surf.fill((0, 0, 0))
    sw, sh = max(1, w // 3), max(1, h // 3)
    small = pygame.transform.smoothscale(scene, (sw, sh))
    angle = 1.0 + 9.0 * min(1.0, strength)
    alpha = int(min(34, 8 + 24 * min(1.0, strength)))
    for sign in (-1.0, -0.5, 0.5, 1.0):
        rot = pygame.transform.rotozoom(small, sign * angle, 1.0)
        rw, rh = rot.get_size()
        crop = pygame.Rect((rw - sw) // 2, (rh - sh) // 2, sw, sh).clip(rot.get_rect())
        if crop.width < 4 or crop.height < 4:
            continue
        back = pygame.transform.smoothscale(rot.subsurface(crop), (w, h))
        back.set_alpha(alpha)
        surf.blit(back, (0, 0))
    scene.blit(surf, (0, 0), special_flags=pygame.BLEND_ADD)
    return surf