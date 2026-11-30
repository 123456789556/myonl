"""P361：Python/混合模式首页「素材」不再死入口。

8765 后端没有 window.MYONLAssets（那是手机端独立素材库的全局），
旧逻辑直接 toast「素材库没加载」。现在回落到当前工程的素材页：
先退出工作台，再点手机底栏「素材」；没有底栏的桌面布局才直接开抽屉。
"""

from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "editor" / "editor_main.js"
TRASH = ROOT / "editor" / "mobile" / "editor_trash.js"
HOME = ROOT / "editor" / "mobile" / "editor_home.js"


def test_open_project_assets_global_and_mobile_tab() -> None:
    main = MAIN.read_text(encoding="utf-8")
    assert "window.__myonlOpenProjectAssets" in main
    assert 'm-tab[data-tab="assets"]' in main
    assert "setTimeout(() => t.click(), 0)" in main


def test_home_assets_falls_back_before_toast() -> None:
    trash = TRASH.read_text(encoding="utf-8")
    line = next(x for x in trash.splitlines() if "window.__myonlOpenProjectAssets" in x)
    assert "toast(" in line
    assert line.index("window.__myonlOpenProjectAssets") < line.index("toast(")


def test_enter_editor_is_exposed_before_home_dismiss() -> None:
    home = HOME.read_text(encoding="utf-8")
    assert "} window.__myonlEnterEditor = enterEditor;" in home
