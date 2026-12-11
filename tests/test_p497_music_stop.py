"""P497：淡出到停（@music stop）、选项板描边、名字牌去胶带。

这一轮修的是三处「两端不该不一样」：
  1. 原作 anim:fade_out(bgm, 秒) 以前整条跳过，现在引擎有 @music stop fadeout=；
  2. 网页端选择板不描边，只有正文那块有青线；
  3. 网页端名字牌在竖屏多画一条斜胶带，桌面没有。
"""
import os

import pytest

pytestmark = [pytest.mark.unit]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src(*parts) -> str:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_解析器接受停曲():
    from engine import parser
    ins = parser.parse_text("@music stop fadeout=2\n@label x\n@end\n")
    assert ins[0]["track"] == "stop" and ins[0]["fadeout"] == 2


def test_停曲负秒报错():
    from engine import parser
    with pytest.raises(parser.GalSyntaxError):
        parser.parse_text("@music stop fadeout=-1\n@label x\n@end\n")


def test_运行时停曲把音乐状态清空(tmp_path):
    from engine import runtime
    p = tmp_path / "stop.gal"
    p.write_text("@music 爱之梦\n@music stop fadeout=2\n@label x\n@end\n", encoding="utf-8")
    rt = runtime.Runtime()
    rt.load(str(p))
    rt.step()
    assert rt.snapshot()["music"] == "爱之梦"
    ev = rt.step()
    assert ev["type"] == "music" and ev["track"] == "stop" and ev["fadeout"] == 2
    assert rt.snapshot()["music"] is None, "停曲之后状态里不能再留着曲名"


class _Ren:
    """停曲的最小宿主：只要 play_music 与它碰的那几个字段。"""

    from engine.render_media import MediaMixin
    play_music = MediaMixin.play_music
    _tween_vol = MediaMixin._tween_vol
    _tick_vol = MediaMixin._tick_vol
    _bgm_volume = lambda self: 0.8  # noqa: E731

    def __init__(self):
        self._audio_ok = False
        self._music = "爱之梦"
        self._pending_music = {"track": "旧曲", "fadein": None, "due": 0}
        self._music_vol = 0.3
        self._vol_tween = {"from": 1.0, "to": 0.3, "t0": 0, "due": 100}

    def _now_ms(self):
        return 0.0


def test_桌面端停曲会收摊音量补间():
    ren = _Ren()
    ren.play_music("stop", None, 1.5)
    assert ren._music is None, "停曲要把当前曲清掉"
    assert ren._vol_tween is None and ren._pending_music is None, "停曲要收起补间与待切"


def test_网页端停曲与描边与去胶带():
    player = _src("web", "myonl-player.js")
    core = _src("web", "myonl-core.js")
    assert 'key === "stop"' in player, "网页端要认 stop"
    assert "const dead = bgm;" in player and "bgm = null;" in player
    assert "fadeTo(dead, 0, fadeout" in player, "停曲要能淡出到 0"
    assert "state.music = null;" in core, "网页端状态也要清空"
    board = player.split("function drawChoicesBoard")[1].split("function ")[0]
    assert "vis.border && ctx.roundRect" in board, "选择板要跟对话框同口径描边"
    assert "tapeW" not in player and "ctx.rotate(-0.13)" not in player, "名字牌不该再有斜胶带"
