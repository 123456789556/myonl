"""MYONL 渲染层 · 音视频与素材加载（renderer.py 模块化拆分）。

MediaMixin 的方法原样迁自 engine/renderer.py：方法体与签名不变，
经 self 访问实例状态（__init__ 中初始化）与其他 Mixin 方法；
常量与纯函数统一来自 render_utils（engine.renderer 再导出，命名空间不变）。
"""
from __future__ import annotations

import pygame
import os
import sys
from . import data
from . import profiling  # 迭代-01 任务2：真实读盘计时（未开 --profile 时零开销）
from .render_utils import (
    FRAME_WINDOW,
    SFX_CACHE_MAX,
    _FRAME_EXTS,
)
from typing import TYPE_CHECKING, Any


def _rel(vol) -> float:
    """相对音量（倍率）归一化：None/非法 → 1.0，越界夹到 0~1。"""
    if vol is None:
        return 1.0
    try:
        return max(0.0, min(1.0, float(vol)))
    except (TypeError, ValueError):
        return 1.0


class MediaMixin:
    """音视频与素材加载方法集（经多继承组合进 Renderer，见 engine/renderer.py）。"""

    # B1：宿主注入属性 / 其他 Mixin 方法——仅静态检查声明。
    if TYPE_CHECKING:  # pragma: no cover
        config: Any
        settings: Any
        assets_root: Any
        _screen: pygame.Surface
        _audio_ok: Any
        _ui_scale: float  # T10 视觉比例（720p=1.0，1080p=1.5），_ui_int 换算用
        _now_ms: Any
        _voice_channel: Any
        _img_cache: Any
        _img_cache_max: Any
        _img_cache_max_bytes: Any
        _sfx_cache: Any
        _seq_index: Any
        _video_warned: Any
        _load_fonts: Any

    # ---- 设备档位 / 效果降级 / 演出节奏 / UI 取值（配置驱动的通用查询）----

    def _detect_tier(self) -> str:
        """设备档位：settings.quality_tier 显式覆盖 > 自动探测（失败回落 mid）。"""
        override = str(self.settings.get("quality_tier") or "auto").strip().lower()
        if override in ("low", "mid", "high"):
            return override
        try:
            from . import capability
            return capability.detect_spec()["tier"]
        except Exception:  # noqa: BLE001 — 探测失败不影响启动，按 mid 处理
            return "mid"

    def _reduce_effects(self) -> bool:
        """低配或玩家/开发者显式要求时，跳过震动/粒子等重效果。"""
        if getattr(self, "_capability_tier", "mid") == "low":
            return True
        return bool(self.settings.get("reduce_effects", False))

    def _pacing(self, name: str, default: float) -> float:
        """取演出节奏默认值（config.json 的 pacing 段）；非法值回落 default。"""
        return self.config.pacing_value(name, default)

    def _ui_int(self, section: str, key: str, default: int, lo: int | None = None,
               hi: int | None = None, scale: bool = True) -> int:
        """读取 UI 布局整数，非法值回落默认并夹到合理区间（配置写错不崩）。

        scale=True（默认）时按 T10 视觉比例换算成画布像素：配置值仍按 720p 基准书写，
        1080p 下自动 ×1.5；纯计数值 / alpha 等不是长度的参数传 scale=False。
        """
        raw = self.config.ui_value(section, key, default) if section else \
            (self.config.data.get("ui") or {}).get(key, default)
        try:
            val = int(raw)
        except (TypeError, ValueError):
            val = int(default)
        if lo is not None:
            val = max(lo, val)
        if hi is not None:
            val = min(hi, val)
        if scale and self._ui_scale != 1.0:
            val = int(round(val * self._ui_scale))
        return val

    def _ui_str(self, section: str, key: str, default: str) -> str:
        raw = self.config.ui_value(section, key, default)
        return str(raw).strip().lower() if raw is not None else default

    def _hovered(self, rect: pygame.Rect) -> bool:
        """鼠标是否悬停在指定逻辑矩形上（用于「仅 hover 显示边框」的统一交互态）。"""
        pos = getattr(self, "_mouse_pos", None)
        return bool(pos) and rect.collidepoint(pos)

    # ---- M1.5：音量与静音（玩家设置层）----

    def _muted(self) -> bool:
        return bool(self.settings.get("muted", False))

    def _volume_of(self, key: str, default: float) -> float:
        if self._muted():
            return 0.0
        try:
            return max(0.0, min(1.0, float(self.settings.get(key, default))))
        except (TypeError, ValueError):
            return float(default)

    def _bgm_volume(self) -> float:
        return self._volume_of("bgm_volume", 0.7)

    def _sfx_volume(self) -> float:
        return self._volume_of("sfx_volume", 0.8)

    def _voice_volume(self) -> float:
        return self._volume_of("voice_volume", 0.9)

    def play_sfx(self, sound: str | None, vol=None) -> None:
        """播一次音效。由 demo 层收到 sfx 事件后调用。缺失 → 静音不崩。

        P496：原作 sound('拍肩膀', 0.3) 的第二个参数是「本条音效的相对音量」，
        乘在玩家设置的总音量上（静音档照样全哑）。
        """
        if not sound or not self._audio_ok:
            return
        try:
            path = data.resolve_audio(self.assets_root, sound)
        except data.DataError as e:
            print(f"[音频警告] {e}", file=sys.stderr)
            return
        try:
            snd = self._load_sound(path)
            if hasattr(snd, "set_volume"):
                snd.set_volume(self._sfx_volume() * _rel(vol))
            snd.play()
        except pygame.error as e:
            print(f"[音频警告] 音效 “{sound}” 播放失败：{e}", file=sys.stderr)

    # ---- 演出系统：CG / 镜头 / 转场（由 demo 收到对应事件后调用）----

    def play_music(self, track, fadein=None, fadeout=None, vol=None, dur=None) -> None:
        """切曲。fadeout>0 时先让旧曲淡出，到点再加载新曲淡入（缺省=立即切换，旧行为）。

        P496 的两种新写法：
          @music 曲名 vol=0.5 fadein=3.5   —— 起播时就带相对音量
          @music ~ vol=0.3 dur=2           —— 不换曲，音量在该秒数内滑到目标
        """
        raw = track
        stop = isinstance(raw, str) and raw.strip().lower() in ("stop", "无", "none")
        keep = (not stop) and raw in (None, "", "~")  # 「~」= 沿用当前曲，只动音量
        track = None if (stop or keep) else str(raw)
        if stop:
            self._pending_music = None
            self._vol_tween = None
            self._music_vol = 1.0
        if keep and self._music and vol is not None:
            self._tween_vol(vol, dur)
            return
        old = self._music
        self._music = track          # 与 _update_music 缓存对齐，避免每帧重复切歌
        self._pending_music = None   # 新指令取消上一段未完成的待切
        self._vol_tween = None
        self._music_vol = _rel(vol)
        if not self._audio_ok:
            if track is not None:
                print(f"[音频警告] 无音频设备，音乐 “{track}” 静音", file=sys.stderr)
            return
        if fadeout and old is not None:
            try:
                pygame.mixer.music.fadeout(int(float(fadeout) * 1000))
            except pygame.error:
                pass
            else:
                # pygame 音乐是单通道，无法真正交叉淡化：先淡出旧曲，到点再起新曲
                self._pending_music = {"track": track, "fadein": fadein,
                                       "due": self._now_ms() + float(fadeout) * 1000}
                return
        self._start_music(track, fadein)

    def _tween_vol(self, to, dur=None) -> None:
        """把当前曲的相对音量滑到 to。dur 缺省/0 → 立即生效（仍走同一套 tick，别分两条路）。"""
        now = self._now_ms()
        self._vol_tween = {"from": float(self._music_vol), "to": _rel(to),
                           "t0": now, "due": now + max(0.0, float(dur or 0)) * 1000}
        self._tick_vol()

    def _tick_vol(self) -> None:
        tw = self._vol_tween
        if not tw:
            return
        total = tw["due"] - tw.get("t0", tw["due"])
        if total <= 0:
            k = 1.0
        else:
            k = min(1.0, max(0.0, (self._now_ms() - tw["t0"]) / total))
        self._music_vol = tw["from"] + (tw["to"] - tw["from"]) * k
        if self._audio_ok:
            try:
                pygame.mixer.music.set_volume(self._bgm_volume() * self._music_vol)
            except pygame.error:
                pass
        if k >= 1.0:
            self._vol_tween = None

    def _start_music(self, track, fadein=None) -> None:
        """加载并播放（循环）。fadein>0 走 pygame 的 fade_ms 淡入。缺失 → 静音不崩。"""
        if not self._audio_ok:
            return
        try:
            if not track:
                pygame.mixer.music.stop()
                return
            path = data.resolve_audio(self.assets_root, track)
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(self._bgm_volume() * self._music_vol)
            if fadein:
                pygame.mixer.music.play(-1, fade_ms=int(float(fadein) * 1000))
            else:
                pygame.mixer.music.play(-1)  # 循环播放
        except (data.DataError, pygame.error) as e:
            print(f"[音频警告] 音乐 “{track}” 无法播放：{e}", file=sys.stderr)

    def _update_pending_music(self) -> None:
        """淡出到点后执行待切音乐（每帧调用，无待切时是空操作）。P496：顺带推进音量补间。"""
        self._tick_vol()
        p = self._pending_music
        if p is None or self._now_ms() < p["due"]:
            return
        self._pending_music = None
        self._start_music(p["track"], p.get("fadein"))

    # ==================== U10：玩家改键 ====================

    def begin_key_capture(self, key: str | None) -> None:
        """设置页按回车改键：进入捕获态，下一个按键即写入该设置项（None=退出捕获）。"""
        self._key_capture = str(key) if key else None

    def _capture_key_event(self, ev):
        """捕获态下把按键转成 settings_set_key 动作（Esc/Delete/退格 = 恢复默认）。"""
        if not getattr(self, "_key_capture", None) or ev.type != pygame.KEYDOWN:
            return None
        key = self._key_capture
        self._key_capture = None
        if ev.key in (pygame.K_ESCAPE, pygame.K_DELETE, pygame.K_BACKSPACE):
            return {"action": "settings_set_key", "key": key, "code": ""}
        try:
            name = pygame.key.name(ev.key)
        except Exception:  # noqa: BLE001 — 极端键码取不到名字时视为取消
            name = ""
        return {"action": "settings_set_key", "key": key, "code": name}

    def update_settings(self, settings) -> None:
        """demo 修改设置后同步；音量/打字速度下一帧即生效（音乐音量立即调整）。"""
        if not isinstance(settings, dict):
            return
        _font_before = self.settings.get("font_scale")
        self.settings.update(settings)
        # U10：玩家改键后立即重建键位表（不用重启游戏）
        if any(k.startswith("key_") for k in settings):
            from . import config as cfgapi

            self._keymap = cfgapi.keymap(self.config, self.settings)
        # M1.5-B：字号档位切换 → 重建字体（对话/名字/选项/菜单/标题一起变）
        if self.settings.get("font_scale") != _font_before and hasattr(self, "_load_fonts"):
            try:
                self._load_fonts()
            except Exception as e:  # noqa: BLE001 — 换字号失败不应打断游玩
                print(f"[设置警告] 字号重建失败：{e}", file=sys.stderr)
        if self._audio_ok:
            try:
                pygame.mixer.music.set_volume(self._bgm_volume() * self._music_vol)
            except pygame.error:
                pass

    # ==================== ⑩ 结尾淡出 ====================

    def _update_music(self, music) -> None:
        """音乐切换：与缓存不同才动作。缺失 → 静音不崩。"""
        if music == self._music:
            return
        self._music = music
        if not self._audio_ok:
            if music is not None:
                print(f"[音频警告] 无音频设备，音乐 “{music}” 静音", file=sys.stderr)
            return
        try:
            if music is None:
                pygame.mixer.music.stop()
                return
            path = data.resolve_audio(self.assets_root, music)
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(self._bgm_volume() * self._music_vol)
            pygame.mixer.music.play(-1)  # 循环播放
        except (data.DataError, pygame.error) as e:
            print(f"[音频警告] 音乐 “{music}” 无法播放：{e}", file=sys.stderr)

    def _update_voice(self, history) -> None:
        """台词配音：history 末条带 voice 字段且是新的一句 → 专用声道播放。

        voice_enabled 关闭时不播；换句时停掉上一句配音；缺失 → 静音不崩。
        """
        last = history[-1] if history else {}
        key = (len(history), last.get("char"), last.get("text"))
        if key == self._voice_key:
            return
        self._voice_key = key
        self._voice_done_pending = False
        if self._voice_busy():
            try:
                self._voice_channel.stop()
            except pygame.error:
                pass
        voice = last.get("voice")
        if not voice or not self.settings.get("voice_enabled", 1):
            # 无语音 → 唇形时钟回退到共享动画时钟
            self._voice_t0 = None
            self._voice_length = 0.0
            return
        self._play_voice(str(voice))

    def _play_voice(self, name: str) -> None:
        """播放一条配音（audio/{name}.wav/.ogg/.mp3）。缺失/失败 → 中文警告，不崩。"""
        if not self._audio_ok or self._voice_channel is None:
            return
        try:
            path = data.resolve_audio(self.assets_root, name)
        except data.DataError as e:
            print(f"[音频警告] {e}", file=sys.stderr)
            return
        try:
            snd = self._load_sound(path)
            if hasattr(snd, "set_volume"):
                snd.set_volume(self._voice_volume())
            self._voice_channel.play(snd)
            self._voice_done_pending = True
            # 记录语音起始时刻与总时长，供唇形随语音循环
            self._voice_t0 = self._now_ms()
            try:
                self._voice_length = float(snd.get_length())
            except (pygame.error, TypeError, ValueError, AttributeError):
                self._voice_length = 0.0
        except pygame.error as e:
            print(f"[音频警告] 配音 “{name}” 播放失败：{e}", file=sys.stderr)

    def _voice_busy(self) -> bool:
        """配音是否正在播放（语音等待 / 自动推进的判定依据）。"""
        ch = self._voice_channel
        if ch is None:
            return False
        try:
            return bool(ch.get_busy())
        except pygame.error:
            return False

    def _load_sound(self, path: str):
        """音效/配音按需加载 + LRU（上限 SFX_CACHE_MAX 条，超限释放最久未用）。

        素材热重载：同名文件被替换（mtime 变化）时丢弃旧缓存重新读盘。
        """
        cache = self._sfx_cache
        mtimes = getattr(self, "_sfx_mtime", None)
        if mtimes is None:
            mtimes = self._sfx_mtime = {}
        snd = cache.get(path)
        if snd is not None:
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                mtime = None
            if mtime == mtimes.get(path):
                cache.move_to_end(path)
                return snd
            cache.pop(path, None)   # 文件已变 → 重新加载
        with profiling.track_io():
            snd = pygame.mixer.Sound(path)
        try:
            mtimes[path] = os.path.getmtime(path)
        except OSError:
            pass
        cache[path] = snd
        while len(cache) > SFX_CACHE_MAX:
            cache.popitem(last=False)
        return snd

    def _bg_image(self, name, vertical: bool):
        """背景图：竖窗口优先 `images/{name}_p.png`（另一种构图），没有就回退主图。

        约定是可选的 —— 工程里没有 `_p` 文件时行为和以前完全一样。
        """
        if vertical:
            try:
                alt = data.find_variant_image(self.assets_root, str(name))
            except Exception:
                alt = None
            if alt:
                return self._load_image_path(alt)
        return self._load_image(str(name))

    def _bg_focal(self, name):
        """构图锚点 (fx, fy)：0 贴左/上、0.5 居中、1 贴右/下。缺省居中。"""
        raw = None
        cfg = getattr(self, "config", None)
        if cfg is not None and isinstance(getattr(cfg, "data", None), dict):
            raw = cfg.data.get("focal")
        if not isinstance(raw, dict):
            return (0.5, 0.5)
        val = raw.get(str(name))
        if isinstance(val, (list, tuple)) and len(val) == 2:
            try:
                return (min(1.0, max(0.0, float(val[0]))),
                        min(1.0, max(0.0, float(val[1]))))
            except (TypeError, ValueError):
                pass
        return (0.5, 0.5)

    def _load_image(self, name):
        """按名字加载 images/{name}.png；缺失/损坏返回 None（调用方画占位块）。"""
        try:
            path = data.resolve_image(self.assets_root, name)
        except data.DataError:
            return None
        return self._load_image_path(path)

    def _title_cover(self):
        """标题页底图：`images/title_bg` 优先，没有就挑工程里**体积最大**的那张 bg_/cg_。

        返回 `(surface, is_title_bg)`；都找不到时 `(None, False)`（调用方画渐变）。
        和网页包的封面规则一致（`webpack` 也是按文件体积挑最大的 bg/cg），所以同一个
        工程在桌面端和手机端第一眼是同一张图。之前只有 title_bg 一条路，缺图就退成
        "深蓝渐变 + 星尘" —— 那是空包观感，一部作品不该从空包开始。
        结果缓存一次（扫目录 + stat 每张图不必每帧做）。
        """
        cached = getattr(self, "_title_cover_cache", None)
        if cached is not None:
            return cached
        bg = self._load_image("title_bg")
        if bg is not None:
            self._title_cover_cache = (bg, True)
            return self._title_cover_cache
        best, best_size = None, 0
        try:
            names = os.listdir(os.path.join(self.assets_root, "images"))
        except OSError:
            names = []
        # P463：移植作品的背景常是中文名（市中心.png / 酒吧.png），既不含 bg 也不以 cg 开头，
        # 于是永远挑不到封面、退成空包渐变。第二圈兜底：不限命名，只挑体积最大的那张图，
        # 但跳过 title_* 与 layers 子目录里的立绘分件。
        fallback, fallback_size = None, 0
        for fn in names:
            stem = os.path.splitext(fn)[0]
            low = stem.lower()
            path = os.path.join(self.assets_root, "images", fn)
            if os.path.isdir(path) or not fn.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                continue
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            if "title" in low:
                continue
            if size > fallback_size:
                fallback, fallback_size = stem, size
            if "bg" not in low and not low.startswith("cg"):
                continue
            if size > best_size:
                best, best_size = stem, size
        if best is None:
            best = fallback
        surf = self._load_image(best) if best else None
        self._title_cover_cache = (surf, False)
        return self._title_cover_cache

    def _load_image_path(self, path):
        """按需加载 + LRU 缓存：命中只更新热度；超过张数/字节上限释放最久未用。

        正在显示的图片每帧都会被取用（命中即变最新），不会被 LRU 释放。
        素材热重载：同名文件被替换（mtime 变化）时丢弃旧缓存重新读盘。
        """
        cache = self._img_cache
        mtimes = getattr(self, "_img_mtime", None)
        if mtimes is None:
            mtimes = self._img_mtime = {}
        hit = cache.get(path)
        if hit is not None:
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                mtime = None
            if mtime == mtimes.get(path):
                cache.move_to_end(path)
                return hit
            self._evict_image(path)   # 文件已变 → 重新读盘
        try:
            with profiling.track_io():
                img = pygame.image.load(path).convert_alpha()
        except (pygame.error, OSError):
            return None
        try:
            mtimes[path] = os.path.getmtime(path)
        except OSError:
            pass
        cache[path] = img
        self._img_bytes += img.get_width() * img.get_height() * 4
        while cache and (len(cache) > self._img_cache_max
                         or self._img_bytes > self._img_cache_max_bytes):
            _old_path, old_img = cache.popitem(last=False)
            self._img_bytes -= old_img.get_width() * old_img.get_height() * 4
        return img

    def _evict_image(self, path) -> None:
        """从图片缓存移除指定路径（帧序列窗口裁剪用）。"""
        img = self._img_cache.pop(path, None)
        if img is not None:
            self._img_bytes -= img.get_width() * img.get_height() * 4

    def _sequence_index(self, subdir: str, prefix: str) -> list:
        """帧序列索引：images/<subdir>/<prefix>_001.<png|webp> 起连续编号。

        启动/首次用到时只 stat 文件名建索引（不加载内容），结果缓存；
        无帧 → 空列表（调用方走回退逻辑）。
        """
        key = (subdir, prefix)
        cached = self._seq_index.get(key)
        if cached is not None:
            return cached
        base = os.path.join(self.assets_root, "images", subdir)
        frames = []
        n = 1
        while True:
            hit = None
            for ext in _FRAME_EXTS:
                p = os.path.join(base, f"{prefix}_{n:03d}{ext}")
                if os.path.isfile(p):
                    hit = p
                    break
            if hit is None:
                break
            frames.append(hit)
            n += 1
        self._seq_index[key] = frames
        return frames

    def _load_window(self, frames: list, idx: int) -> None:
        """帧序列滑动窗口：驻留当前帧 ±FRAME_WINDOW，窗口外的本序列帧立即释放。

        总帧数任意大（如 1800 帧），内存只占窗口内最多 2*FRAME_WINDOW+1 张。
        """
        total = len(frames)
        if total <= 2 * FRAME_WINDOW + 1:
            keep = set(range(total))
        else:
            keep = {(idx + d) % total for d in range(-FRAME_WINDOW, FRAME_WINDOW + 1)}
        for k in keep:
            self._load_image_path(frames[k])
        keep_paths = {frames[k] for k in keep}
        seq_paths = set(frames)
        for path in list(self._img_cache):
            if path in seq_paths and path not in keep_paths:
                self._evict_image(path)

    def _video_frame(self, video: dict):
        """视频背景当前帧 Surface；无帧序列返回 None（调用方画占位）。"""
        name = str(video.get("name") or "")
        # P131：真视频文件（movie_file=True）桌面 SDL 端不解码。按静态背景兜底：
        # 有同名首帧就用它当封面，没有就返回 None 保持当前背景；不抛异常、不卡推进。
        if video.get("movie_file"):
            if name not in self._video_warned:
                self._video_warned.add(name)
                print(f"[提示] 真视频 “{name}” 在电脑端预览不解码，导出成品能播",
                      file=sys.stderr)
            frames = self._sequence_index("videos", name)
            if frames:
                self._load_window(frames, 0)
                return self._load_image_path(frames[0])
            return None
        try:
            fps = int(video.get("fps") or 30)
        except (TypeError, ValueError):
            fps = 30
        if fps <= 0:
            fps = 30
        frames = self._sequence_index("videos", name)
        if not frames:
            if name not in self._video_warned:
                self._video_warned.add(name)
                print(f"[资源警告] 视频 “{name}” 没有帧序列："
                      f"images/videos/{name}_001.png 起按 %03d 连续编号", file=sys.stderr)
            return None
        key = (name, fps)
        if key != self._video_key:
            self._video_key = key
            self._video_t0 = self._now_ms()
        idx = int((self._now_ms() - self._video_t0) / 1000.0 * fps) % len(frames)
        self._load_window(frames, idx)
        return self._load_image_path(frames[idx])
