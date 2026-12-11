"""P487 编辑器的皮肤接口：/api/ui-skin 两个端点。

为什么单独一个文件：editor.py 有 1870 行预算（只许降不许涨），两个端点连注释
三十来行塞进去就破预算；编辑器本来就有 EditorAssetApi / PreviewApi / ReleaseApi
这几个 mixin 的分法，皮肤接口照同一个办法单独成文件。
"""
from __future__ import annotations

import os

from . import uiskins


class SkinApiMixin:
    """成组 UI 皮肤：列清单 / 套用。"""

    # 由 editor.py 的 _ROUTES.update(SkinApiMixin.ROUTES) 并进总路由表
    ROUTES = {("GET", "/api/ui-skin"): "_ui_skin_get",
              ("POST", "/api/ui-skin"): "_ui_skin_apply"}

    def __init_subclass__(cls, **kwargs):
        """宿主类（_EditorHandler）一成型就把两个路由并进它自己的 _ROUTES。

        这样 editor.py 只需要多一行 import，不用多写 attach 调用 —— 那个文件有
        1870 行预算，多两行就红了。
        """
        super().__init_subclass__(**kwargs)
        table = cls.__dict__.get("_ROUTES")
        if isinstance(table, dict):
            table.update(SkinApiMixin.ROUTES)

    def _ui_skin_get(self, parsed=None) -> None:
        """列出全部成组皮肤 + 当前作品套的是哪套（没套过返回空串）。"""
        from .editor import _load_project_config
        cfg = _load_project_config(self._current_project_root())
        current = ""
        if isinstance(cfg, dict):
            raw = cfg.get("ui_skin")
            current = raw.strip() if isinstance(raw, str) else ""
        self._send_json(200, {"ok": True, "current": current, "skins": uiskins.catalog()})

    def _ui_skin_apply(self, parsed=None) -> None:
        """把一套皮肤写进作品 config.json：theme/colors/dialogue 整段换，其余键保留。"""
        data = self._read_json()
        name = str(data.get("name") or "").strip()
        root = self._current_project_root()
        if name not in uiskins.names():
            self._send_json(400, {"ok": False, "message": f"没有这套皮肤：{name or '(空)'}"})
            return
        try:
            uiskins.apply_to_file(root, name)
        except OSError as e:
            self._send_json(400, {"ok": False, "message": f"套用皮肤失败：{e}"})
            return
        self._send_json(200, {"ok": True, "name": name, "label": uiskins.label_of(name),
                              "path": os.path.join(root, "config.json")})