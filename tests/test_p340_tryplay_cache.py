"""P340：连续试玩复用成品，不每次从头重编。

只测接线与否，真跑浏览器见 P340 手工验收：
- 缓存判断必须在 allSplit() 之前，否则素材已经从 IndexedDB 全读了一遍，省不掉大头；
- 素材内容版本号要真的在 add / remove / restore 后加一，否则换图后仍拿旧成品；
- noHtml（网页版 ZIP 要的是 pack，不是 html）不能走缓存，不能把 pack=null 的壳还回去。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GAL = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def _build_seg():
    return GAL.split("function buildPackHtml(")[1].split("window.__myonlBuildPackHtml")[0]


def test_cache_check_runs_before_reading_all_assets():
    seg = _build_seg()
    assert "packCache" in seg
    assert "MYONLAssets.revision()" in seg
    assert seg.index("packCache && packCache.key === cacheKey") < seg.index("MYONLAssets.allSplit()")


def test_nohtml_bypasses_cache_and_keeps_pack():
    seg = _build_seg()
    assert 'var noHtml = !!(opts && opts.noHtml);' in seg
    assert "if (!noHtml && packCache" in seg
    assert "keep.pack = null" in seg


def test_asset_revision_bumps_on_add_remove_restore():
    assert "function bumpAssets()" in GAL
    assert GAL.count("bumpAssets();") >= 3
    assert "revision: function () { return assetsRev; }" in GAL


def test_readme_no_longer_says_every_tryplay_recompiles():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "同一份剧本、素材、设置和方向连着再点，复用上一份" in readme
    assert "每次都会重新编译成品" not in readme
