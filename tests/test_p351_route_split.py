"""P351：工程 / 预览路由拆分后的架构守卫。"""
from __future__ import annotations

import inspect

import pytest

from engine import editor as editor_mod
from engine import editor_preview_api as preview_api
from engine import project_api

pytestmark = [pytest.mark.unit]


def test_editor_module_no_longer_owns_preview_or_project_handlers():
    src = inspect.getsource(editor_mod)
    for name in ("_check", "_preview", "_complete", "_render",
                 "_home", "_switch_project", "_current_project_root"):
        assert f"def {name}(" not in src, f"editor.py 里仍有 {name}，路由没有拆干净"


def test_preview_handlers_live_in_preview_mixin():
    for name in ("_check", "_preview", "_complete", "_render"):
        assert hasattr(preview_api.PreviewApiMixin, name)
        assert not hasattr(project_api.ProjectApiMixin, name)


def test_project_handlers_live_in_project_mixin():
    for name in ("_home", "_switch_project", "_current_project_root",
                 "_get_orientation", "_set_orientation", "_serve_asset_scan"):
        assert hasattr(project_api.ProjectApiMixin, name)
        assert not hasattr(preview_api.PreviewApiMixin, name)


def test_routes_resolve_to_live_handlers():
    handler = editor_mod._EditorHandler
    assert handler._ROUTES[("POST", "/api/preview")] == "_preview"
    assert handler._ROUTES[("GET", "/api/home")] == "_home"
    assert handler._ROUTES[("POST", "/api/complete")] == "_complete"
    assert handler._ROUTES[("POST", "/api/render")] == "_render"
    assert handler._ROUTES[("POST", "/api/project")] == "_switch_project"
    for method in handler._ROUTES.values():
        assert callable(getattr(handler, method, None)), method


def test_mro_puts_preview_and_project_mixins_before_base():
    names = [c.__name__ for c in editor_mod._EditorHandler.__mro__]
    assert names.index("PreviewApiMixin") < names.index("ProjectApiMixin") < names.index("WebExportMixin")
