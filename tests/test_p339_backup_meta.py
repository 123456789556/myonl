"""P339：整库 / 单作品备份把素材 meta 带走，导出页能看上次整库备份。

只做静态接线断言：IndexedDB 在 pytest 里没有真环境，恢复行为由
tests/test_p338_asset_probe.py 的 info/restore 契约兜底。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
OFF = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")
EXP = (ROOT / "editor" / "mobile" / "editor_export.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_all_split_carries_meta():
    assert "var out = { assets: {}, audio: {}, movies: {}, meta: {} };" in OFF
    assert "if (v.meta) out.meta[n] = v.meta;" in OFF


def test_lib_backup_and_restore_carry_meta():
    assert "var meta = (s && s.meta) || {};" in OFF
    assert "assets: assets, audio: audio, movies: movies, kinds: kinds, meta: meta" in OFF
    assert "var metas = (lib.meta && typeof lib.meta === \"object\") ? lib.meta : null;" in OFF
    assert "restore(all, kinds, metas)" in OFF


def test_restore_stores_meta():
    assert "restore: function (map, kinds, metas)" in OFF
    assert "var m = (metas && metas[n]) ? metas[n] : null;" in OFF
    assert "st.put({ dataUrl: map[n], kind: k, meta: m }, n)" in OFF


def test_project_backup_carries_meta():
    assert "var out = { assets: {}, audio: {}, movies: {}, kinds: {}, meta: {} };" in EXP
    assert "if (sp && sp.meta && sp.meta[n]) out.meta[n] = sp.meta[n];" in EXP
    assert EXP.count("meta: bag.meta") >= 2, "单作品导出和按名字导出都要带 meta"
    assert EXP.count("meta: obj.meta") >= 2, "单作品和整库合并都要透传 meta"


def test_export_page_shows_last_backup_and_uninstall_boundary():
    assert "myonl:backup:last:v1" in OFF
    assert "myonl:backup:last:v1" in EXP
    assert "上次整库备份：" in EXP
    assert "卸载 App 会清空本机作品，覆盖安装不会；换设备先导出 .json。" in EXP
