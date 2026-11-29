/* P330：手机/平板上的多剧本文件。
 *
 * 作品不再只有一份 text。每个作品有 files（文件名 → 正文），active 是正在编辑的，
 * root 固定是 script.gal：预览、导出、打 APK 都从 root 开始，遇到 @include 就地展开。
 * 老作品没有 files 时按当前 text 补一份 script.gal，不丢正文。
 */
(function () {
  "use strict";
  var ROOT = "script.gal";

  function libProj() {
    try { return window.__myonlLib && window.__myonlLib.read ? window.__myonlLib.read() : null; }
    catch (e) { return null; }
  }

  function project(p) {
    if (p) return p;
    var lib = libProj();
    if (!lib) return null;
    for (var i = 0; i < (lib.projects || []).length; i++) {
      if (lib.projects[i].name === lib.current) return lib.projects[i];
    }
    return (lib.projects || [])[0] || null;
  }

  // 只补缺，不覆盖已经在编辑的 text —— 用户刚敲的字还在 textarea 里，没落进 files。
  function ensure(p) {
    p = project(p);
    if (!p) return null;
    if (!p.files || typeof p.files !== "object") {
      p.files = {};
      p.files[ROOT] = String(p.text || "");
      p.active = ROOT;
    }
    if (typeof p.files[ROOT] !== "string") p.files[ROOT] = String(p.text || "");
    if (!p.root) p.root = ROOT;
    if (!p.active || typeof p.files[p.active] !== "string") {
      p.active = p.root && typeof p.files[p.root] === "string" ? p.root : ROOT;
      p.text = p.files[p.active];
    }
    return p;
  }

  function saveActive(p) {
    p = ensure(p);
    if (!p) return null;
    p.files[p.active] = String(p.text == null ? "" : p.text);
    return p;
  }

  function persist(p) {
    p = project(p);
    if (!p) return;
    p.mtime = Math.round(Date.now() / 1000);
    var lib = libProj();
    if (!lib) return;
    // 传进来的 p 可能来自上一份读出来的库；写之前按名字并回当前库，别改到孤儿对象。
    var cur = (lib.projects || []).filter(function (x) { return x && x.name === p.name; })[0];
    if (cur && cur !== p) {
      cur.text = p.text; cur.files = p.files; cur.active = p.active;
      cur.root = p.root; cur.mtime = p.mtime;
      p = cur;
    }
    if (window.__myonlLib) window.__myonlLib.write(lib);
  }

  function list(p) {
    p = ensure(p);
    if (!p) return [];
    var names = Object.keys(p.files);
    names.sort(function (a, b) {
      if (a === ROOT) return -1;
      if (b === ROOT) return 1;
      return a.localeCompare(b, "zh");
    });
    return names;
  }

  function switchTo(p, name) {
    p = ensure(p);
    if (!p || typeof p.files[name] !== "string") return false;
    saveActive(p);
    p.active = name;
    p.text = p.files[name];
    persist(p);
    return true;
  }

  function activeName(p) {
    p = ensure(p);
    return p ? p.active : "";
  }

  function applyEditorText(p, text) {
    p = ensure(p);
    if (!p) return null;
    p.text = String(text == null ? "" : text);
    p.files[p.active] = p.text;
    return p;
  }

  function validName(name) {
    name = String(name || "").trim();
    if (!name) return "";
    if (!/\.gal$/i.test(name)) name += ".gal";
    if (/[\\/]/.test(name) || name === "." || name === "..") return "";
    if (name.length > 80) return "";
    return name;
  }

  function add(p, name, text) {
    p = ensure(p);
    if (!p) return { ok: false, message: "没有正在编辑的作品" };
    name = validName(name);
    if (!name) return { ok: false, message: "文件名不合法" };
    if (p.files[name] != null) return { ok: false, message: "已经有同名文件了" };
    saveActive(p);
    p.files[name] = String(text == null ? "# " + name.replace(/\.gal$/i, "") + "\n" : text);
    p.active = name;
    p.text = p.files[name];
    persist(p);
    return { ok: true, name: name };
  }

  function rename(p, from, to) {
    p = ensure(p);
    if (!p) return { ok: false, message: "没有正在编辑的作品" };
    if (from === ROOT) return { ok: false, message: "主剧本 script.gal 不能改名" };
    if (typeof p.files[from] !== "string") return { ok: false, message: "没有这个文件" };
    to = validName(to);
    if (!to) return { ok: false, message: "文件名不合法" };
    if (to === ROOT || p.files[to] != null) return { ok: false, message: "已经有同名文件了" };
    saveActive(p);
    Object.keys(p.files).forEach(function (fname) {
      var lines = String(p.files[fname] || "").split("\n"), changed = false;
      lines.forEach(function (line, i) {
        var raw = includeName(line);
        if (raw && includeTarget(p, raw) === from) { lines[i] = line.replace(raw, to); changed = true; }
      });
      if (changed) p.files[fname] = lines.join("\n");
    });
    p.files[to] = p.files[from];
    delete p.files[from];
    if (p.active === from) p.active = to;
    p.text = p.files[p.active];
    persist(p);
    return { ok: true, name: to };
  }

  function remove(p, name) {
    p = ensure(p);
    if (!p) return { ok: false, message: "没有正在编辑的作品" };
    if (name === ROOT) return { ok: false, message: "主剧本 script.gal 不能删除" };
    if (typeof p.files[name] !== "string") return { ok: false, message: "没有这个文件" };
    if (Object.keys(p.files).length <= 1) return { ok: false, message: "至少保留一个剧本文件" };
    saveActive(p);
    unlink(p, name);
    delete p.files[name];
    if (p.active === name) p.active = ROOT;
    p.text = p.files[p.active];
    persist(p);
    return { ok: true };
  }

  function includeTarget(p, raw) {
    var name = String(raw || "").replace(/^["']|["']$/g, "").replace(/\\/g, "/").replace(/^\.\//, "");
    if (!name) return "";
    if (name.indexOf("../") === 0 || name.indexOf("/") === 0) return "";
    if (typeof p.files[name] === "string") return name;
    var keys = Object.keys(p.files);
    for (var i = 0; i < keys.length; i++) if (keys[i].split("/").pop() === name.split("/").pop()) return keys[i];
    return "";
  }

  function includeName(line) {
    var m = /^\s*@include\s+(.+?)\s*$/.exec(String(line || "").split("#")[0]);
    return m ? m[1].replace(/^["']|["']$/g, "").replace(/\\/g, "/").replace(/^\.\//, "") : "";
  }

  function linked(p, name) {
    p = ensure(p);
    if (!p || name === p.root) return false;
    var lines = String(p.files[p.root] || "").split("\n");
    return lines.some(function (line) {
      var raw = includeName(line);
      return raw && includeTarget(p, raw) === name;
    });
  }

  // 把文件接到主剧本：插在最后一个顶层 @end 之前；没有 @end 就放末尾。
  function link(p, name) {
    p = ensure(p);
    if (!p || typeof p.files[name] !== "string") return { ok: false, message: "没有这个文件" };
    if (name === p.root) return { ok: false, message: "主剧本不用接入自己" };
    if (linked(p, name)) return { ok: true, changed: false };
    saveActive(p);
    var root = p.root || ROOT;
    var lines = String(p.files[root] || "").split("\n");
    var at = -1;
    for (var i = lines.length - 1; i >= 0; i--) {
      if (/^\s*@end\b/.test(lines[i])) { at = i; break; }
    }
    var inc = "@include " + name;
    if (at >= 0) lines.splice(at, 0, inc);
    else {
      while (lines.length && !lines[lines.length - 1].trim()) lines.pop();
      lines.push(inc);
    }
    p.files[root] = lines.join("\n") + "\n";
    persist(p);
    return { ok: true, changed: true };
  }

  function unlink(p, name) {
    p = ensure(p);
    if (!p) return;
    saveActive(p);
    Object.keys(p.files).forEach(function (fname) {
      var lines = String(p.files[fname] || "").split("\n");
      var kept = lines.filter(function (line) {
        var raw = includeName(line);
        return !(raw && includeTarget(p, raw) === name);
      });
      p.files[fname] = kept.join("\n");
    });
    persist(p);
  }

  // 展开 @include，同时记下每个输出行来自哪个文件、第几行。
  // 检查/预览要按整部作品跑，但报错必须还能指回原文件，不能只给一个拍平后的行号。
  function walk(p, name, stack, out, map) {
    p = ensure(p);
    name = name || p.root || ROOT;
    stack = stack || [];
    if (typeof p.files[name] !== "string") throw new Error("找不到剧本文件：" + name);
    if (stack.indexOf(name) >= 0) throw new Error("@include 绕回来了：" + stack.concat([name]).join(" → "));
    if (stack.length > 30) throw new Error("@include 套得太深，停在第 30 层");
    var next = stack.concat([name]);
    String(p.files[name]).split("\n").forEach(function (line, i) {
      var m = /^\s*@include\s+(.+?)\s*$/.exec(line);
      if (!m) {
        out.push(line);
        if (map) map.push({ file: name, line: i + 1 });
        return;
      }
      var target = includeTarget(p, includeName(line));
      if (!target) throw new Error("找不到 @include 的剧本文件：" + m[1] + "（文件页里新建一个，或改对文件名）");
      walk(p, target, next, out, map);
    });
  }

  function expand(p, name, stack) {
    p = ensure(p);
    var out = [];
    walk(p, name || p.root || ROOT, stack, out, null);
    return out.join("\n");
  }

  function rootTextMap(p) {
    p = saveActive(p);
    if (!p) throw new Error("没有正在编辑的作品");
    var out = [], map = [];
    walk(p, p.root || ROOT, [], out, map);
    return { text: out.join("\n"), map: map, root: p.root || ROOT };
  }

  function rootText(p) {
    return rootTextMap(p).text;
  }

  // ---------- 手机上的「剧本文件」页 ----------
  var pageEl = null;

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function toast(msg, bad) {
    if (window.toast) window.toast(msg, !!bad);
    else if (window.__editor && window.__editor.toast) window.__editor.toast(msg, !!bad);
  }

  function dialog() { return window.MYONLDialog || null; }

  function currentProject() {
    var lib = libProj();
    if (!lib) return null;
    for (var i = 0; i < (lib.projects || []).length; i++) {
      if (lib.projects[i].name === lib.current) return lib.projects[i];
    }
    return (lib.projects || [])[0] || null;
  }

  function refreshEditor() {
    var p = currentProject();
    if (!p) return;
    if (window.__editor && window.__editor.setSourceValue) window.__editor.setSourceValue(p.text);
    var rf = document.getElementById("sceneRefresh");
    if (rf) rf.click();
  }

  function close() {
    if (pageEl) { pageEl.remove(); pageEl = null; }
  }

  function paint() {
    if (!pageEl) return;
    var p = ensure(currentProject());
    if (!p) { close(); return; }
    var body = pageEl.querySelector(".m-lib-body");
    var rows = list(p).map(function (name) {
      var active = name === p.active, root = name === p.root, on = linked(p, name);
      return '<button type="button" class="m-exp-row" data-file="' + esc(name) + '">' +
        '<span class="m-exp-ic">文</span>' +
        '<span class="m-exp-b"><b>' + esc(name) + (root ? " · 主剧本" : "") + '</b>' +
        '<span>' + (active ? "正在编辑" : (root ? "主剧本，预览和导出从这里开始" : (on ? "已接入主剧本" : "未接入主剧本"))) + "</span></span>" +
        '<em>' + (active ? "✓" : "›") + "</em></button>";
    }).join("");
    var linkRow = (p.active !== p.root && !linked(p, p.active))
      ? '<button type="button" class="m-exp-row" data-act="link"><span class="m-exp-ic">接</span><span class="m-exp-b"><b>接入主剧本</b><span>在 script.gal 里加一行 @include ' + esc(p.active) + '</span></span><em>›</em></button>'
      : "";
    var unlinkRow = (p.active !== p.root && linked(p, p.active))
      ? '<button type="button" class="m-exp-row" data-act="unlink"><span class="m-exp-ic">撤</span><span class="m-exp-b"><b>取消接入</b><span>从主剧本里删掉 @include ' + esc(p.active) + ' 这一行，文件本身不删</span></span><em>›</em></button>'
      : "";
    body.innerHTML =
      '<div class="m-exp-sec">当前作品的剧本文件</div>' + rows +
      '<div class="m-set-note">新建文件会自动接到主剧本末尾；接错位置可在源码里调整 @include 行。</div>' +
      '<div class="m-exp-sec">当前文件：' + esc(p.active) + '</div>' + linkRow + unlinkRow +
      '<button type="button" class="m-exp-row" data-act="rename"><span class="m-exp-ic">改</span><span class="m-exp-b"><b>重命名</b><span>主剧本不能改名</span></span><em>›</em></button>' +
      '<button type="button" class="m-exp-row" data-act="delete"><span class="m-exp-ic">删</span><span class="m-exp-b"><b>删除这个文件</b><span>删之前会确认；主剧本不能删</span></span><em>›</em></button>';
    body.querySelectorAll("[data-file]").forEach(function (b) {
      b.addEventListener("click", function () {
        if (!switchTo(p, b.dataset.file)) return;
        close();
        refreshEditor();
        toast("已切换到「" + b.dataset.file + "」");
      });
    });
    var lk = body.querySelector('[data-act="link"]');
    if (lk) lk.addEventListener("click", function () {
      var r = link(p, p.active);
      if (!r.ok) { toast(r.message, true); return; }
      paint();
      toast(r.changed ? "已接入主剧本" : "已经在主剧本里了");
    });
    var ul = body.querySelector('[data-act="unlink"]');
    if (ul) ul.addEventListener("click", function () {
      unlink(p, p.active);
      paint();
      toast("已取消接入，文件还在");
    });
    var rn = body.querySelector('[data-act="rename"]');
    if (rn) rn.addEventListener("click", function () { renameFlow(p); });
    var de = body.querySelector('[data-act="delete"]');
    if (de) de.addEventListener("click", function () { deleteFlow(p); });
  }

  function validOrToast(name) {
    var v = validName(name);
    if (!v) { toast("文件名只能写名字，不能带斜杠，结尾补 .gal", true); return ""; }
    return v;
  }

  function newFlow(p) {
    var D = dialog();
    if (!D || !D.prompt) { toast("输入框没加载，刷新一下页面", true); return; }
    D.prompt({
      title: "新建剧本文件",
      msg: "新文件会先接到主剧本末尾；接错位置可在源码里调整 @include 行。",
      placeholder: "chapter2.gal", value: "chapter2.gal", maxlength: 40, ok: "新建"
    }).then(function (name) {
      name = validOrToast(name);
      if (!name) return;
      var r = add(p, name, "# " + name.replace(/\.gal$/i, "") + "\n");
      if (!r.ok) { toast(r.message, true); return; }
      var lr = link(p, r.name);
      paint();
      close();
      refreshEditor();
      toast(lr.changed ? "已新建「" + r.name + "」，并接入主剧本末尾" : "已新建「" + r.name + "」，现在是当前文件");
    });
  }

  function renameFlow(p) {
    var D = dialog();
    if (!D || !D.prompt) { toast("输入框没加载，刷新一下页面", true); return; }
    if (p.active === p.root) { toast("主剧本 script.gal 不能改名", true); return; }
    D.prompt({
      title: "重命名剧本文件", msg: "只改这个文件名，正文不动。",
      placeholder: p.active, value: p.active, maxlength: 40, ok: "改名"
    }).then(function (name) {
      name = validOrToast(name);
      if (!name || name === p.active) return;
      var r = rename(p, p.active, name);
      if (!r.ok) { toast(r.message, true); return; }
      paint();
      toast("已改名为「" + r.name + "」");
    });
  }

  function deleteFlow(p) {
    var D = dialog();
    if (p.active === p.root) { toast("主剧本 script.gal 不能删除", true); return; }
    if (!D || !D.confirm) { toast("确认框没加载，刷新一下页面", true); return; }
    D.confirm({
      title: "删除剧本文件", msg: "删除「" + p.active + "」？正文会一起删掉，别的文件不受影响。",
      ok: "删除", cancel: "取消"
    }).then(function (yes) {
      if (!yes) return;
      var r = remove(p, p.active);
      if (!r.ok) { toast(r.message, true); return; }
      paint();
      close();
      refreshEditor();
      toast("已删除，回到主剧本");
    });
  }

  function open() {
    if (!document.documentElement.classList.contains("m-shell")) {
      toast("电脑端用左侧文件树管理多个 .gal；这一页是给手机和平板的", true);
      return;
    }
    var p = ensure(currentProject());
    if (!p) { toast("还没有打开作品"); return; }
    if (pageEl) { close(); return; }
    pageEl = document.createElement("div");
    pageEl.className = "m-bin-page m-exp-page m-files-page";
    pageEl.innerHTML =
      '<div class="m-bin-top">' +
        '<button type="button" class="m-back" id="mFilLeft" aria-label="返回">‹</button>' +
        '<span class="m-bin-title">剧本文件</span>' +
        '<button type="button" class="m-bin-act" id="mFilNew">＋ 新建</button>' +
      '</div><div class="m-lib-body"></div>';
    document.documentElement.appendChild(pageEl);
    pageEl.querySelector("#mFilLeft").addEventListener("click", close);
    pageEl.querySelector("#mFilNew").addEventListener("click", function () { newFlow(p); });
    paint();
  }

  window.MYONLFiles = {
    ensure: ensure, list: list, switchTo: switchTo, applyEditorText: applyEditorText,
    activeName: activeName, add: add, rename: rename, remove: remove,
    rootText: rootText, rootTextMap: rootTextMap, expand: expand,
    link: link, linked: linked, unlink: unlink,
    saveActive: saveActive, persist: persist, open: open, close: close, validName: validName
  };
})();
