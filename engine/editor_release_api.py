"""发行出口：可迁移包、单文件、APK、打包任务（P349 从 editor.py 拆出）。

路由仍登记在 editor.py 的 _ROUTES；本 mixin 只提供处理体。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import uuid
import zipfile
from typing import TYPE_CHECKING, Any, Callable
from urllib.parse import parse_qs, quote, unquote

from . import packaging
from .editor_project import _safe_within

if TYPE_CHECKING:
    from .editor import EditorApp


class ReleaseApiMixin:
    # 宿主契约：运行时由 _EditorHandler 提供，这里只给类型检查看。
    app: EditorApp
    _read_json: Callable[[], dict[str, Any]]
    _send_json: Callable[[int, dict[str, Any]], None]
    _current_project_root: Callable[[], str]
    send_response: Callable[..., None]
    send_header: Callable[[str, str], None]
    end_headers: Callable[[], None]
    wfile: Any

    def _export_portable(self, parsed=None) -> None:
        """P56：把当前工程导成「别的引擎能吃的文件」（Ren'Py 工程 / 通用 JSON）。

        这是防锁死的一层：作者随时可以把剧本+素材带走，不被 MYONL 自己的播放器绑住。
        body 里 engine=renpy|json|both，默认 both。
        """
        import zipfile

        from . import portable as portable_mod

        data = self._read_json()
        root = str(getattr(self.app, "project_root", "") or "")
        if not root or not os.path.isdir(root):
            self._send_json(400, {"ok": False, "message": "还没打开工程，无法导出"})
            return
        engine = str(data.get("engine") or "both").strip().lower()
        if engine not in ("renpy", "json", "both"):
            self._send_json(400, {"ok": False, "message": "engine 只能是 renpy / json / both"})
            return
        pack_root_fn = getattr(self.app, "pack_root", None)
        if not callable(pack_root_fn):
            self._send_json(500, {"ok": False, "message": "编辑器没有发行根，无法导出"})
            return
        folder = os.path.basename(os.path.normpath(root))
        out = os.path.join(str(pack_root_fn()), "dist", "portable", folder)
        try:
            res = portable_mod.build_portable(root, out, engine=engine)
        except Exception as e:   # noqa: BLE001 — 统一回一句人话
            self._send_json(500, {"ok": False, "message": f"导出可迁移包失败：{e}"})
            return

        items = []
        for stat in res["stats"]:
            zip_path = os.path.join(str(pack_root_fn()), "dist", "portable",
                                    f"{folder}-{stat['engine']}.zip")
            if os.path.isfile(zip_path):
                os.remove(zip_path)
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for base, _dirs, files in os.walk(stat["out"]):
                    for name in files:
                        full = os.path.join(base, name)
                        arc = os.path.join(folder + "-" + stat["engine"],
                                           os.path.relpath(full, stat["out"]))
                        zf.write(full, arc.replace(os.sep, "/"))
            items.append({
                "engine": stat["engine"],
                "out": stat["out"],
                "zip": zip_path,
                "zip_mb": round(os.path.getsize(zip_path) / (1024 * 1024), 2),
                "instructions": stat["instructions"],
                "images": stat["images"],
                "missing": stat["missing"],
                "unsupported": stat["unsupported"],
                "url": "/portable-file/" + f"{folder}-{stat['engine']}.zip",
            })
        self._send_json(200, {"ok": True, "out": res["out"], "items": items})

    def _serve_portable_file(self, path: str) -> None:
        """下载导出的可迁移包 zip（只有 dist/portable 下的 *.zip 放行）。"""
        rel = unquote(path[len("/portable-file/"):])
        pack_root_fn = getattr(self.app, "pack_root", None)
        base = os.path.join(str(pack_root_fn()) if callable(pack_root_fn) else "",
                            "dist", "portable")
        try:
            target = _safe_within(base, rel)
        except ValueError:
            self._send_json(400, {"error": "下载路径不合法"})
            return
        if not target.lower().endswith(".zip") or not os.path.isfile(target):
            self._send_json(404, {"error": "可迁移包不存在，先点一次「导出可迁移包」"})
            return
        try:
            with open(target, "rb") as f:
                body = f.read()
        except OSError as e:
            self._send_json(500, {"error": f"读导出包失败：{e}"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(len(body)))
        # 中文文件名走 RFC 5987，直接塞进 filename= 会被浏览器截成空串
        self.send_header("Content-Disposition",
                         "attachment; filename*=UTF-8''" +
                         quote(os.path.basename(target), safe=""))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _export_single(self, parsed=None) -> None:
        """P61：导出一个 .html 单文件游戏（图片内嵌、播放器内联）。

        分目录的网页包发不了、手机上点不开；单文件版可以用手机浏览器直接打开，
        也能当作品发出去——这是「做完能交出去」的形态。
        """
        from . import webpack as webpack_mod

        data = self._read_json()
        root = str(getattr(self.app, "project_root", "") or "")
        if not root or not os.path.isdir(root):
            self._send_json(400, {"ok": False, "message": "还没打开工程，无法导出"})
            return
        pack_root_fn = getattr(self.app, "pack_root", None)
        if not callable(pack_root_fn):
            self._send_json(500, {"ok": False, "message": "编辑器没有发行根，无法导出"})
            return
        folder = os.path.basename(os.path.normpath(root))
        out = os.path.join(str(pack_root_fn()), "dist", "single", folder + ".html")
        title = str(data.get("title") or "").strip()
        try:
            stat = webpack_mod.build_single(root, out, title=title)
        except Exception as e:   # noqa: BLE001 — 统一回一句人话
            self._send_json(500, {"ok": False, "message": f"导出单文件失败：{e}"})
            return
        self._send_json(200, {
            "ok": True,
            "out": stat["out"],
            "url": "/single-file/" + folder + ".html",
            "kb": round(stat["bytes"] / 1024),
            "instructions": stat["instructions"],
            "images": stat["images"],
            "audio": stat.get("audio", 0),
            "saved_kb": round(stat.get("saved", 0) / 1024),
            "missing": stat["missing"],
            # P130：build_single 早就在算体积告警（40 MB / 80 MB 两档），
            # 但这两个字段一直没往接口递 —— 作者导出完看到"导出成功"就走人，
            # 手机上打开卡半天根本不知道为什么。现在原样透传，前端负责显示。
            "file_mb": stat.get("file_mb", 0),
            "file_warning": stat.get("file_warning", ""),
            "file_warning_level": stat.get("file_warning_level", ""),
        })

    def _export_apk(self, parsed=None) -> None:
        """把当前工程打成一个能直接装的 APK。

        原理一句话：模板 APK 里 `assets/game.html` 就是作品本体，换掉它、再按
        同一张证书重签 v2，装到手机上就是新作品。这也是 Yop2D 那种「手机端一键出包」
        的真实机制——不需要在手机上跑 Android 构建链。

        需要 Java 来做 RSA 签名（沿 apksig 官方库，手写 v2 字节流试过，容易错）。
        """
        import subprocess
        import zipfile

        from . import webpack as webpack_mod

        data = self._read_json()
        root = str(getattr(self.app, "project_root", "") or "")
        if not root or not os.path.isdir(root):
            self._send_json(400, {"ok": False, "message": "还没打开工程，无法导出"})
            return
        pack_root_fn = getattr(self.app, "pack_root", None)
        if not callable(pack_root_fn):
            self._send_json(500, {"ok": False, "message": "编辑器没有发行根，无法导出"})
            return
        base = str(pack_root_fn())
        folder = os.path.basename(os.path.normpath(root))
        single = os.path.join(base, "dist", "single", folder + ".html")
        title = str(data.get("title") or "").strip() or folder
        try:
            webpack_mod.build_single(root, single, title=title)
        except Exception as e:   # noqa: BLE001 — 统一回一句人话
            self._send_json(500, {"ok": False, "message": f"导不出单文件，APK 也就打不了：{e}"})
            return

        # 电脑这条 APK 是把单文件塞进模板包，整份要先进内存再重签。
        # 2 GB 以上不试了：内存和签名时间都不可控，直说改走网页版 ZIP。
        from . import size_policy
        single_bytes = os.path.getsize(single) if os.path.isfile(single) else 0
        if single_bytes > size_policy.MOBILE_APK_MAX:
            self._send_json(400, {
                "ok": False,
                "message": f"这一份 {size_policy.human(single_bytes)}，超过手机包 2 GB 上限。"
                           f"改导「网页版 ZIP」（电脑上到 10 GB 都能跑），或者分章再打 APK。",
            })
            return

        template = os.path.join(base, "android", "template.apk")
        signer = os.path.join(base, "tools", "vendor", "uber-apk-signer.jar")
        keystore = os.path.join(base, "android", "keystore", "myonl-test.p12")
        for path, what in ((template, "模板 APK"), (signer, "签名器"), (keystore, "签名证书")):
            if not os.path.isfile(path):
                self._send_json(400, {
                    "ok": False,
                    "message": f"缺{what}：{os.path.relpath(path, base)}",
                })
                return

        java = shutil.which("java") or ""
        if not java:
            jh = os.environ.get("JAVA_HOME", "")
            cand = os.path.join(jh, "bin", "java.exe" if os.name == "nt" else "java")
            java = cand if jh and os.path.isfile(cand) else ""
        if not java:
            self._send_json(400, {
                "ok": False,
                "need_java": True,
                "message": "这台电脑没有 Java，打不了 APK。装一个 JRE 17+ 就行"
                           "（zip 版解压后把 bin 加进 PATH）：https://adoptium.net",
            })
            return

        out_dir = os.path.join(base, "dist", "apk")
        os.makedirs(out_dir, exist_ok=True)
        unsigned = os.path.join(out_dir, "wip-unsigned.apk")
        final = os.path.join(out_dir, folder + ".apk")
        try:
            payload = open(single, "rb").read()
            with zipfile.ZipFile(template) as zin, zipfile.ZipFile(unsigned, "w") as zout:
                for item in zin.infolist():
                    blob = (payload if item.filename == "assets/game.html"
                            else zin.read(item.filename))
                    info = zipfile.ZipInfo(item.filename, date_time=item.date_time)
                    info.compress_type = item.compress_type
                    info.external_attr = item.external_attr
                    info.internal_attr = item.internal_attr
                    info.create_system = item.create_system
                    zout.writestr(info, blob)

            # 密码从环境变量读；没设就用本地测试证书的默认口令
            ks_pass = os.environ.get("MYONL_STORE_PASS", "").strip() or "myonl-apk-2026"
            proc = subprocess.run(
                [java, "-jar", signer, "--apks", unsigned,
                 "--ks", keystore, "--ksAlias", "myonl",
                 "--ksPass", ks_pass, "--ksKeyPass", ks_pass,
                 "--allowResign", "--skipZipAlign", "--out", out_dir],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=180,
            )
            log = (proc.stdout or "") + (proc.stderr or "")
            if "signature verified" not in log:
                self._send_json(500, {
                    "ok": False,
                    "message": "重签没过（Java 那边报错）：" + log[-600:],
                })
                return
            produced = [p for p in os.listdir(out_dir) if p.endswith("-signed.apk")]
            if not produced:
                self._send_json(500, {"ok": False, "message": "重签跑完了，但没找到产物"})
                return
            if os.path.exists(final):
                os.remove(final)
            os.replace(os.path.join(out_dir, produced[0]), final)
        except subprocess.TimeoutExpired:
            self._send_json(500, {"ok": False, "message": "签名超时（180 秒没跑完）"})
            return
        finally:
            if os.path.exists(unsigned):
                try:
                    os.remove(unsigned)
                except OSError:
                    pass

        size = os.path.getsize(final)
        self._send_json(200, {
            "ok": True,
            "out": final,
            "url": "/apk-file/" + folder + ".apk",
            "mb": round(size / 1048576, 2),
            "message": "打好了。传到手机上点开就能装，第一次会问一次「未知来源」。",
        })

    def _serve_single_file(self, path: str) -> None:
        """下载/预览单文件游戏：/single-file/<名字>.html"""
        rel = path[len("/single-file/"):]
        pack_root_fn = getattr(self.app, "pack_root", None)
        base = os.path.join(str(pack_root_fn()) if callable(pack_root_fn) else "", "dist", "single")
        try:
            target = _safe_within(base, unquote(rel))
        except ValueError:
            self._send_json(400, {"error": "路径不合法"})
            return
        if not os.path.isfile(target):
            self._send_json(404, {"error": "还没有这个单文件，先点一次「导出单文件」"})
            return
        try:
            with open(target, "rb") as f:
                body = f.read()
        except OSError as e:
            self._send_json(500, {"error": f"读文件失败：{e}"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_apk_file(self, path: str) -> None:
        """下载 APK：/apk-file/<名字>.apk"""
        rel = path[len("/apk-file/"):]
        pack_root_fn = getattr(self.app, "pack_root", None)
        base = os.path.join(str(pack_root_fn()) if callable(pack_root_fn) else "", "dist", "apk")
        try:
            target = _safe_within(base, unquote(rel))
        except ValueError:
            self._send_json(400, {"error": "路径不合法"})
            return
        if not os.path.isfile(target):
            self._send_json(404, {"error": "还没有这个 APK，先点一次「打成 APK」"})
            return
        try:
            with open(target, "rb") as f:
                body = f.read()
        except OSError as e:
            self._send_json(500, {"error": f"读文件失败：{e}"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.android.package-archive")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition",
                         f'attachment; filename="{quote(rel)}"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_template_apk(self) -> None:
        """把模板 APK 递给前端，让它在浏览器里自己换壳 + 签 v2。"""
        pack_root_fn = getattr(self.app, "pack_root", None)
        base = str(pack_root_fn()) if callable(pack_root_fn) else ""
        target = os.path.join(base, "android", "template.apk")
        if not os.path.isfile(target):
            self._send_json(404, {"error": "缺模板 APK：android/template.apk"})
            return
        body = open(target, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.android.package-archive")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_signkey(self) -> None:
        """签名材料（私钥 + 证书 + 公钥）。只在本机生成、不进版本库（P476），缺了就按 hint 跑 export_signkey。
        """
        pack_root_fn = getattr(self.app, "pack_root", None)
        base = str(pack_root_fn()) if callable(pack_root_fn) else ""
        target = os.path.join(base, "editor", "signkey.json")
        if not os.path.isfile(target):
            self._send_json(404, {
                "error": "缺签名材料：editor/signkey.json",
                "hint": "跑一次 python tools/export_signkey.py 生成",
            })
            return
        body = open(target, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _pack_target(self, folder):
        """把前端传来的项目文件夹解析为 games/ 内的安全绝对路径。"""
        games = self.app.pack_games_dir()
        if not isinstance(folder, str) or not folder.strip():
            return None, "请选择一个游戏项目"
        if os.sep in folder or "/" in folder:
            return None, "项目标识不合法（只允许文件夹名）"
        target = _safe_within(games, folder.strip())
        if not os.path.isdir(target):
            return None, f"游戏项目不存在：{folder}"
        if not os.path.isfile(os.path.join(target, "script.gal")):
            return None, f"项目缺少 script.gal：{folder}"
        return target, ""

    def _pack_projects(self, parsed=None) -> None:
        games = self.app.pack_games_dir()
        root = self.app.pack_root()
        rows = packaging.list_projects(games, root=root)
        for row in rows:
            row["history"] = packaging.project_history(
                os.path.join(games, row["folder"]), root)
        self._send_json(200, {
            "ok": True,
            "games_dir": games,
            "current": os.path.basename(self.app.project_root),
            "projects": rows,
        })

    def _pack_profile_get(self, parsed=None) -> None:
        qs = parse_qs(parsed.query) if parsed else {}
        folder = (qs.get("project") or [""])[0]
        target, err = self._pack_target(folder)
        if err or target is None:
            self._send_json(400, {"ok": False, "message": err})
            return
        profile = packaging.load_profile(target)
        if not profile:
            # 旧项目/新项目未建档：给出可直接编辑的默认档案
            profile = {
                "game_name": folder,
                "version": "1.0.0",
                "icon": "icon.png",
                "publisher": {"name": "", "account_id": "", "channel": "", "contact": ""},
                "description": "",
                "release_notes": "",
            }
        errors = packaging.validate_profile(profile, target)
        self._send_json(200, {
            "ok": True,
            "folder": folder,
            "path": os.path.join(target, packaging.PROFILE_NAME),
            "profile": profile,
            "errors": errors,
            "history": packaging.project_history(target, self.app.pack_root()),
        })

    def _pack_profile_save(self, parsed=None) -> None:
        data = self._read_json()
        folder = data.get("project")
        target, err = self._pack_target(folder)
        if err or target is None:
            self._send_json(400, {"ok": False, "message": err})
            return
        profile = data.get("profile")
        if not isinstance(profile, dict):
            self._send_json(400, {"ok": False, "message": "profile 必须是对象"})
            return
        packaging.save_profile(target, profile)
        errors = packaging.validate_profile(profile, target)
        self._send_json(200, {
            "ok": True,
            "message": "打包配置已保存" if not errors else "已保存；仍有必填项待完善",
            "errors": errors,
            "path": os.path.join(target, packaging.PROFILE_NAME),
        })

    def _pack_version(self, parsed=None) -> None:
        qs = parse_qs(parsed.query) if parsed else {}
        folder = (qs.get("project") or [""])[0]
        bump = (qs.get("bump") or ["patch"])[0]
        target, err = self._pack_target(folder)
        if err or target is None:
            self._send_json(400, {"ok": False, "message": err})
            return
        try:
            version = packaging.next_version(target, bump, self.app.pack_root())
        except packaging.PackProfileError as e:
            self._send_json(400, {"ok": False, "message": str(e)})
            return
        self._send_json(200, {"ok": True, "version": version})

    def _pack_build(self, parsed=None) -> None:
        data = self._read_json()
        target, err = self._pack_target(data.get("project"))
        if err or target is None:
            self._send_json(400, {"ok": False, "message": err})
            return
        bump = data.get("bump") or None
        version = data.get("version") or None
        if bump and bump not in ("patch", "minor", "major"):
            self._send_json(400, {"ok": False, "message": "版本递增方式不合法"})
            return
        if bump and version:
            self._send_json(400, {"ok": False, "message": "固定版本号与版本递增不能同时使用"})
            return
        # 先把前端编辑后的档案落盘，再校验；缺项立即返回，不启动构建
        profile = packaging.load_profile(target)
        if not profile:
            self._send_json(400, {"ok": False, "message": "打包配置不存在或格式不合法"})
            return
        incoming = data.get("profile")
        if isinstance(incoming, dict):
            for key in ("game_name", "version", "icon", "description", "release_notes"):
                if key in incoming:
                    profile[key] = incoming[key]
            pub_in = incoming.get("publisher")
            if isinstance(pub_in, dict):
                raw_pub = profile.get("publisher")
                pub: dict = raw_pub if isinstance(raw_pub, dict) else {}
                for key in ("name", "account_id", "channel", "contact"):
                    if key in pub_in:
                        pub[key] = pub_in[key]
                profile["publisher"] = pub
        packaging.save_profile(target, profile)
        errors = packaging.validate_profile(profile, target)
        if errors:
            self._send_json(400, {"ok": False, "message": "打包配置不完整", "errors": errors})
            return

        job_id = uuid.uuid4().hex[:12]
        job = {
            "id": job_id,
            "project": data.get("project"),
            "status": "running",
            "message": "打包任务已启动，正在准备……",
            "started_at": packaging._now_iso(),
            "finished_at": "",
            "result": None,
            "error": "",
        }
        with self.app.pack_jobs_lock:
            # 只保留最近 30 个任务，避免长时间运行内存膨胀
            if len(self.app.pack_jobs) > 30:
                for old in list(self.app.pack_jobs)[:len(self.app.pack_jobs) - 30]:
                    self.app.pack_jobs.pop(old, None)
            self.app.pack_jobs[job_id] = job

        root = self.app.pack_root()
        app = self.app

        def worker() -> None:
            if not app.pack_build_lock.acquire(blocking=False):
                with app.pack_jobs_lock:
                    job["message"] = "等待上一个打包任务完成……"
                app.pack_build_lock.acquire()
            try:
                with app.pack_jobs_lock:
                    job["message"] = "正在调用 PyInstaller 构建（可能需要数分钟）……"
                result = packaging.pack_project(
                    target, version=version, bump=bump, root=root,
                )
                with app.pack_jobs_lock:
                    job.update(status="ok", message="打包完成", result=result,
                               finished_at=packaging._now_iso())
            except Exception as e:  # noqa: BLE001 - 后台线程必须兜底，错误回传前端
                with app.pack_jobs_lock:
                    job.update(status="failed", message=f"打包失败：{e}", error=str(e),
                               finished_at=packaging._now_iso())
            finally:
                app.pack_build_lock.release()

        threading.Thread(target=worker, daemon=True, name=f"pack-{job_id}").start()
        self._send_json(200, {"ok": True, "job_id": job_id, "message": job["message"]})

    def _pack_status(self, parsed=None) -> None:
        qs = parse_qs(parsed.query) if parsed else {}
        job_id = (qs.get("id") or [""])[0]
        with self.app.pack_jobs_lock:
            job = self.app.pack_jobs.get(job_id)
            snapshot = json.loads(json.dumps(job)) if job else None
        if snapshot is None:
            self._send_json(404, {"ok": False, "message": "打包任务不存在"})
            return
        self._send_json(200, {"ok": True, "job": snapshot})

