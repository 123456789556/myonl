"""画面层特效取样：P481 的噪点 / 旋转拖影，P490 加的星光 / 光晕 / 超空间。

这里只有纯像素活：给一张场景表面，画完还给它，不碰状态机、不碰时间轴。
桌面端由 render_scene 调，测试可以直接喂一张小表面。
后面三种遵循一条硬规矩：**只用加法叠亮，不覆盖原像素**。
普通混合会把底图压暗（P481 的旋转拖影第一版四角发黑就是栽在这儿），
加法最差也只是黑角加 0，原图一个像素都不会丢。

强度语义统一 0~1，只在最后乘一次，不在取样阶段改步长——这样强度 0 与不挂特效完全等价。
"""

from __future__ import annotations

import math
import random

import pygame

NOISE_SEED = 481          # 固定种子：每台机器、每次运行都是同一套颗粒
NOISE_TILE = 128
NOISE_MS = 70             # 每 70ms 换一帧，看着像老电影颗粒在跳

SPARKLE_SEED = 490
SPARKLE_COUNT = 64
GLINT_LEVELS = 4
GLINT_BASE = 32

_cache: dict = {}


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


def draw_roll(scene: pygame.Surface, surf: pygame.Surface | None, strength: float) -> pygame.Surface:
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


def build_sparkles(w: int, h: int, count: int = SPARKLE_COUNT) -> list[tuple]:
    """固定的星光落点：位置、大小倍率、相位、闪速。

    用固定种子是为了「同一句台词，每次跑出来星点在同一处」——随机落点会让
    对照截图没法比对，也会让玩家重看时觉得画面在乱跳。
    """
    rnd = random.Random(SPARKLE_SEED)
    pts = []
    for _ in range(count):
        pts.append((rnd.uniform(w * 0.04, w * 0.96),
                    rnd.uniform(h * 0.04, h * 0.82),
                    rnd.uniform(0.7, 2.6),
                    rnd.uniform(0.0, math.tau),
                    rnd.uniform(0.5, 1.7)))
    return pts


def build_glints(levels: int = GLINT_LEVELS) -> list[pygame.Surface]:
    """四级亮度的十字星芒。亮度做进贴图里，运行时只按相位选一张。

    之所以预烘而不是运行时调 alpha：加法混合不看 alpha，只吃 RGB 值，
    想让星点暗一点只能真把颜色值调低。
    """
    out = []
    half = GLINT_BASE // 2
    for i in range(levels):
        k = (i + 1) / float(levels)
        surf = pygame.Surface((GLINT_BASE, GLINT_BASE))
        surf.fill((0, 0, 0))
        for step in range(half - 1, -1, -1):   # 由外往里画：亮的那几笔最后落笔，否则会被外侧暗笔盖掉中心
            v = int(255 * k * (1.0 - step / float(half)) ** 1.6)
            if v <= 0:
                continue
            c = (v, v, min(255, int(v * 1.06)))
            pygame.draw.line(surf, c, (half - step, half), (half + step, half), 2)
            pygame.draw.line(surf, c, (half, half - step), (half, half + step), 2)
        out.append(surf)
    return out


def _scratch(surf: pygame.Surface | None, size: tuple[int, int]) -> pygame.Surface:
    if surf is None or surf.get_size() != size:
        surf = pygame.Surface(size)
    surf.fill((0, 0, 0))
    return surf


def _weigh(layer: pygame.Surface, strength: float) -> None:
    """把整层按强度压暗。乘灰 = 等比缩 RGB，加法叠上去正好是「强度」那个意思。"""
    k = max(0.0, min(1.0, strength))
    if k >= 0.999:
        return
    v = int(255 * k)
    layer.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)


