"""P341：素材备注只属于作者，不参与成品。

守四件事：
- 备注写在 meta.note，读详情时能看见；
- setNote 只改字符，不碰 dataUrl，也不 bumpAssets（不该触发试玩重编）；
- 留空保存就是删备注（prompt 必须 allowEmpty）；
- 手机详情有「改备注」入口。
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GAL = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")
TRASH = (ROOT / "editor" / "mobile" / "editor_trash.js").read_text(encoding="utf-8")
DIALOG = (ROOT / "editor" / "mobile" / "editor_dialog.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_info_exposes_note_and_setnote_writes_meta():
    assert 'note: m.note || ""' in GAL
    assert "setNote: function (name, note)" in GAL
    seg = GAL.split("setNote: function (name, note)")[1].split("thumbOf:")[0]
    assert "v.meta.note" in seg
    assert "bumpAssets" not in seg


def test_mobile_detail_shows_and_edits_note():
    assert '"备注：" + (m.note || "无")' in TRASH
    assert 'ok: "改备注"' in TRASH
    assert "left: true" in TRASH
    assert "allowEmpty: true" in TRASH
    assert "showDetail(n);" in TRASH


def test_detail_card_narrow_and_left_aligned():
    assert "width:min(298px,100%)" in DIALOG
    assert ".m-dlg-card.left .m-dlg-m{text-align:left}" in DIALOG
    assert 'cfg.left ? " left"' in DIALOG


def test_prompt_allows_empty_for_note_clear():
    assert "allowEmpty: o.allowEmpty" in DIALOG
    assert "if (!v && !cfg.allowEmpty)" in DIALOG
