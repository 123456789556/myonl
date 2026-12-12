"""MYONL 渲染层 · 场景/转场/镜头（renderer.py 模块化拆分）。

SceneMixin 的方法原样迁自 engine/renderer.py：方法体与签名不变，
经 self 访问实例状态（__init__ 中初始化）与其他 Mixin 方法；
常量与纯函数统一来自 render_utils（engine.renderer 再导出，命名空间不变）。
"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING

import pygame
from .parse_ui import UI_BASE_W
from .render_utils import (
    _scale_to_cover,
    _scale_to_fit,
    CAM_PAN_RATIO,
    CAM_ZOOM_SECONDS,
    CAM_SHAKE_PX,
)

from . import draw_vfx


class SceneMixin:
    """场景/转场/镜头方法集（经多继承组合进 Renderer，见 engine/renderer.py）。"""

    if TYPE_CHECKING:  # pragma: no cover - 仅供 pyright：宿主 Renderer 属性 / 跨 Mixin 方法
        from . import timeline as tlapi

        size: tuple[int, int]
        timeline: tlapi.Timeline
        _screen: pygame.Surface
        _scene: pygame.Surface
        _small_font: pygame.font.Font
        _fade_t0: int | None
        _bg_fade_seconds: float
        _title_font: pygame.font.Font
        _chapter: dict | None
        _ui: dict | None
        _ui_src: object
        _ui_tw: dict | None
        # _painted 是下面的方法，不再声明成属性——重名会遮蔽方法，调用处全报「少参数」。
        # 着色状态按 target 分层存（键是层名）。
        _paint_key: dict; _paint_from: dict
        _paint_cur: dict; _paint_to: dict
        _paint_secs: dict; _paint_t0: dict
        _vfx_key: object
        _vfx_from: float
        _vfx_to: float
        _vfx_cur: float
        _vfx_secs: float
        _vfx_t0: int
        _vfx_kind: str | None
        _noise_tiles: list
        _vfx_surf: pygame.Surface | None

        def _t(self, text: str) -> str: ...
        def _now_ms(self) -> int: ...
        def _reduce_effects(self) -> bool: ...
        def _pacing(self, name: str, default: float) -> float: ...
        def _bg_image(self, name, vertical: bool) -> pygame.Surface | None: ...
        def _bg_focal(self, name) -> tuple[float, float]: ...
        def _load_image(self, name) -> pygame.Surface | None: ...
        def _video_frame(self, video: dict) -> pygame.Surface | None: ...
        def _cached_font_surface(self, font, text, antialias, color) -> pygame.Surface: ...

    def _draw_ending_fade(self, now: int) -> None:
        """⑩ 结尾淡出：0.8s 内 alpha 从 0→255 的全屏黑罩。"""
        t0 = self._ending_fade_t0
        if t0 is None:
            return
        dur = 800
        elapsed = now - t0
        t = min(1.0, elapsed / dur)
        alpha = int(255 * t)
        overlay = pygame.Surface(self.size, pygame.SRCALPHA)
        overlay.fill((0, 0, 0, alpha))
        self._screen.blit(overlay, (0, 0))
        if t >= 1.0:
            self._ending_fade_done = True

    def play_cg(self, name: str | None) -> None:
        """展示一张 CG 全屏图（images/{name}.png 优先，images/cg_{name}.png 兜底），
        点空格/点击关闭。缺失走占位。"""
        if not name:
            self._cg_showing = None
            return
        self._cg_showing = str(name)

    def play_camera(self, kind: str | None, args) -> None:
        """触发镜头动画（pan/zoom/shake/reset）。纯展示层，不进 GameState。

        P30-C-a：动画挂在 Timeline 的 camera 轨上，每帧由 _update_camera 取当前值应用；
        播完停在目标值（pan/zoom 保留偏移，reset 归零，shake 归零）。
        """
        if not kind:
            return
        args = list(args or [])
        now = self._now_ms()
        sx, sy, ss = self._cam_dx, self._cam_dy, self._cam_scale
        meta = {"kind": kind}
        if kind == "pan":
            direction, secs = args[0], float(args[1])
            w, h = self.size
            tx, ty = {
                "左": (-w * CAM_PAN_RATIO, 0.0), "右": (w * CAM_PAN_RATIO, 0.0),
                "上": (0.0, -h * CAM_PAN_RATIO), "下": (0.0, h * CAM_PAN_RATIO),
            }[direction]
            self.timeline.play("camera", secs * 1000,
                               lambda t: (sx + (tx - sx) * t, sy + (ty - sy) * t, ss),
                               t0=now, meta=meta)
        elif kind == "place":
            # P472：绝对机位。x/y 按画幅比例给偏移（0 = 居中），zoom 直接是目标缩放
            fx, fy, to_s, secs = (float(v) for v in (list(args) + [0.6])[:4])
            tx, ty = fx * self.size[0], fy * self.size[1]
            to_s *= 1.0 + 2.0 * max(abs(fx), abs(fy))     # 偏移 1 幅要放大 1+2 幅才够铺满，别露黑边
            self.timeline.play("camera", max(0.1, secs) * 1000,
                               lambda t: (sx + (tx - sx) * t, sy + (ty - sy) * t,
                                          ss + (to_s - ss) * t),
                               t0=now, meta=meta)
        elif kind == "zoom":
            from_s, to_s = float(args[0]), float(args[1])
            self.timeline.play("camera", CAM_ZOOM_SECONDS * 1000,
                               lambda t: (sx, sy, from_s + (to_s - from_s) * t),
                               t0=now, meta=meta)
        elif kind == "shake":
            if self._reduce_effects():
                return  # 低配/玩家要求：跳过震动，不排时间轴
            secs, amp = float(args[0]), float(args[1])
            self.timeline.play("camera", secs * 1000,
                               lambda t: (random.uniform(-1, 1) * CAM_SHAKE_PX * amp * (1.0 - t),
                                          random.uniform(-1, 1) * CAM_SHAKE_PX * amp * (1.0 - t)),
                               t0=now, meta=meta)
            # 震动开始前清零，结束后 _update_camera 归零
            self._shake_dx = 0.0
            self._shake_dy = 0.0
        elif kind == "reset":
            secs = float(args[0])
            self.timeline.play("camera", secs * 1000,
                               lambda t: (sx * (1.0 - t), sy * (1.0 - t),
                                          1.0 + (ss - 1.0) * (1.0 - t)),
                               t0=now, meta=meta)

    def play_fg(self, name, x: int | None = 0, y: int | None = 0,
                alpha: float | None = 1.0) -> None:
        """P30-C-b：设置前景/特效贴图（名称 无/none = 清除）。纯展示层，不进 GameState、不进存档。"""
        if name in (None, "", "无", "none"):
            self._fg = None
            return
        self._fg = {"name": str(name), "x": int(x or 0), "y": int(y or 0),
                    "alpha": 1.0 if alpha is None else float(alpha)}

    def _draw_fg(self, target=None) -> None:
        """画前景层（立绘之上、UI 遮罩之下）。素材缺失静默跳过，不画占位以免糊住画面。"""
        fg = self._fg
        if not fg:
            return
        target = target if target is not None else self._screen
        img = self._load_image(fg["name"])
        if img is None:
            return
        img = self._painted(img, "fg")   # P479：前景层单对象着色
        alpha = fg.get("alpha", 1.0)
        if alpha < 1.0:
            img = img.copy()          # 缓存里的 Surface 不能就地改 alpha
            img.set_alpha(int(255 * max(0.0, alpha)))
        target.blit(img, (fg.get("x", 0), fg.get("y", 0)))

    # ---------------- P480：UI 贴图层（原作 ui_img） ----------------
    def _ui_sync(self, state) -> None:
        """把 state["ui"] 同步成本地显示值。

        只在 state 里那份 dict 换成新对象时才动手（runtime 每条 @ui 都新建一份），
        这样补间过程不会被每帧重置；读档后 state 换了对象也会自然接上。
        """
        spec = state.get("ui") if isinstance(state, dict) else None
        if spec is self._ui_src:
            return
        self._ui_src = spec
        if not spec:
            self._ui = None
            self._ui_tw = None
            return
        cur = self._ui or {}
        to = (float(spec["x"]), float(spec["y"]), float(spec["scale"]), float(spec["alpha"]))
        same = cur.get("name") == spec["name"]
        if same and cur and float(spec.get("secs") or 0) > 0:
            self._ui_tw = {"from": (cur["x"], cur["y"], cur["scale"], cur["alpha"]),
                           "to": to, "secs": float(spec["secs"]), "t0": self._now_ms()}
            self._ui = dict(cur)
            self._ui["name"] = spec["name"]
        else:
            self._ui_tw = None
            self._ui = {"name": spec["name"], "x": to[0], "y": to[1],
                        "scale": to[2], "alpha": to[3]}

    def _ui_now(self):
        """当前 UI 的 (x, y, scale, alpha)；补间走完就地落值，省得每帧重算。"""
        ui = self._ui
        tw = self._ui_tw
        if ui is None: return (0.0, 0.0, 1.0, 1.0)
        if not tw: return (ui["x"], ui["y"], ui["scale"], ui["alpha"])
        p = (self._now_ms() - tw["t0"]) / (tw["secs"] * 1000.0)
        p = 0.0 if p < 0 else (1.0 if p > 1 else p)
        vals = tuple(tw["from"][i] + (tw["to"][i] - tw["from"][i]) * p for i in range(4))
        if p >= 1.0:
            ui.update(x=vals[0], y=vals[1], scale=vals[2], alpha=vals[3])
            self._ui_tw = None
        return vals

    def _draw_ui_layer(self, target=None) -> None:
        """画 UI 贴图层：在场景之上、对话框之下，不跟镜头、不吃 @tint/@blur/@glow。

        坐标口径与 engine/parse_ui.py 一致：1920×1080 设计像素、原点左上、x/y 是图心，
        按画布宽度等比缩放（16:9 时与设计像素 1:1 对齐，竖屏时相当于整体缩到上半屏）。
        """
        ui = self._ui
        if not ui:
            return
        img = self._load_image(ui["name"])
        if img is None:
            return
        img = self._painted(img, "ui_img")   # @paint ui_img 的着色与透明
        x, y, scale, alpha = self._ui_now()
        target = target if target is not None else self._screen
        w, h = target.get_size()
        k = w / UI_BASE_W
        tw = max(1, int(round(img.get_width() * scale * k)))
        th = max(1, int(round(img.get_height() * scale * k)))
        if (tw, th) != img.get_size():
            img = pygame.transform.smoothscale(img, (tw, th))
        if alpha < 1.0:
            img = img.copy()
            img.set_alpha(int(255 * max(0.0, alpha)))
        cx, cy = x * k, y * k
        target.blit(img, (int(round(cx - tw / 2)), int(round(cy - th / 2))))

    def _paint_value(self, target: str):
        """P479/P482：取一个对象当前的着色值 (rgb元组, alpha, mode)；None = 原样不着色。

        对象可以是角色名，也可以是图层名 bg / fg / cg / ui_img。state["paints"] 里没有这个键、
        或淡变已经回到「白 + 不透明」时返回 None，让调用方走零成本快路径。
        secs>0 时从上一档线性过渡到新一档（原作 anim:tint 的 duration）。
        mode 取「目标档」的：淡变过程中从乘法切到加法，中途不混着算。
        """
        paints = getattr(self, "_paints_state", None) or {}
        spec = paints.get(target)
        key = None if spec is None else (tuple(spec.get("color") or ()),
                                         spec.get("alpha"), spec.get("secs"),
                                         spec.get("mode"),
                                         tuple(spec.get("mul") or ()),
                                         spec.get("hold"))
        if self._paint_key.get(target, "init") != key:
            self._paint_key[target] = key
            self._paint_from[target] = self._paint_cur.get(target, ((255, 255, 255), 1.0, "mul"))
            if spec is None:
                self._paint_to[target] = ((255, 255, 255), 1.0, "mul")
                self._paint_secs[target] = 0.0
            else:
                color = tuple(spec.get("color") or (255, 255, 255))
                alpha = spec.get("alpha")
                self._paint_to[target] = (color, 1.0 if alpha is None else float(alpha),
                                          spec.get("mode") or "mul")
                # mix 档的乘法色（不参与淡变：它只决定「乘哪一档」，跳变时人已在上一个色里）
                self._paint_mul_cur = getattr(self, "_paint_mul_cur", {})
                self._paint_mul_cur[target] = spec.get("mul") or None
                self._paint_hold = getattr(self, "_paint_hold", {})
                self._paint_hold[target] = float(spec.get("hold") or 0.0)
                self._paint_secs[target] = float(spec.get("secs") or 0.0)
            self._paint_t0[target] = self._now_ms()
        if target not in self._paint_to:
            return None
        # P482：hold>0 = 只挂这么久，到点当作没着色（原作 vfx(obj,'color',duration,…) 是一次性特效）。
        # 时间从「这一档第一次被看到」起算；读档后特效会按新起点重放一次，比永久挂着更接近原作。
        hold = self._paint_hold.get(target, 0.0)
        if hold > 0 and (self._now_ms() - self._paint_t0.get(target, 0)) >= hold * 1000.0:
            return None
        secs = self._paint_secs.get(target, 0.0)
        if secs <= 0:
            p = 1.0
        else:
            p = (self._now_ms() - self._paint_t0[target]) / (secs * 1000.0)
            p = min(1.0, max(0.0, p))
        (fc, fa, _fm), (tc, ta, tm) = self._paint_from[target], self._paint_to[target]
        color = tuple(int(round(fc[i] + (tc[i] - fc[i]) * p)) for i in range(3))
        alpha = fa + (ta - fa) * p
        self._paint_cur[target] = (color, alpha, tm)
        if tm in ("add", "mix"):
            # 加法 / 混合档：a 到 0 等价于不着色，别拿「白」当空值
            return None if alpha <= 0.004 else (color, alpha, tm)
        if color == (255, 255, 255) and alpha >= 0.999:
            return None
        return (color, alpha, "mul")

    def _painted(self, surf: pygame.Surface, target: str):
        """把 _paint_value 的结果落到一张图上；不需要着色时原样返回（不复制）。"""
        pv = self._paint_value(target)
        if pv is None or surf is None:
            return surf
        color, alpha, mode = pv
        out = surf.copy()
        if mode in ("add", "mix"):
            # 原作 color 着色器 = 像素 × _ColorMul + _ColorAdd，两步都要做：
            # 只做加法人物洗白、只做乘法人物发灰，实测都跟原片对不上。
            mul = getattr(self, "_paint_mul_cur", {}).get(target)
            if mode == "mix" and mul:
                out.fill(tuple(mul), special_flags=pygame.BLEND_RGB_MULT)
            add = tuple(max(0, min(255, int(c * alpha))) for c in color)
            out.fill(add, special_flags=pygame.BLEND_RGB_ADD)
            return out
        if color != (255, 255, 255):
            out.fill(color, special_flags=pygame.BLEND_RGB_MULT)
        if alpha < 1.0:
            out.set_alpha(int(255 * max(0.0, min(1.0, alpha))))
        return out

    def _apply_blur_layer(self, state, now: int) -> None:
        """P473：镜头模糊（@blur，原作 vfx cam lens_blur / gaussian_blur）。

        原作是真实高斯核，这里用「降采样再放大」近似：成本固定、手机端也扛得住，
        强度 1.0 时大约 12 倍降采样，画面糊到只剩色块，和原作过场糊屏观感接近。
        只作用于场景层，对话框与 UI 不受影响（与 @tint 同一口径）。
        """
        blur = state.get("blur") if isinstance(state, dict) else None
        key = None if not blur else (blur.get("strength"), blur.get("secs"))
        if key != self._blur_key:
            self._blur_key = key
            self._blur_from = self._blur_cur
            self._blur_to = float(blur.get("strength") or 0.0) if blur else 0.0
            self._blur_secs = float(blur.get("secs") or 0.0) if blur else 0.0
            self._blur_t0 = now
        if self._blur_secs <= 0:
            p = 1.0
        else:
            p = (now - self._blur_t0) / (self._blur_secs * 1000.0)
            p = min(1.0, max(0.0, p))
        strength = self._blur_from + (self._blur_to - self._blur_from) * p
        self._blur_cur = strength
        if strength <= 0.01:
            return
        w, h = self._scene.get_size()
        k = 1.0 + 11.0 * min(1.0, strength)
        small = pygame.transform.smoothscale(self._scene, (max(1, int(w / k)), max(1, int(h / k))))
        pygame.transform.smoothscale(small, (w, h), self._scene)

    def _apply_vfx_layer(self, state, now: int) -> None:
        """P481：画面层特效（@vfx，原作 vfx noise / roll_lens_blur）。

        noise：一张 128×128 的亮噪点瓦片平铺整屏，按时间换相位，看着是"会跳的颗粒"。
        roll：把当前帧绕中心左右各转一点、低 alpha 叠回去，等效于旋转拖影——
              原作的 roll_lens_blur 是绕镜头轴的径向模糊，二维上最接近的就是这个。
        两类都只作用于场景层，压在 @blur 之后、@glow 之前。
        """
        vfx = state.get("vfx") if isinstance(state, dict) else None
        kind = (vfx or {}).get("kind")
        key = None if not vfx else (kind, vfx.get("strength"), vfx.get("secs"))
        if key != self._vfx_key:
            self._vfx_key = key
            self._vfx_from = self._vfx_cur
            self._vfx_to = float((vfx or {}).get("strength") or 0.0)
            self._vfx_secs = float((vfx or {}).get("secs") or 0.0)
            self._vfx_t0 = now
            if kind:
                self._vfx_kind = kind   # 关掉时保留类型，让强度能淡到 0（否则会瞬间消失）
        if self._vfx_secs <= 0:
            p = 1.0
        else:
            p = (now - self._vfx_t0) / (self._vfx_secs * 1000.0)
            p = min(1.0, max(0.0, p))
        strength = self._vfx_from + (self._vfx_to - self._vfx_from) * p
        self._vfx_cur = strength
        if strength <= 0.01 or not self._vfx_kind:
            return
        if self._reduce_effects():   # 设置里关掉特效时不画（与 @blur/@glow 同一开关）
            return
        if self._vfx_kind == "noise":
            self._vfx_noise(strength, now)
        elif self._vfx_kind == "roll":
            self._vfx_roll(strength)
        elif self._vfx_kind in draw_vfx.EXTRA_KINDS:      # P490：星光 / 光晕 / 超空间
            self._vfx_surf = draw_vfx.draw_extra(
                self._vfx_kind, self._scene, self._vfx_surf, strength, now)

    def _vfx_noise(self, strength: float, now: int) -> None:
        """亮噪点平铺（实现在 engine/draw_vfx.py）。瓦片建一次就复用。"""
        if not self._noise_tiles:
            self._noise_tiles = draw_vfx.build_noise_tiles()
        draw_vfx.draw_noise(self._scene, self._noise_tiles, strength, now)

    def _vfx_roll(self, strength: float) -> None:
        """旋转拖影（实现在 engine/draw_vfx.py）。临时表面也复用。"""
        self._vfx_surf = draw_vfx.draw_roll(self._scene, self._vfx_surf, strength)

    def _apply_tint_layer(self, state, now: int) -> None:
        """P461：全屏调色层（@tint）——先按 gray 去饱和，再叠一层纯色，都只作用于场景层。

        只画在 _scene 上，对话框与 UI 不受影响（原作 mono/masked_saturate 也只管画面）。
        secs>0 时 gray 与 alpha 线性过渡；颜色本身不插值（叠色只有一层，插色反而不像）。
        """
        tint = state.get("tint") if isinstance(state, dict) else None
        key = None if not tint else (tint.get("gray"), tuple(tint.get("color") or ()),
                                     tint.get("alpha"), tint.get("secs"))
        if key != self._tint_key:
            self._tint_key = key
            self._tint_from = dict(self._tint_cur)
            if tint:
                self._tint_to = {"gray": float(tint.get("gray") or 0.0),
                                 "color": tuple(tint.get("color") or ()) or None,
                                 "alpha": float(tint.get("alpha") or 0.0)}
                self._tint_secs = float(tint.get("secs") or 0.0)
            else:
                self._tint_to = {"gray": 0.0, "color": None, "alpha": 0.0}
                self._tint_secs = 0.0
            self._tint_t0 = now
        if self._tint_secs <= 0:
            p = 1.0
        else:
            p = (now - self._tint_t0) / (self._tint_secs * 1000.0)
            p = min(1.0, max(0.0, p))
        gray = self._tint_from["gray"] + (self._tint_to["gray"] - self._tint_from["gray"]) * p
        alpha = self._tint_from["alpha"] + (self._tint_to["alpha"] - self._tint_from["alpha"]) * p
        color = self._tint_to["color"] or self._tint_from["color"]
        self._tint_cur = {"gray": gray, "color": color, "alpha": alpha}
        if gray <= 0.002 and (not color or alpha <= 0.002):
            return
        if gray > 0.002:
            grayed = pygame.transform.grayscale(self._scene)
            grayed.set_alpha(int(255 * min(1.0, gray)))
            self._scene.blit(grayed, (0, 0))
        if color and alpha > 0.002:
            overlay = pygame.Surface(self._scene.get_size())
            overlay.fill(tuple(color))
            overlay.set_alpha(int(255 * min(1.0, alpha)))
            self._scene.blit(overlay, (0, 0))

    def _apply_glow_layer(self, state, now: int) -> None:
        """P475：叠光（@glow，原作 vfx cam mix_add / glow / flare）。

        原作的 mix_add 是往渲染结果上做加法混合，画面整体提亮、发暖，高光处最容易看出来。
        这里用同一招：一张纯色面叠加法混合贴上去，强度 = 叠加强度，色由 color 指定。
        只作用于场景层，压在调色层与模糊层之后（原作的 bloom 也在调色之后）。
        """
        glow = state.get("glow") if isinstance(state, dict) else None
        key = None if not glow else (glow.get("strength"),
                                     tuple(glow.get("color") or ()), glow.get("secs"))
        if key != self._glow_key:
            self._glow_key = key
            self._glow_from = self._glow_cur
            self._glow_to = float(glow.get("strength") or 0.0) if glow else 0.0
            self._glow_color = tuple(glow.get("color") or ()) if glow else ()
            self._glow_secs = float(glow.get("secs") or 0.0) if glow else 0.0
            self._glow_t0 = now
        if self._glow_secs <= 0:
            p = 1.0
        else:
            p = (now - self._glow_t0) / (self._glow_secs * 1000.0)
            p = min(1.0, max(0.0, p))
        strength = self._glow_from + (self._glow_to - self._glow_from) * p
        self._glow_cur = strength
        if strength <= 0.01:
            return
        color = self._glow_color or (255, 244, 214)
        w, h = self._scene.get_size()
        if self._glow_surf is None or self._glow_surf.get_size() != (w, h):
            self._glow_surf = pygame.Surface((w, h)).convert()
        self._glow_surf.fill(tuple(int(c * min(1.0, strength)) for c in color))
        self._scene.blit(self._glow_surf, (0, 0), special_flags=pygame.BLEND_ADD)

    def play_transition(self, kind: str | None, args) -> None:
        """登记待用转场（dissolve/wipe/slide），作用于下一次背景切换。

        P471：带上登记时刻。转场只对「紧接着的那次切景」有效，超过 3 秒还没切景就作废。
        原作里 trans_* 常包着一段演出（先 @anim 再 @bg），两端的间隔偶尔很长；
        老的实现会一直挂着，结果几分钟后某次换景突然从侧面推进来。
        """
        if not kind:
            return
        self._pending_transition = (kind, list(args or []))
        self._pending_transition_t0 = self._now_ms()

    # ---- U12：章节 / 幕间演出卡（黑场 + 标题渐显渐隐）----

    def play_chapter(self, title: str, secs=None) -> None:
        """登记一张章节卡；时长缺省取 pacing.chapter_fade，播完自动消失。"""
        try:
            dur = float(secs) if secs else max(0.6, float(self._pacing("chapter_fade", 0.9)))
        except (TypeError, ValueError):
            dur = 0.9
        self._chapter = {"title": str(title or ""), "t0": self._now_ms(), "dur": dur}

    def play_box(self, hidden, secs=None) -> None:
        """P470：@box hide [secs] / @box show —— 收放对话框。

        secs > 0 时到点自己放回来（对应原作 box_hide_show(秒数)），
        secs 缺省或 0 就一直藏着，等下一句 @box show。
        """
        self._box_hidden = bool(hidden)
        self._box_hide_until = None
        if self._box_hidden:
            try:
                s = float(secs or 0.0)
            except (TypeError, ValueError):
                s = 0.0
            if s > 0:
                self._box_hide_until = self._now_ms() + int(s * 1000)

    def _box_hidden_now(self) -> bool:
        """当前是否该藏对话框；带 secs 的 hide 到点自动失效。"""
        if not getattr(self, "_box_hidden", False):
            return False
        until = getattr(self, "_box_hide_until", None)
        if until is not None and self._now_ms() >= until:
            self._box_hidden = False
            self._box_hide_until = None
            return False
        return True

    def _draw_chapter(self) -> bool:
        """画章节卡；返回 True 表示仍在播（调用方提前返回，本帧不画对话框）。"""
        ch = getattr(self, "_chapter", None)
        if not ch:
            return False
        elapsed = (self._now_ms() - ch["t0"]) / 1000.0
        dur = max(0.4, float(ch["dur"]))
        if elapsed >= dur:
            self._chapter = None
            return False
        fade = min(0.35, dur / 3.0)
        if elapsed < fade:
            k = elapsed / fade
        elif elapsed > dur - fade:
            k = max(0.0, (dur - elapsed) / fade)
        else:
            k = 1.0
        w, h = self.size
        # P469：章节卡自己起黑场。原来直接往上一帧上盖半透明黑，淡入/淡出期间
        # （k<1，实际只盖到 91%）上一句台词会透出来，看着像标题卡下面压着一行字。
        self._screen.fill((0, 0, 0))
        veil = pygame.Surface((w, h), pygame.SRCALPHA)
        veil.fill((0, 0, 0, int(232 * k)))
        self._screen.blit(veil, (0, 0))
        title = ch["title"]
        if title:
            img = self._title_font.render(title, True, (255, 255, 255))
            img.set_alpha(int(255 * k))
            tx = (w - img.get_width()) // 2
            ty = (h - img.get_height()) // 2
            self._screen.blit(img, (tx, ty))
            line_w = min(360, img.get_width() + 80)
            deco = pygame.Surface((line_w, 2), pygame.SRCALPHA)
            deco.fill((255, 255, 255, int(120 * k)))
            self._screen.blit(deco, ((w - line_w) // 2, ty + img.get_height() + 18))
        return True

    # ---- 音乐切换（P26 T3：fadein / fadeout，由 demo 收到 music 事件后调用）----

    def play_bg(self, fadein=None) -> None:
        """P33：@bg fadein=秒 —— 设置下一次背景切换的淡入时长（一次性，缺省回引擎默认 0.3s）。"""
        self._next_bg_fade = None if fadein is None else max(0.0, float(fadein))

    def trigger_ending_fade(self) -> None:
        """⑩ 触发 0.8s 结尾淡出。render 每帧自动推进；淡出完成时 _ending_fade_done=True。"""
        if self._ending_fade_t0 is None:
            self._ending_fade_t0 = self._now_ms()
            self._ending_fade_done = False

    # ==================== ⑮ 全屏切换 ====================

    def _draw_background(self, bg, video=None, target=None) -> None:
        target = target if target is not None else self._screen
        w, h = self.size
        if video:
            img = self._video_frame(video)
            if img is None:
                # 占位：深色渐变（缺帧序列不崩）
                self._draw_bg_placeholder((0, 0, w, h), target)
                return
            scaled = _scale_to_fit(img, w, h)
            target.fill((0, 0, 0))
            target.blit(scaled, ((w - scaled.get_width()) // 2,
                                 (h - scaled.get_height()) // 2))
            return
        if bg is None:
            target.fill((0, 0, 0))
            return
        img = self._bg_image(bg, h > w)
        if img is None:
            # ④ 占位改为深色渐变（画面上不写文件名，开发者侧日志已有）
            self._draw_bg_placeholder((0, 0, w, h), target)
            return
        scaled = _scale_to_cover(img, w, h)
        scaled = self._painted(scaled, "bg")   # P479：背景层单对象着色
        target.fill((0, 0, 0))
        # cover 后图可能比画布大，按锚点决定裁掉哪一边（缺省 0.5 = 居中裁）。
        # 竖窗口配横背景图时，居中裁的正中间，人脸常在两侧 —— 锚点就是为这个存在的。
        fx, fy = self._bg_focal(bg)
        target.blit(scaled, (int((w - scaled.get_width()) * fx),
                             int((h - scaled.get_height()) * fy)))

    def _draw_bg_placeholder(self, rect, target) -> None:
        """④ 背景占位：深色对角线渐变（不写文件名到画面上）。"""
        x0, y0, rw, rh = rect
        # 深紫蓝渐变
        for y in range(rh):
            t = y / max(1, rh - 1)
            c = (int(18 + 32 * t), int(16 + 24 * t), int(45 + 45 * t))
            pygame.draw.line(target, c, (x0, y0 + y), (x0 + rw, y0 + y))

    def _load_cg(self, name):
        """CG 图双查：images/{name}.png 优先（新名），缺失再试 images/cg_{name}.png（旧名兜底）。"""
        img = self._load_image(str(name))
        if img is not None:
            return img
        return self._load_image(f"cg_{name}")

    def _draw_cg(self, name: str, show_hint: bool = True) -> None:
        """CG 全屏展示：images/{name}.png 优先，images/cg_{name}.png 兜底；等比铺满，缺失走渐变占位。

        show_hint=False 时不再画「空格 / 点击 继续」（终幕停留期由收尾引导替代）。
        """
        w, h = self.size
        img = self._load_cg(name)
        self._screen.fill((0, 0, 0))
        if img is None:
            # ④ CG 占位：深色渐变，不写文件名
            self._draw_bg_placeholder((0, 0, w, h), self._screen)
        else:
            scaled = _scale_to_fit(img, w, h)
            scaled = self._painted(scaled, "cg")   # P479：CG 单对象着色
            self._screen.blit(scaled, ((w - scaled.get_width()) // 2,
                                       (h - scaled.get_height()) // 2))
        if show_hint:
            hint = self._cached_font_surface(self._small_font, self._t("空格 / 点击 继续"), True, (200, 200, 200))
            self._screen.blit(hint, ((w - hint.get_width()) // 2, h - 36))

    def _update_camera(self, now: int) -> None:
        """镜头动画推进：取 Timeline camera 轨本帧的值应用到持久偏移/震动偏移。

        按时长线性插值（不按帧数，60/30fps 表现一致）；播完定到目标值并收轨。
        """
        track = self.timeline.track("camera")
        if track is None:
            return
        kind = track.meta.get("kind")
        value = self.timeline.value("camera")
        if value is not None:
            if kind == "shake":
                self._shake_dx, self._shake_dy = value
            else:
                self._cam_dx, self._cam_dy, self._cam_scale = value
        if track.done(now):
            if kind == "shake":
                self._shake_dx = self._shake_dy = 0.0
            elif kind == "reset":
                self._cam_dx = self._cam_dy = 0.0
                self._cam_scale = 1.0
            self.timeline.cancel("camera")

    def _blit_scene_to_screen(self) -> None:
        """把 _scene 经镜头变换（缩放+平移+震动偏移）blit 到 screen；缩放露边用黑色填充。"""
        w, h = self.size
        self._screen.fill((0, 0, 0))
        scale = max(0.01, self._cam_scale)
        if abs(scale - 1.0) > 1e-3:
            sw, sh = max(1, int(w * scale)), max(1, int(h * scale))
            view = pygame.transform.scale(self._scene, (sw, sh))
        else:
            view = self._scene
        x = int((w - view.get_width()) // 2 + self._cam_dx + self._shake_dx)
        y = int((h - view.get_height()) // 2 + self._cam_dy + self._shake_dy)
        self._screen.blit(view, (x, y))

    def _draw_transition(self, now: int) -> None:
        """转场叠加：dissolve 交叉溶解 / wipe 方向擦除 / slide 新画面滑入。播完复位。

        P30-C-a：进度来自 Timeline 的 transition 轨（t 0~1），播完即收轨并清旧画面。
        """
        track = self.timeline.track("transition")
        if track is None or self._trans_old is None:
            return
        kind = track.meta.get("kind")
        args = track.meta.get("args") or []
        t = self.timeline.value("transition") or 0.0
        w, h = self.size
        old, new = self._trans_old, self._screen.copy()
        if kind == "dissolve":
            self._screen.blit(old, (0, 0))
            new.set_alpha(int(255 * t))
            self._screen.blit(new, (0, 0))
        elif kind == "wipe":
            # 旧画面在下，新画面按方向用矩形裁剪逐渐露出
            direction = args[0]
            self._screen.blit(old, (0, 0))
            if direction == "左":
                clip = pygame.Rect(0, 0, int(w * (1.0 - t)), h)  # 从右往左擦
            elif direction == "右":
                clip = pygame.Rect(w - int(w * t), 0, int(w * t), h)
            elif direction == "上":
                clip = pygame.Rect(0, 0, w, int(h * (1.0 - t)))
            else:  # 下
                clip = pygame.Rect(0, h - int(h * t), w, int(h * t))
            if clip.width > 0 and clip.height > 0:
                sub = new.subsurface(clip)
                self._screen.blit(sub, clip.topleft)
        elif kind == "slide":
            # 旧画面在下静止，新画面从指定方向滑入
            direction = args[0]
            self._screen.blit(old, (0, 0))
            dx, dy = {"左": (int(w * (1.0 - t)), 0), "右": (-int(w * (1.0 - t)), 0),
                      "上": (0, int(h * (1.0 - t))), "下": (0, -int(h * (1.0 - t)))}[direction]
            self._screen.blit(new, (dx, dy))
        if track.done(now):
            self.timeline.cancel("transition")
            self._trans_old = None  # 播完复位：下次 bg 切换回默认淡入

    def _draw_fade_overlay(self, now: int) -> None:
        """默认淡入（无 @transition 时的向后兼容行为）：黑→画面，时长随 @bg fadein=（P33，缺省 0.3s）。"""
        if self._fade_t0 is None:
            return
        elapsed = (now - self._fade_t0) / 1000.0
        total = self._bg_fade_seconds
        if elapsed >= total:
            return
        alpha = int(255 * (1.0 - elapsed / total))
        overlay = pygame.Surface(self.size, pygame.SRCALPHA)
        overlay.fill((0, 0, 0, alpha))
        self._screen.blit(overlay, (0, 0))

    # ==================== P35 UI 布局助手 ====================