def draw_sparkle(scene: pygame.Surface, surf: pygame.Surface | None,
                 strength: float, now: int) -> pygame.Surface:
    """星光：一批点按各自相位呼吸，亮的像镜面反光，暗的只剩一点。

    相位用正弦，速度各不相同，整体就不会同起同落——同起同落看着像在闪灯，
    原作那种细碎反光是各自为政的。
    """
    w, h = scene.get_size()
    key = ("sp", w, h)
    if key not in _cache:
        _cache[key] = (build_sparkles(w, h), build_glints())
    pts, glints = _cache[key]
    surf = _scratch(surf, (w, h))
    t = now / 1000.0
    top = len(glints) - 1
    for x, y, scale, phase, speed in pts:
        tw = 0.5 + 0.5 * math.sin(t * 2.6 * speed + phase)
        if tw <= 0.08:
            continue
        idx = min(top, int(tw * (top + 1)))
        size = max(10, int(22 * scale))
        # 小尺寸用最近邻放大：smoothscale 会把星芒中心那点亮度平均摊薄，看着就不亮了
        img = (pygame.transform.scale if size <= 48 else pygame.transform.smoothscale)(glints[idx], (size, size))
        surf.blit(img, (int(x - size / 2), int(y - size / 2)), special_flags=pygame.BLEND_ADD)
    _weigh(surf, strength)
    scene.blit(surf, (0, 0), special_flags=pygame.BLEND_ADD)
    return surf


def _radial(size: int = 72, power: float = 2.0, peak: int = 255,
            hole: float = 0.0, edge: bool = False) -> pygame.Surface:
    """离中心的圆形渐变（小图，用前放大）。

    逐像素算 72×72 只要 5000 次，一次性成本可以忽略；放大交给 smoothscale，
    双线性插值出来的过渡比拿几十个圆去叠干净得多——第一版 flare 的光核
    就是拿实心圆叠的，屏幕上是一块白椭圆的硬边。
    """
    surf = pygame.Surface((size, size))
    surf.fill((0, 0, 0))
    c = (size - 1) / 2.0
    far = c * 1.41421356      # 用对角半径归一：否则四角 d>1 被跳过，遮罩四角是 0，减不到边
    for y in range(size):
        for x in range(size):
            d = math.hypot(x - c, y - c) / far
            if d > 1.0:
                continue
            t = max(0.0, (d - hole) / (1.0 - hole)) if hole else d
            v = int(peak * (t ** power)) if edge else int(peak * (1.0 - t) ** power)
            if v > 0:
                surf.set_at((x, y), (v, v, min(255, int(v * 1.05))))
    return surf


def _flare_layer(w: int, h: int) -> pygame.Surface:
    """光晕层：横向高斯光带 + 一颗软光核。按尺寸烘一次，之后只乘强度。"""
    key = ("flare", w, h)
    if key in _cache:
        return _cache[key]
    surf = pygame.Surface((w, h))
    surf.fill((0, 0, 0))
    cx, cy = w * 0.5, h * 0.36
    for i in range(-14, 15):
        d = abs(i) / 14.0
        band = math.exp(-(d * d) * 6.0)
        bw = int(w * 0.47 * band)
        bh = max(1, int(h * 0.010 * band))
        v = int(120 * band)
        if bw > 2 and v > 1:
            pygame.draw.rect(surf, (v, v, min(255, int(v * 1.08))),
                             pygame.Rect(int(cx - bw), int(cy + i * h * 0.0055), bw * 2, bh))
    glow = _radial(72, power=2.2, peak=255)
    r = max(8, int(h * 0.30))
    surf.blit(pygame.transform.smoothscale(glow, (r * 2, r * 2)), (int(cx - r), int(cy - r)),
              special_flags=pygame.BLEND_ADD)
    _cache[key] = surf
    return surf


def draw_flare(scene: pygame.Surface, surf: pygame.Surface | None,
               strength: float, now: int) -> pygame.Surface:
    """镜头光晕：横着拖出去的一条光带加一颗光核，压暗不压亮，只做加法。"""
    w, h = scene.get_size()
    layer = _flare_layer(w, h)
    k = max(0.0, min(1.0, strength))
    if k <= 0.01:
        return surf if surf is not None else _scratch(surf, (w, h))
    if k < 0.999:
        layer = layer.copy()
        _weigh(layer, k)
    scene.blit(layer, (0, 0), special_flags=pygame.BLEND_ADD)
    return layer


