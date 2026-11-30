from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EDITOR = (ROOT / "engine" / "editor.py").read_text(encoding="utf-8")
ASSET = ROOT / "engine" / "editor_asset_api.py"
RELEASE = ROOT / "engine" / "editor_release_api.py"

pytestmark = [pytest.mark.unit]


def test_editor_split_keeps_route_table_and_service_under_budget():
    assert ASSET.is_file()
    assert RELEASE.is_file()
    assert len(EDITOR.splitlines()) < 2400
    assert 'class _EditorHandler(AssetApiMixin, ReleaseApiMixin' in EDITOR


def test_asset_and_release_modules_own_the_handlers():
    asset = ASSET.read_text(encoding="utf-8")
    release = RELEASE.read_text(encoding="utf-8")
    for name in ("_get_assets", "_get_asset", "_import_asset", "_import_url"):
        assert f"def {name}(" in asset
    for name in ("_export_portable", "_export_apk", "_pack_build", "_pack_status"):
        assert f"def {name}(" in release

