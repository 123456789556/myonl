# -*- coding: utf-8 -*-
"""P117 手机端素材链路：静态守住几个关键实现，退回去就红。"""
from pathlib import Path

import pytest
from tests._editor_css import editor_css_text

ROOT = Path(__file__).resolve().parents[1]
OFF = (ROOT / "editor" / "gal_offline.js").read_text(encoding="utf-8")
CSS = editor_css_text()
MAIN = (ROOT / "editor" / "editor_main.js").read_text(encoding="utf-8")
HOME_JS = (ROOT / "editor" / "mobile" / "editor_home.js").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_有素材库对象且走_IndexedDB():
    assert "window.MYONLAssets" in OFF
    assert "indexedDB" in OFF
    assert "myonl-assets" in OFF
    # 名字索引单独放 localStorage，否则同步的 /api/assets 答不上来
    assert "myonl:assets:index:v1" in OFF


def test_图片入库不缩_另存缩略图给列表用():
    # P184b：原图原样存（缩了画质就永久没了），另存 240 边小图只给列表显示
    assert "MAX_SIDE" not in OFF and "shrinkImage" not in OFF
    assert "function readDataUrl" in OFF
    assert "window.MYONLThumb.inspect" in OFF
    assert "thumbOf" in OFF


def test_电脑端导入不在入口缩图():
    # 电脑端也不做有损处理，压缩留给导出口（engine/webpack.py 的 _shrink_image）
    assert "MYONLShrink" not in MAIN
    assert "prepFile" not in MAIN


def test_素材接口报真名字不再回空数组():
    seg = OFF.split('ROUTES["GET /api/assets"]')[1][:400]
    assert "idxRead()" in seg
    assert "images: []" not in seg


def test_素材真图有单独取图分支():
    assert "/api/asset/images/" in OFF
    assert "dataUrlToResponse" in OFF


def test_成品导出带上素材():
    # P201 把「编成品」抽成 buildPackHtml（试玩层与导出共用一条构建），守卫跟着搬过去。
    # 守的还是同一件事：成品里必须真的带素材，不能传空。
    seg = OFF.split("function buildPackHtml(")[1].split("window.__myonlBuildPackHtml")[0]
    assert "MYONLAssets.allSplit()" in seg
    assert "assets: assets" in seg
    assert "audio: audio" in seg
    # 传空的老写法（buildPack 两个参数都是空）不许再回来
    assert "assets: {}, audio: {}, videos" not in seg
    # 导出必须走那条共用构建，不能偷偷回到自己拼一份
    assert "buildPackHtml(p)" in OFF.split("window.__myonlExportPack = function")[1][:600]


def test_素材分图片和音频两类():
    assert 'KIND_KEY = "myonl:assets:kind:v1"' in OFF
    assert 'out.audio[n] = v.dataUrl' in OFF
    # 音频原样存，不走压缩链路（压了只掉质量不掉体积）
    assert "function audioDataUrl(file)" in OFF


def test_接口把图片和音频分开报():
    seg = OFF.split('ROUTES["GET /api/assets"]')[1][:520]
    assert "audio: auds" in seg
    assert "images: imgs" in seg


def test_投递区能拖也能点():
    assert 'drop.addEventListener("drop"' in OFF
    assert "MAX_FILES = 20" in OFF
    assert "MAX_BYTES = 24 * 1024 * 1024" in OFF
    assert "image/*,audio/*" in OFF          # 图片和音频都要能选（后面还接了 video / 字体）
    # 两个入口得各有名字：只写一句"点这里"没人知道能选相册
    assert "从相册选图" in OFF and "导入本地文件" in OFF
    # 多选里混进不能收的类型，进度不能卡在「导入中」
    assert "done + failed" in OFF


def test_素材缩略图地址会被换成真数据():
    assert "fixAssetImages" in OFF
    assert 'img[src*="/api/asset/images/"]' in OFF


def test_素材面板层级抬到详情页之上():
    # 基础 z 只有 80，被场景详情页盖住 → 手机上点「素材」像没反应
    assert ".main.mobile-asset-open .asset-pane { z-index: 460" in CSS


def test_设置页是整页二级页不是抽屉():
    # P205：用户要「左上 ‹ 回去」那一层，设置也改成整页；抽屉的 on 类不再用
    seg = HOME_JS.split("openSettings")[1][:900]
    assert 'm-bin-page m-set-page' in seg
    assert 'id="mSetLeft"' in seg
    assert "m-set-sheet on" not in seg
    assert "transform: none !important" in CSS


def test_素材刷新入口暴露给了离线内核():
    assert "window.__refreshAssets = refreshAssets" in MAIN