def _barrel_layer(w: int, h: int) -> pygame.Surface:
    """超空间层：一圈从中心射出去的细光条 + 中心一团软光。

    为什么不继续用「放大帧加法叠」：那版画面出现明显重影（钢琴被复制了两次），
    因为每张放大帧都是同一幅画面的缩小版，加法叠加等于把内容叠厚。
    原作那种 hyper 本质是「放射状流光」，直接画放射线更接近，也不会留下重影。
    """
    key = ("barrel", w, h)
    if key in _cache:
        return _cache[key]
    surf = pygame.Surface((w, h))
    surf.fill((0, 0, 0))
    cx, cy = w * 0.5, h * 0.5
    rnd = random.Random(491)
    reach = math.hypot(w, h) * 0.5
    for _ in range(130):
        a = rnd.uniform(0.0, math.tau)
        r0 = reach * rnd.uniform(0.14, 0.30)
        r1 = reach * rnd.uniform(0.55, 1.0)
        v = int(rnd.uniform(45, 155))
        pygame.draw.line(surf, (v, v, min(255, int(v * 1.12))),
                         (cx + math.cos(a) * r0, cy + math.sin(a) * r0 * 0.62),
                         (cx + math.cos(a) * r1, cy + math.sin(a) * r1 * 0.62),
                         rnd.choice((2, 3)))
    glow = _radial(72, power=2.6, peak=110)
    r = max(8, int(h * 0.24))
    surf.blit(pygame.transform.smoothscale(glow, (r * 2, r * 2)), (int(cx - r), int(cy - r)),
              special_flags=pygame.BLEND_ADD)
    _cache[key] = surf
    return surf


def draw_barrel(scene: pygame.Surface, surf: pygame.Surface | None,
                strength: float, now: int) -> pygame.Surface:
    """超空间拉扯：放射流光 + 四角压暗，往中心收的隧道感。"""
    w, h = scene.get_size()
    layer = _barrel_layer(w, h)
    k = max(0.0, min(1.0, strength))
    if k <= 0.01:
        return surf if surf is not None else _scratch(surf, (w, h))
    if k < 0.999:
        layer = layer.copy()
        _weigh(layer, k)
    scene.blit(layer, (0, 0), special_flags=pygame.BLEND_ADD)
    _darken_corners(scene, strength)
    return layer


def _darken_corners(scene: pygame.Surface, strength: float) -> None:
    """四角减光。遮罩是「中心 0、越靠边越深」的椭圆渐变，按尺寸烘一次。

    第一版用几十个椭圆描边叠，描边之间有缝，屏幕上能看见一圈一圈的暗环；
    改成小图逐像素算再放大，就没有环了。
    """
    w, h = scene.get_size()
    key = ("vig", w, h)
    if key not in _cache:
        mask = _radial(72, power=2.0, peak=210, hole=0.55, edge=True)
        _cache[key] = pygame.transform.smoothscale(mask, (w, h))
    mask = _cache[key]
    k = max(0.0, min(1.0, strength))
    if k <= 0.01:
        return
    if k < 0.999:
        mask = mask.copy()
        v = int(255 * k)
        mask.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
    scene.blit(mask, (0, 0), special_flags=pygame.BLEND_RGB_SUB)


EXTRA_KINDS = ("sparkle", "flare", "barrel")


def draw_extra(kind: str, scene: pygame.Surface, surf: pygame.Surface | None,
               strength: float, now: int) -> pygame.Surface:
    """按名字分派，给 render_scene 留一个入口，省得它里面再长三条分支。"""
    if kind == "sparkle":
        return draw_sparkle(scene, surf, strength, now)
    if kind == "flare":
        return draw_flare(scene, surf, strength, now)
    return draw_barrel(scene, surf, strength, now)



