# -*- coding: utf-8 -*-
"""P206 导出页：自己的整页，不再是「界面设计中心」里夹的一条。

用户看过 v1.2.30 的导出页：一屏皮肤参数，真正要按的五个动作埋在底下，
原话「导入导出也要好好做，有些界面的设计显然不大好」。

守四件事：
1. 导出是整页：左上 ‹ 返回、标题居中，和垃圾箱/素材/设置同一套骨架；
2. 先把体积摆出来，再让人决定走哪条（单文件 / APK）；
3. 五个动作分两组：发给别人（HTML / APK）、留后路（.gal / .json / 版本历史）；
4. 旧的那条「插进参数页」只作兜底，正常路径不再走它。
"""
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
EXP = (ROOT / "editor" / "mobile" / "editor_export.js").read_text(encoding="utf-8")
OFF = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")
CSS = (ROOT / "editor" / "mobile" / "ui-layout.css").read_text(encoding="utf-8")
HTML = (ROOT / "editor" / "index.html").read_text(encoding="utf-8")
ROUTES = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")
SHELL = (ROOT / "editor" / "editor_shell.js").read_text(encoding="utf-8")


def test_导出页是整页且返回箭头在左():
    assert 'el.className = "m-bin-page m-exp-page";' in EXP
    assert 'id="mExpLeft" aria-label="返回">‹<' in EXP
    assert '<span class="m-bin-title">导出</span>' in EXP
    assert 'id="mExpLeft"' in EXP and "addEventListener" in EXP


def test_先量体积再决定走哪条():
    assert "MYONLAssets.allSplit" in EXP
    # 体积只报数，不是门槛：不再按 30 MB 判「能发 / 该走 APK」；
    # P383 网页版改走 /api/asset-scan，算不出来就整行不显示，不再写占位句。
    assert "素材约 " in EXP
    assert '"体积待算"' not in EXP
    assert "体积不设上限，功能优先" not in EXP
    assert "超过 30 MB，建议走 APK" not in EXP
    assert "超过 30 MB" not in OFF
    assert 'id="mExpSize"' in EXP


def test_五个动作都接上真函数():
    for fn in ("__myonlExportPack", "__myonlExportApk", "__myonlExportGal",
               "__myonlExportLib"):
        assert fn in EXP, fn
    assert "MYONLSnapshotsUI" in EXP
    # 两组：发给别人 / 留后路
    assert "发给别人" in EXP and "给自己留后路" in EXP


def test_正常路径不再插进参数页():
    assert "window.MYONLExport" in OFF and "MYONLExport.open()" in OFF
    # 兜底还在（老壳/老页面还能用），但不能是唯一路径
    assert "injectExportBar" in OFF


def test_手机底栏导出走整页不再开空白UI弹窗():
    """P363 实测：底栏「导出」开 uiDesignModal 后里面只剩占位，整页空白且挡住底栏。"""
    seg = SHELL[SHELL.index('if (which === "export")'):][:600]
    assert "MYONLExport.open" in seg
    assert seg.index("MYONLExport.open") < seg.index("btnUIDesign")
    assert '.m-tab[data-tab="script"]' in EXP, "导出页返回后要把底栏交回剧本"


def test_服务端打开导出页时_网页版与APK走后端而不是静默():
    """gal_offline.js 在带 Python 后端的页面会 return，导出函数全是 undefined。

    P366 实测：浏览器里点「网页版 HTML」只弹一句「还没准备好」，不下载任何文件。
    导出页必须在离线函数缺失时走 /api/export-single、/api/export-web、/api/export-apk。
    """
    assert '/api/export-single' in EXP
    assert '/api/export-web' in EXP and '/api/export-apk' in EXP
    assert 'id === "webzip" && window.__MYONL_OFFLINE' in EXP
    assert "if (serverExport(id)) return;" in EXP
    call = EXP[EXP.index("function call(id)"):][:900]
    assert call.index('window.__myonlExportPack') < call.index("serverExport(id)")
    assert call.index("serverExport(id)") < call.index('id === "proj"')


def test_导出页有样式且能加载():
    assert ".m-exp-row" in CSS and ".m-exp-size" in CSS
    assert "/editor_export.js" in HTML
    assert '"/editor_export.js"' in ROUTES
