# -*- coding: utf-8 -*-
"""P496：音频链——原作 sound / fade_in / anim:volume 落到引擎里。

背景：引擎的 @music / @sfx 早就能播（桌面 pygame.mixer.music + 网页 Audio），
但原作剧本写给引擎的是三样它读不懂的东西：
  sound('拍肩膀', 0.2)                —— 每条音效自带相对音量
  anim:fade_in(bgm, '爱之梦', 0.5, 3.5) —— 起播时带音量 + 淡入秒数
  anim:volume(bgm, 0.3, 2)            —— 不换曲，只把音量在 2 秒内滑到 0.3
本文件锁四件事：
1. 解析器接受 vol=（0~1 倍率）/ dur=（秒），非法值报错，不让作者写坏值；
2. 运行时把 vol/dur 原样送到渲染层，「~」不污染存档里的曲名；
3. 桌面端的音量补间是插值出来的，不是一步跳到位；
4. 网页端（解析器 + 播放器）同名能力都在，别只做一半。
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

pytestmark = [pytest.mark.unit]

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _src(*parts) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_解析器接受音效与音乐的相对音量():
    from engine import parser
    ins = parser.parse_text("@sfx 拍肩膀 vol=0.2\n@label x\n@end\n")
    assert ins[0]["sound"] == "拍肩膀" and ins[0]["vol"] == 0.2
    ins = parser.parse_text("@music 爱之梦 vol=0.5 fadein=3.5\n@label x\n@end\n")
    assert ins[0]["track"] == "爱之梦"
    assert ins[0]["vol"] == 0.5 and ins[0]["fadein"] == 3.5


def test_解析器接受只改音量不换曲():
    from engine import parser
    ins = parser.parse_text("@music ~ vol=0.3 dur=2\n@label x\n@end\n")
    assert ins[0]["track"] == "~" and ins[0]["vol"] == 0.3 and ins[0]["dur"] == 2


def test_非法音量与乱参报错():
    from engine import parser
    with pytest.raises(parser.GalSyntaxError):
        parser.parse_text("@sfx 拍肩膀 vol=1.5\n@label x\n@end\n")
    with pytest.raises(parser.GalSyntaxError):
        parser.parse_text("@sfx 拍肩膀 0.3\n@label x\n@end\n")
    with pytest.raises(parser.GalSyntaxError):
        parser.parse_text("@music 爱之梦 loud=1\n@label x\n@end\n")


def test_运行时把音量与补间送到渲染层(tmp_path):
    from engine import runtime
    p = tmp_path / "audio.gal"
    p.write_text("@music 爱之梦 vol=0.5 fadein=3.5\n@music ~ vol=0.3 dur=2\n"
                 "@sfx 拍肩膀 vol=0.2\n@label x\n@end\n", encoding="utf-8")
    rt = runtime.Runtime()
    rt.load(str(p))
    ev1 = rt.step()
    assert ev1["type"] == "music" and ev1["vol"] == 0.5 and ev1["fadein"] == 3.5
    ev2 = rt.step()
    assert ev2["type"] == "music" and ev2["track"] == "~" and ev2["dur"] == 2
    assert rt.snapshot()["music"] == "爱之梦", "「~」不能把存档里的曲名写成波浪号"
    ev3 = rt.step()
    assert ev3["type"] == "sfx" and ev3["vol"] == 0.2


class _Ren:
    """音量补间的最小宿主：只带 _now_ms / _audio_ok / _bgm_volume 三样它与逻辑有关的。"""

    from engine.render_media import MediaMixin
    play_sfx = MediaMixin.play_sfx
    play_music = MediaMixin.play_music
    _tween_vol = MediaMixin._tween_vol
    _tick_vol = MediaMixin._tick_vol
    _bgm_volume = lambda self: 0.8  # noqa: E731

    def __init__(self):
        self._audio_ok = False   # 不真的开声卡：只看数字怎么走
        self._music = None
        self._pending_music = None
        self._music_vol = 1.0
        self._vol_tween = None
        self._t = 0.0

    def _now_ms(self):
        return self._t


def test_桌面端音量补间是插值出来的():
    ren = _Ren()
    ren._music, ren._music_vol = "爱之梦", 1.0
    ren._tween_vol(0.3, 2.0)
    ren._t = 1000.0                 # 走一半
    ren._tick_vol()
    assert abs(ren._music_vol - 0.65) < 0.02, "2 秒补间走 1 秒应落到 0.65 附近"
    ren._t = 2000.0                 # 到点
    ren._tick_vol()
    assert abs(ren._music_vol - 0.3) < 1e-6
    assert ren._vol_tween is None, "到点要收摊，别每帧继续算"


def test_桌面端相对音量夹在0到1():
    from engine.render_media import _rel
    assert _rel(None) == 1.0 and _rel("0.4") == 0.4
    assert _rel(1.7) == 1.0 and _rel(-0.2) == 0.0 and _rel("abc") == 1.0


def test_网页端同名能力都在():
    js = _src("engine", "parser.js")
    assert "function audioExt(" in js and "vol 范围 0~1" in js
    assert '["fadein", "fadeout", "vol", "dur"]' in js
    player = _src("web", "myonl-player.js")
    assert "function tweenBgm(" in player
    assert "playMusic(track, fadein, fadeout, vol)" in player
    assert "playSfx(name, vol)" in player
    assert "tweenBgm(ev.vol, ev.dur)" in player
    core = _src("web", "myonl-core.js")
    assert 'track !== "~"' in core, "「~」不能在网页端写进 state.music"
    assert "vol: ins.vol, dur: ins.dur || 0" in core


def test_打包器不把波浪号当素材名():
    """`@music ~`（只改音量）不能让打包器去找一个叫「~」的音频文件。"""
    from engine.webpack import _collect_audio_names
    names = _collect_audio_names([
        {"op": "music", "track": "爱之梦", "vol": 0.5},
        {"op": "music", "track": "~", "vol": 0.3, "dur": 2},
        {"op": "sfx", "sound": "掌声欢呼_1"},
        {"op": "voice", "sound": "~"},
    ])
    assert names == ["爱之梦", "掌声欢呼_1"], names
