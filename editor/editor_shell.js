/* ===================================================================
   壳层（P38）：菜单栏下拉 / 活动栏视图切换 / 内嵌教程 / 命令面板 / 状态栏行号。
   从 editor_main.js 拆出（T16 域拆分）；只依赖全局 DOM 与 window.__editor* 桥。
   =================================================================== */
// ---- P38 壳层：菜单栏下拉 + 活动栏视图切换 ----
(function () {
  // 修复：$ 原本只定义在上一个 IIFE 里，壳层（菜单/活动栏）拿不到 →
  // 菜单展开与活动栏切换会在加载时静默报错。这里补一份作用域内的 $。
  const $ = (id) => document.getElementById(id);
  const mainEl = document.querySelector(".main");
  const dropdown = $("menuDropdown");

  // P61：菜单里也能导出单文件——不用先翻到「UI 设计」弹窗底部
  // P258：单文件版里没有 mobile/editor_dialog.js（window.toast 只在手机壳那套里定义），
  // 于是菜单里所有提示（导出成功/失败/体积告警）全都静默消失，用户点完什么都没发生。
  // 这里补一个自己的兜底提示条：有 toast 就用 toast，没有就自己造一个。
  function say(msg) {
    if (typeof window.toast === "function") { window.toast(msg); return; }
    if (window.__toast) { window.__toast(msg); return; }
    const d = document.createElement("div");
    d.textContent = msg;
    d.style.cssText = "position:fixed;left:50%;bottom:64px;transform:translateX(-50%);z-index:9999;"
      + "background:rgba(0,0,0,.86);color:#fff;padding:9px 14px;border-radius:4px;font:13px/1.4 system-ui;max-width:70vw";
    document.body.appendChild(d);
    setTimeout(() => d.remove(), 2800);
  }

  function exportSingleHtml() {
    fetch("/api/export-single", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    })
      .then((r) => r.json())
      .then((d) => {
        if (!d.ok) { say(d.message || "导出失败"); return; }
        var a = document.createElement("a");
        a.href = new URL(d.url, window.location.href).href;
        a.target = "_blank";
        a.rel = "noopener";
        a.click();
        say("已导出单文件（" + d.kb + " KB）——手机浏览器直接打开就能玩");
        if (d.missing && d.missing.length) {
          say("注意：有 " + d.missing.length + " 个素材找不到（" + d.missing.slice(0, 3).join("、")
            + "），游戏里会是空白");
        }
        // P136：这条菜单路径以前只喊"已导出"，体积告警（含硬线）被丢在响应里没人看。
        if (d.file_warning) {
          say((d.file_warning_level === "hard" ? "⚠ 硬线：" : "体积提醒：") + d.file_warning);
        }
      })
      .catch((e) => say("导出失败：" + e + "（双击打开的单文件版没有后端，导成品请用手机版或桌面版）"));
  }

  // P298：小游戏注册表的入口。以前只能手改 config.json 的 minigames，
  // 编辑器里一个字都填不了 —— 现在给一张小面板：列出已注册的、能加、能删。
  // 入口规则（引擎/打包/播放器同口径）：https://… 外链，或者作品目录内的 .html。
  function openMinigameDialog() {
    if (document.getElementById("mgRegMask")) return;
    // 手机上 358px 宽的一行塞不下「名字 + 入口 + 添加」，入口会被压成一小截；
    // 窄屏就让入口单独占一行（QQ 里这种表单也是一行一个）。
    const narrow = window.innerWidth < 460;
    const entryStyle = narrow ? "flex:1 1 100%;" : "flex:1 1 140px;";
    const nameStyle = narrow ? "flex:1 1 100%;" : "flex:0 0 auto;width:110px;";
    const titleStyle = narrow ? "flex:1 1 100%;" : "flex:0 0 auto;width:120px;";
    const mask = document.createElement("div");
    mask.id = "mgRegMask";
    mask.style.cssText = "position:fixed;inset:0;z-index:900;background:rgba(0,0,0,.45);"
      + "display:flex;align-items:center;justify-content:center";
    mask.innerHTML = ''
      + '<div id="mgRegBox" style="width:460px;max-width:calc(100vw - 32px);background:var(--mantle);'
      + 'border:1px solid var(--surface0);border-radius:4px;padding:18px 18px 14px;color:var(--text);'
      + 'font:13px/1.5 system-ui,sans-serif">'
      + '  <div style="font:600 15px system-ui,sans-serif">小游戏</div>'
      + '  <div style="margin-top:4px;color:var(--subtext0)">剧本里写 <b style="color:var(--text)">@minigame 名字</b>，'
      + '名字就在这里登记。'
      // 手机上 localStorage 是唯一存储，没有文件选择器，本地 x.html 根本传不进来 —— 先说清楚，别让人白填
      + (narrow ? '入口填 https://… 外链（手机上没有文件选择器，本地 .html 选不了，那种入口请在电脑上填）。'
               : '入口填 https://…、minigames/xxx.html，或者整个文件夹 minigames/jump/（里面要有 index.html）。') + '</div>'
      + '  <div id="mgRegList" style="margin:12px 0 4px;max-height:220px;overflow:auto"></div>'
      + '  <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px">'
      + '    <input id="mgRegName" placeholder="名字" autocomplete="off" style="' + nameStyle + 'height:34px;'
      + 'padding:0 10px;background:var(--crust);border:1px solid var(--surface0);border-radius:4px;color:var(--text);'
      + 'font:inherit;outline:none">'
      + '    <input id="mgRegEntry" placeholder="https://… / minigames/x.html / 目录/" autocomplete="off" '
      + 'style="' + entryStyle + 'min-width:0;height:34px;padding:0 10px;background:var(--crust);border:1px solid var(--surface0);'
      + 'border-radius:4px;color:var(--text);font:inherit;outline:none">'
      // 标题只是卡面上显示的字，不填就用名字；单列出来省得人以为名字就是给人看的
      + '    <input id="mgRegTitle" placeholder="标题（可不填）" autocomplete="off" style="' + titleStyle + 'min-width:0;'
      + 'height:34px;padding:0 10px;background:var(--crust);border:1px solid var(--surface0);border-radius:4px;color:var(--text);'
      + 'font:inherit;outline:none">'
      + '    <button type="button" id="mgRegAdd" style="flex:0 0 auto;height:34px;padding:0 14px;border:0;border-radius:4px;'
      + 'background:var(--blue);color:#fff;font:600 13px system-ui,sans-serif;cursor:pointer">添加</button>'
      + '  </div>'
      + '  <div id="mgRegMsg" style="margin-top:8px;min-height:18px;color:var(--red);font-size:12.5px"></div>'
      + '  <div style="display:flex;justify-content:flex-end;margin-top:2px">'
      + '    <button type="button" id="mgRegClose" style="height:30px;padding:0 12px;border:1px solid var(--surface0);'
      + 'border-radius:4px;background:transparent;color:var(--subtext1);font:inherit;cursor:pointer">关闭</button>'
      + '  </div>'
      + '</div>';
    document.body.appendChild(mask);
    const box = mask.querySelector("#mgRegBox");
    const listEl = mask.querySelector("#mgRegList");
    const msg = mask.querySelector("#mgRegMsg");
    const nameEl = mask.querySelector("#mgRegName");
    const entryEl = mask.querySelector("#mgRegEntry");
    const titleEl = mask.querySelector("#mgRegTitle");

    function close() { mask.remove(); document.removeEventListener("keydown", onKey, true); }
    function onKey(e) { if (e.key === "Escape") { e.stopPropagation(); close(); } }
    document.addEventListener("keydown", onKey, true);
    mask.addEventListener("mousedown", (e) => { if (e.target === mask) close(); });
    mask.querySelector("#mgRegClose").addEventListener("click", close);

    function draw(rows) {
      if (!rows || !rows.length) {
        listEl.innerHTML = '<div style="color:var(--subtext0);padding:8px 0">还没注册。填名字和入口，按「添加」。</div>';
        return;
      }
      listEl.innerHTML = rows.map((r) =>
        '<div style="display:flex;align-items:center;gap:8px;padding:7px 0;border-bottom:1px solid var(--surface0)">'
        + '<b style="flex:0 0 auto">' + esc(r.name) + '</b>'
        + '<span style="flex:1;min-width:0;color:var(--subtext0);overflow:hidden;text-overflow:ellipsis;'
        + 'white-space:nowrap">' + esc(r.entry) + '</span>'
        + (r.remote ? '<span style="color:var(--lavender);font-size:11px">外链</span>' : '')
        + '<button type="button" data-test="' + esc(r.entry) + '" style="border:0;background:transparent;'
        + 'color:var(--blue-ink);cursor:pointer;padding:2px 4px">测试</button>'
        + '<button type="button" data-del="' + esc(r.name) + '" style="border:0;background:transparent;'
        + 'color:var(--subtext1);cursor:pointer;padding:2px 4px">删</button></div>').join("");
    }
    listEl.addEventListener("click", function (e) {
      var b = e.target.closest("[data-test]");
      if (!b) return;
      e.preventDefault(); e.stopPropagation();
      var entry = String(b.getAttribute("data-test") || "");
      if (!entry) { msg.textContent = "这一条还没填入口"; return; }
      if (/^https?:/i.test(entry)) { window.open(entry, "_blank", "noopener"); return; }
      if (entry.slice(-1) === "/") entry += "index.html";
      window.open("/minigame/" + entry.split("/").map(encodeURIComponent).join("/"), "_blank", "noopener");
    });
    function esc(s) {
      return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
        '"': "&quot;", "'": "&#39;" }[c]));
    }

    function load() {
      fetch("/api/minigames", { cache: "no-store" })
        .then((r) => r.json())
        .then((d) => {
          if (!d || !d.ok) { msg.textContent = (d && d.message) || "读不到注册表"; return; }
          draw(d.list);
        })
        .catch(() => { msg.textContent = "读不到注册表（双击打开的单文件版没有后端，请在编辑器里改）"; });
    }

    function post(body) {
      fetch("/api/minigames", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      })
        .then((r) => r.json())
        .then((d) => {
          if (!d || !d.ok) { msg.style.color = "var(--red)"; msg.textContent = (d && d.message) || "没写进去"; return; }
          // 注册成功但文件没就位：不是错，只是要提醒，所以换成提示色而不是红
          if (d.warning) { msg.style.color = "var(--yellow)"; msg.textContent = d.warning; }
          else { msg.style.color = "var(--red)"; msg.textContent = ""; }
          draw(d.list);
        })
        .catch(() => { msg.textContent = "写不进去：这个打开方式没有后端"; });
    }

    mask.querySelector("#mgRegAdd").addEventListener("click", () => {
      const n = nameEl.value.trim();
      const e = entryEl.value.trim();
      if (!n) { msg.textContent = "先写名字（剧本里 @minigame 后面那个）"; nameEl.focus(); return; }
      if (!e) { msg.textContent = "还要一个入口：https://… 或 minigames/x.html"; entryEl.focus(); return; }
      post({ action: "add", name: n, entry: e, title: titleEl.value.trim() });
      nameEl.value = ""; entryEl.value = ""; titleEl.value = "";
    });
    listEl.addEventListener("click", (ev) => {
      const b = ev.target.closest ? ev.target.closest("[data-del]") : null;
      if (!b) return;
      post({ action: "remove", name: b.getAttribute("data-del") });
    });
    load();
    nameEl.focus();
  }

  // P171：打 APK —— 换壳 + 在浏览器里自己算 v2 签名，不需要 Java。
  // 规则见 editor/apk_sign.js 顶部注释（1 MB 分块，三段连成一条链）。
  function ensureSigner() {
    if (window.MYONLApkSign) return Promise.resolve();
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "apk_sign.js";
      s.onload = resolve;
      s.onerror = () => reject(new Error("apk_sign.js 没加载上"));
      document.head.appendChild(s);
    });
  }

  async function exportApk() {
    // WebCrypto 只在安全上下文（https / localhost）里有。用文件双击打开的单文件版
    // 和微信里直接点开的页面都不是，点了也只会报一句看不懂的话，不如先说清楚。
    if (!(window.crypto && window.crypto.subtle)) {
      say("这个打开方式不能签名（没有 WebCrypto）。用编辑器本身来打，别用双击打开的 html。");
      return;
    }
    say("正在打 APK…");
    try {
      const single = await fetch("/api/export-single", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      }).then((r) => r.json());
      if (!single.ok) {
        // 手机端没有 /api/export-single，那条路走离线版的导出面板
        if (window.__myonlExportApk) { say("手机上请用「导出」面板里的「打成 APK」"); return; }
        say(single.message || "先导不出单文件");
        return;
      }

      const [tplBuf, key, payload] = await Promise.all([
        fetch("/template.apk").then((r) => r.arrayBuffer()),
        fetch("/signkey.json").then((r) => r.json()),
        fetch(single.url).then((r) => r.arrayBuffer()),
      ]);

      await ensureSigner();
      const out = await window.MYONLApkSign.signApk(
        new Uint8Array(tplBuf), new Uint8Array(payload), key
      );

      const blob = new Blob([out], { type: "application/vnd.android.package-archive" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "game.apk";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 3000);
      say("打好了 " + (out.length / 1048576).toFixed(2) + " MB —— 传到手机上点开就能装");
    } catch (e) {
      say("打包失败：" + e.message);
    }
  }

  // ---- M1.5：内嵌教程（帮助 → 教程 / 说明书；F1）----
  const helpPanel = $("helpPanel");
  const helpListEl = $("helpList");
  const helpContentEl = $("helpContent");
  let helpLoaded = false;

  function escHtml(t) {
    return String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function mdInline(t) {
    return escHtml(t)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noreferrer">$1</a>');
  }
  function mdToHtml(md) {
    const lines = String(md).replace(/\r\n/g, "\n").split("\n");
    const out = [];
    let i = 0, list = null, code = null, table = null;
    const closeList = () => { if (list) { out.push(list === "ol" ? "</ol>" : "</ul>"); list = null; } };
    const closeTable = () => { if (table) { out.push("</tbody></table>"); table = null; } };
    const flush = () => { closeList(); closeTable(); };
    while (i < lines.length) {
      const line = lines[i];
      const fence = line.match(/^\s*```/);
      if (fence) {
        if (code === null) { flush(); code = []; }
        else { out.push("<pre><code>" + escHtml(code.join("\n")) + "</code></pre>"); code = null; }
        i++; continue;
      }
      if (code !== null) { code.push(line); i++; continue; }
      if (!line.trim()) { flush(); i++; continue; }
      const h = line.match(/^(#{1,4})\s+(.*)$/);
      if (h) { flush(); const n = h[1].length; out.push("<h" + n + ">" + mdInline(h[2]) + "</h" + n + ">"); i++; continue; }
      if (/^\s*([-*_])\1{2,}\s*$/.test(line)) { flush(); out.push("<hr>"); i++; continue; }
      if (/^\s*\|/.test(line) && i + 1 < lines.length && /^\s*\|?[\s:-]+\|/.test(lines[i + 1])) {
        flush();
        const cells = (row) => row.replace(/^\s*\|/, "").replace(/\|\s*$/, "").split("|").map(c => mdInline(c.trim()));
        out.push("<table><thead><tr>" + cells(line).map(c => "<th>" + c + "</th>").join("") + "</tr></thead><tbody>");
        table = true; i += 2; continue;
      }
      if (table && /^\s*\|/.test(line)) {
        const cells = line.replace(/^\s*\|/, "").replace(/\|\s*$/, "").split("|").map(c => mdInline(c.trim()));
        out.push("<tr>" + cells.map(c => "<td>" + c + "</td>").join("") + "</tr>"); i++; continue;
      }
      if (/^\s*>\s?/.test(line)) { flush(); out.push("<blockquote>" + mdInline(line.replace(/^\s*>\s?/, "")) + "</blockquote>"); i++; continue; }
      const ul = line.match(/^\s*[-*]\s+(.*)$/);
      const ol = line.match(/^\s*\d+[.)]\s+(.*)$/);
      if (ul || ol) {
        closeTable();
        const kind = ul ? "ul" : "ol";
        if (list !== kind) { closeList(); out.push(kind === "ol" ? "<ol>" : "<ul>"); list = kind; }
        out.push("<li>" + mdInline((ul || ol)[1]) + "</li>"); i++; continue;
      }
      flush();
      out.push("<p>" + mdInline(line) + "</p>");
      i++;
    }
    flush();
    return out.join("");
  }

  function toggleHelp(force) {
    const show = force === undefined ? helpPanel.classList.contains("hidden") : force;
    helpPanel.classList.toggle("hidden", !show);
    if (show && !helpLoaded) loadHelpIndex();
  }

  async function loadHelpIndex() {
    helpLoaded = true;
    try {
      const r = await fetch("/api/help");
      const data = await r.json();
      const docs = data.docs || [];
      if (!docs.length) {
        helpListEl.innerHTML = '<div class="help-empty">没有找到教程文件（发行包是否漏带 docs/？）</div>';
        return;
      }
      helpListEl.innerHTML = "";
      docs.forEach((doc) => {
        const item = document.createElement("div");
        item.className = "help-item";
        item.textContent = doc.title;
        item.dataset.id = doc.id;
        item.addEventListener("click", () => loadHelpDoc(doc.id, item));
        helpListEl.appendChild(item);
      });
      loadHelpDoc(docs[0].id, helpListEl.firstChild);
    } catch (e) {
      helpListEl.innerHTML = '<div class="help-empty">教程加载失败：' + escHtml(String(e)) + "</div>";
    }
  }

  async function loadHelpDoc(id, item) {
    helpListEl.querySelectorAll(".help-item").forEach(el => el.classList.remove("active"));
    if (item) item.classList.add("active");
    helpContentEl.innerHTML = '<div class="help-empty">加载中…</div>';
    try {
      const r = await fetch("/api/help/doc?id=" + encodeURIComponent(id));
      const data = await r.json();
      if (!data.ok) throw new Error(data.message || "读取失败");
      helpContentEl.innerHTML = mdToHtml(data.text || "");
      helpContentEl.scrollTop = 0;
    } catch (e) {
      helpContentEl.innerHTML = '<div class="help-empty">' + escHtml(String(e)) + "</div>";
    }
  }

  $("actHelp").addEventListener("click", () => toggleHelp());
  $("helpClose").addEventListener("click", () => toggleHelp(false));
  window.addEventListener("keydown", (ev) => {
    const mod = ev.ctrlKey || ev.metaKey;
    if (ev.key === "F1") { ev.preventDefault(); toggleHelp(); }
    if (ev.key === "Escape" && !helpPanel.classList.contains("hidden")) toggleHelp(false);
    // 菜单 / 提示里写出的快捷键必须真能触发；否则用户按键无反应
    const clickBtn = (id) => { const el = $(id); if (el && !el.disabled) el.click(); };
    if (ev.key === "F5") {
      ev.preventDefault(); clickBtn("btnRun");
    } else if (!ev.shiftKey && mod && (ev.key === "r" || ev.key === "R")) {
      ev.preventDefault(); clickBtn("btnRun");
    } else if (mod && !ev.shiftKey && (ev.key === "p" || ev.key === "P")) {
      ev.preventDefault(); clickBtn("btnPack");
    } else if (mod && (ev.key === "n" || ev.key === "N")) {
      ev.preventDefault(); clickBtn("btnNew");
    } else if (mod && ev.key === ",") {
      ev.preventDefault(); clickBtn("btnSettings");
    }
    // E-2：撤销/重做 + 命令面板
    if (mod && (ev.key === "z" || ev.key === "Z")) {
      ev.preventDefault();
      if (ev.shiftKey) redo(); else undo();
    } else if (mod && (ev.key === "y" || ev.key === "Y")) {
      ev.preventDefault(); redo();
    } else if (mod && ev.shiftKey && (ev.key === "p" || ev.key === "P")) {
      ev.preventDefault(); openCommandPalette();
    } else if (mod && (ev.key === "j" || ev.key === "J")) {
      ev.preventDefault(); if (window.__dockToggle) window.__dockToggle();
    } else if (ev.key === "Escape") {
      closeCommandPalette();
    }
  });

  // 菜单定义（label, shortcut, action）
  const MENUS = {
    file: [
      { label: "新建游戏", shortcut: "Ctrl+N", action: () => $("btnNew").click() },
      { label: "换作品（切到另一部工程）", action: () => window.__openProjectSwitch && window.__openProjectSwitch() },
      { label: "保存", shortcut: "Ctrl+S", action: () => $("btnSave").click() },
      { label: "新建章节", action: () => $("btnNewChapter").click() },
      { label: "剧本文件", action: () => window.MYONLFiles && window.MYONLFiles.open() },
      // P302：小游戏不是主线功能（作品里九成用不到），放进「更多」二级菜单，
      // 一级菜单不再露这个词；手机壳只收 file 一组，所以「更多」必须在 file 里。
      { label: "更多…（进阶）", keepOpen: true, action: () => openMenu(_menuBtn, "fileMore") },
      { label: "打包发布", shortcut: "Ctrl+P", action: () => $("btnPack").click() },
      { label: "导出一个 HTML（手机能直接打开）", action: exportSingleHtml },
      { label: "打成 APK（能直接装到手机上）", action: exportApk },
      // 手机顶栏一格宽裕都没有（390 宽实测最右 404），全屏与工具条挪进「菜单」
      { label: "全屏（隐藏浏览器工具栏）", action: () => { var fb = $("mFullscreen"); if (fb) fb.click(); } },
      { label: "展开 / 收起工具条", action: () => $("mToolsToggle").click() },
    ],
    edit: [
      { label: "撤销", shortcut: "Ctrl+Z", action: undo },
      { label: "重做", shortcut: "Ctrl+Y", action: redo },
    ],
    view: [
      { label: "源码视图", action: () => switchTab("source") },
      { label: "JSON 视图", minLevel: 3, action: () => switchTab("json") },
      { label: "卡片视图", minLevel: 3, action: () => switchTab("card") },
      { label: "素材库", action: () => $("btnAssets").click() },
      { label: "底部面板", shortcut: "Ctrl+J", action: () => window.__dockToggle && window.__dockToggle() },
      { label: "游戏界面位置（左 / 右）", action: () => window.__previewSideToggle && window.__previewSideToggle() },
      { label: "源码字号 +（手机看小字累）", action: () => window.__bumpSrcFont && window.__bumpSrcFont() },
      { label: "切换主题（深色 / 浅色）", action: () => window.__themeToggle && window.__themeToggle() },
      { label: "场景编辑（可视化）", action: () => window.__openSceneEditor && window.__openSceneEditor() },
      { label: "角色库（角色与立绘）", action: () => window.__openCharacterManager && window.__openCharacterManager() },
      { label: "UI 设计区", minLevel: 3, action: () => $("btnUIDesign").click() },
      { label: "设置中心", shortcut: "Ctrl+,", action: () => $("btnSettings").click() },
      // E9：档位切换（命令面板 / 视图菜单都能改）
      { label: "档位：Level 1 新手", action: () => window.__editorLevel && window.__editorLevel.set(1) },
      { label: "档位：Level 2 默认", action: () => window.__editorLevel && window.__editorLevel.set(2) },
      { label: "档位：Level 3 专业", action: () => window.__editorLevel && window.__editorLevel.set(3) },
    ],
    run: [
      { label: "运行游戏", shortcut: "F5", action: () => $("btnRun").click() },
    ],
    // P302：二级菜单。小游戏这类「偶尔才用、一用就要填路径」的东西放这里，
    // 一级菜单不被它占位，也不至于藏到找不着。
    fileMore: [
      { label: "‹ 返回上一层", keepOpen: true, action: () => openMenu(_menuBtn, "file") },
      { label: "小游戏（剧本里嵌 HTML5）", action: openMinigameDialog },
    ],
    help: [
      { label: "教程 / 说明书", shortcut: "F1", action: () => toggleHelp() },
      { label: "新手引导", action: () => $("btnGuide").click() },
      { label: "关于 MYONL", action: () => alert("MYONL 引擎 · 视觉小说创作工具\n极简字母月 · 手机优先") },
    ],
  };

  function switchTab(name) {
    // P1：视图菜单与页签共用主编辑器入口；卡片视图必须走 enterCardView，不能只切 display
    if (window.__switchTab) {
      window.__switchTab(name);
      return;
    }
    // 兜底：主编辑器未就绪时只切显示，避免菜单点击报错
    document.querySelectorAll(".tab").forEach(t =>
      t.classList.toggle("active", t.dataset.tab === name));
    ["source", "json", "card"].forEach(v => {
      const el = document.getElementById(v + (v === "source" ? "Wrap" : "View"));
      if (el) el.style.display = (v === name) ? (v === "source" ? "flex" : "block") : "none";
    });
  }

  // ---- E9：按档位裁剪菜单项（Level 1 新手看不到专业入口；Level 3 全开） ----
  function _levelNow() {
    return (window.__editorLevel && window.__editorLevel.get()) || 2;
  }
  function _menuVisible(item) {
    return !item.minLevel || _levelNow() >= item.minLevel;
  }

  let _menuBtn = null;   // P302：二级菜单要沿用同一个按钮定位，不然下拉会飘
  function openMenu(btn, key) {
    _menuBtn = btn;
    document.querySelectorAll(".menu-item").forEach(m => m.classList.remove("active"));
    btn.classList.add("active");
    const items = (MENUS[key] || []).filter(_menuVisible);
    dropdown.innerHTML = items.map(it =>
      `<div class="menu-dd-item" data-action="${it.label}"><span>${it.label}</span>` +
      (it.shortcut ? `<span class="shortcut">${it.shortcut}</span>` : "") + `</div>`
    ).join("");
    const rect = btn.getBoundingClientRect();
    dropdown.style.top = Math.round(rect.bottom) + "px"; dropdown.style.left = rect.left + "px";
    dropdown.classList.add("open");
    // P302：窄屏锚右边缘会溢出屏外，按真实宽度夹一次；宽度下一帧才稳，再补一帧
    const fit = () => { const w = dropdown.offsetWidth || 180;
      dropdown.style.left = Math.max(8, Math.min(rect.left, window.innerWidth - w - 8)) + "px"; };
    fit(); requestAnimationFrame(fit);
    dropdown.querySelectorAll(".menu-dd-item").forEach((el, i) => {
      // P302：跳到二级菜单的项不能顺手 closeMenu —— 它开着，关了就白跳了；
      // 还要挡住冒泡，否则 document 上的 closeMenu 会在下一拍把它关掉（实测踩过）。
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        items[i].action();
        if (!items[i].keepOpen) closeMenu();
      });
    });
  }
  function closeMenu() {
    document.querySelectorAll(".menu-item").forEach(m => m.classList.remove("active"));
    dropdown.classList.remove("open");
  }

  // ---- E-2：命令面板 ----
  const cmdMask = $("cmdPaletteMask");
  const cmdInput = $("cmdInput");
  const cmdList = $("cmdList");
  let _cmdItems = [];   // {label, shortcut, action}
  let _cmdSel = 0;
  function _flattenCmds() {
    const flat = [];
    Object.entries(MENUS).forEach(([key, arr]) => {
      if (key === "fileMore") return;   // 二级菜单只从「更多…」进，命令面板不直接列
      arr.filter(_menuVisible).forEach(it => flat.push(it));
    });
    return flat;
  }
  function _fuzzyMatch(text, q) {
    if (!q) return true;
    const tl = text.toLowerCase(), ql = q.toLowerCase();
    let ti = 0;
    for (let qi = 0; qi < ql.length; qi++) {
      ti = tl.indexOf(ql[qi], ti);
      if (ti < 0) return false;
      ti++;
    }
    return true;
  }
  function _renderCmdList(q) {
    const items = _cmdItems.filter(it => _fuzzyMatch(it.label, q));
    if (!items.length) {
      cmdList.innerHTML = '<div class="cmd-empty">无匹配命令</div>';
      _cmdSel = 0;
      return;
    }
    if (_cmdSel >= items.length) _cmdSel = items.length - 1;
    cmdList.innerHTML = items.map((it, i) =>
      `<div class="cmd-item${i === _cmdSel ? " sel" : ""}" data-i="${i}">` +
      `<span class="cmd-label">${it.label}</span>` +
      (it.shortcut ? `<span class="cmd-sc">${it.shortcut}</span>` : "") +
      `</div>`
    ).join("");
    cmdList.querySelectorAll(".cmd-item").forEach(el => {
      el.addEventListener("click", () => {
        const idx = parseInt(el.dataset.i, 10);
        closeCommandPalette();
        items[idx].action();
      });
    });
  }
  function openCommandPalette() {
    _cmdItems = _flattenCmds();
    _cmdSel = 0;
    cmdInput.value = "";
    cmdMask.classList.remove("hidden");
    setTimeout(() => cmdInput.focus(), 0);
    _renderCmdList("");
  }
  function closeCommandPalette() {
    cmdMask.classList.add("hidden");
  }
  cmdInput.addEventListener("input", () => { _cmdSel = 0; _renderCmdList(cmdInput.value); });
  cmdInput.addEventListener("keydown", (e) => {
    const items = _cmdItems.filter(it => _fuzzyMatch(it.label, cmdInput.value));
    if (e.key === "ArrowDown") { e.preventDefault(); _cmdSel = Math.min(_cmdSel + 1, items.length - 1); _renderCmdList(cmdInput.value); }
    else if (e.key === "ArrowUp") { e.preventDefault(); _cmdSel = Math.max(_cmdSel - 1, 0); _renderCmdList(cmdInput.value); }
    else if (e.key === "Enter") {
      e.preventDefault();
      if (items[_cmdSel]) { const act = items[_cmdSel].action; closeCommandPalette(); act(); }
    }
  });
  cmdMask.addEventListener("click", (e) => { if (e.target === cmdMask) closeCommandPalette(); });

  // ---- E4：入门任务进度（自动勾选、可折叠、不弹窗）----
  (function tasks() {
    const headEl = $("fpTaskHead"), listEl = $("fpTask"), countEl = $("fpTaskCount");
    if (!headEl || !listEl) return;
    const KEY = "gal_tasks_done", COLLAPSE = "gal_tasks_collapsed";
    let done = {};
    try { done = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { done = {}; }
    const ITEMS = [
      { id: "run", label: "运行一次（▶ 运行）" },
      { id: "bg", label: "换过背景（@bg）" },
      { id: "choice", label: "加过选项（@choice）" },
      { id: "asset", label: "导入/用过素材" },
      { id: "pack", label: "打包一次" },
    ];
    function render() {
      const n = ITEMS.filter(it => done[it.id]).length;
      if (countEl) countEl.textContent = n + "/" + ITEMS.length;
      listEl.innerHTML = ITEMS.map(it =>
        '<div class="fp-task-item' + (done[it.id] ? " done" : "") + '">' +
        '<span class="fp-task-mark">' + (done[it.id] ? "✓" : "○") + "</span>" +
        "<span>" + it.label + "</span></div>").join("");
    }
    function mark(id) {
      if (done[id]) return;
      done[id] = 1;
      try { localStorage.setItem(KEY, JSON.stringify(done)); } catch (e) {}
      render();
    }
    window.__taskDone = mark;   // 其他模块成功后也可调用
    try {
      if (localStorage.getItem(COLLAPSE) === "1") {
        listEl.classList.add("hidden");
        $("fpTaskChev").textContent = "▸";
      }
    } catch (e) {}
    headEl.addEventListener("click", () => {
      const hidden = listEl.classList.toggle("hidden");
      $("fpTaskChev").textContent = hidden ? "▸" : "▾";
      try { localStorage.setItem(COLLAPSE, hidden ? "1" : "0"); } catch (e) {}
    });
    // 文本类任务：内容里出现对应指令即勾选（不打断写作）
    function scan() {
      let text = "";
      try { text = (window.__editor && window.__editor.getText()) || ""; } catch (e) { return; }
      if (/^\s*@bg\s+\S/m.test(text)) mark("bg");
      if (/^\s*@choice\s*:/m.test(text)) mark("choice");
      if (/^\s*@(?:music|sfx|voice|cg|video)\s+\S/m.test(text)) mark("asset");
    }
    try { if (window.__editor && window.__editor.onChange) window.__editor.onChange(scan); } catch (e) {}
    setTimeout(scan, 800);
    const runBtn = $("btnRun");
    if (runBtn) runBtn.addEventListener("click", () => mark("run"));
    const packBtn = $("btnPack");
    if (packBtn) packBtn.addEventListener("click", () => mark("pack"));
    render();
  })();

  document.querySelectorAll(".menu-item").forEach(btn => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (btn.classList.contains("active")) { closeMenu(); return; }
      openMenu(btn, btn.dataset.menu);
    });
  });
  document.addEventListener("click", closeMenu);

  // 活动栏视图切换
  function setView(view) {
    document.querySelectorAll(".act-btn").forEach(b =>
      b.classList.toggle("active", b.dataset.view === view));
    if (view === "files") {
      mainEl.classList.remove("hide-files", "show-assets");
    } else if (view === "assets") {
      mainEl.classList.add("hide-files", "show-assets");
    } else if (view === "settings") {
      $("btnSettings").click();
      // 设置按钮切回 files 视图
      document.querySelector('.act-btn[data-view="files"]').click();
    }
  }
  document.querySelectorAll(".act-btn").forEach(b =>
    b.addEventListener("click", () => setView(b.dataset.view)));

  // 状态栏行号同步
  const src = $("source");
  function updateSbLine() {
    const lines = src.value.slice(0, src.selectionStart).split("\n").length;
    $("sbLine").textContent = "第 " + lines + " 行";
  }
  src.addEventListener("input", updateSbLine);
  src.addEventListener("click", updateSbLine);
  src.addEventListener("keyup", updateSbLine);

  // ===== P59：窄屏（手机）布局 —— 侧栏和预览变抽屉，编辑区铺满 =====
  // 三栏在 390px 宽下每栏只剩 100px，根本没法写剧本。窄屏只留「编辑区 + 底部悬浮按钮」，
  // 侧栏、右侧预览各自变成从边缘滑出的抽屉，点外面 / Esc 关掉。
  // 窄屏判定：窄，或者矮（手机横过来 844×390 也走手机布局，不跌回桌面三列）
  // P103：断点从「窄屏」扩成「窄屏 或 触屏设备」—— 安卓平板横屏（1280×800）原来判成桌面，
  // 直接给出一屏 VSCode。同一个条件 CSS 的 21 处 @media 也跟这里对齐，两处必须一模一样。
  var MOBILE_MQ = "(max-width: 860px), (max-height: 520px), "
    + "(pointer: coarse) and (hover: none) and (max-width: 1400px)";
  var mobileMQ = window.matchMedia(MOBILE_MQ);
  var maskEl = null;

  function closeDrawers() {
    mainEl.classList.remove("mobile-tree-open", "mobile-preview-open", "mobile-asset-open");
    if (maskEl) maskEl.classList.remove("on");
  }
  function syncMask() {
    if (!maskEl) return;
    // 预览是整页内容不是抽屉：挂遮罩=整页压暗+点哪儿都把预览关掉（用户说的
    // 「半透明浮层压住后面那一页」）。只有真抽屉（文件树、素材）才需要蒙层。
    var open = mainEl.classList.contains("mobile-tree-open") ||
               mainEl.classList.contains("mobile-asset-open");
    maskEl.classList.toggle("on", open);
  }

  function toggleDrawer(cls) {
    var willOpen = !mainEl.classList.contains(cls);
    closeDrawers();
    if (willOpen) mainEl.classList.add(cls);
    syncMask();
  }

  function buildMobileUI() {
    if (maskEl) return;
    maskEl = document.createElement("div");
    maskEl.className = "mobile-mask";
    maskEl.addEventListener("click", closeDrawers);
    document.body.appendChild(maskEl);

    // P65：手机端底部 tab。真机上「右上 4 个浮圆按钮 + 三行顶栏」把正文挤成半屏，
    // 改成一条纯文字 tab：剧本 / 素材 / 外观 / 预览 / 导出。
    // P83：那套 emoji 悬浮 dock（📁🗂👁▶）已被这条 tab 完全替代，代码与样式一起删掉 ——
    // 留着只会在两种条件下冒出来打架（而且 emoji 图标本身和整体风格不搭）。
    var tabbar = document.createElement("div");
    tabbar.className = "m-tabbar";
    // P197：底栏回到五格：剧本 / 素材 / 外观 / 预览 / 导出。
    // P189 曾把「外观」「预览」藏起来，理由是它们不算"内容"；真机上用户的反馈是
    // 「连设置都砍掉了」「砍掉一半」—— 藏起来的入口等于不存在。
    // 宁可多两个格子，也不要求用户先去猜入口藏在哪个菜单里。
    tabbar.innerHTML =
      '<button type="button" class="m-tab active" data-tab="script">剧本</button>' +
      '<button type="button" class="m-tab" data-tab="assets">素材</button>' +
      '<button type="button" class="m-tab" data-tab="look">外观</button>' +
      '<button type="button" class="m-tab" data-tab="preview">预览</button>' +
      '<button type="button" class="m-tab" data-tab="export">导出</button>';
    document.body.appendChild(tabbar);

    function setTab(which) {
      tabbar.querySelectorAll(".m-tab").forEach(function (b) {
        b.classList.toggle("active", b.dataset.tab === which);
      });
    }

    // 场景页、UI 设计弹窗都盖在主编辑器上，closeDrawers 只管侧栏抽屉、管不到它们 ——
    // 不关的话点别的 tab 画面一动不动，人会以为 tab 坏了。四个分支都要这一步。
    function closeOverlays() {
      var sc = document.querySelector("#scenePage.open"); if (sc) { var c = $("sceneClose"); if (c) c.click(); }
      var um = $("uiDesignModal"), uc = $("uidClose"); if (um && uc && um.style.display !== "none") uc.click();
      for (var o of document.querySelectorAll(".center-page.open")) o.classList.remove("open");
    }

    tabbar.addEventListener("click", function (e) {
      var btn = e.target.closest ? e.target.closest(".m-tab") : null;
      if (!btn) return;
      var which = btn.dataset.tab;
      setTab(which);
      if (which === "script") {
        closeDrawers();
        closeOverlays();
        return;
      }
      // P197：素材抽屉是手机上的独立层，必须先关掉盖在上面的全屏页（场景页/UI 弹窗），
      // 否则点了素材什么都不动 —— 抽屉开在场景页下面，人看不见，就以为按钮坏了。
      if (which === "assets") { closeDrawers(); closeOverlays(); toggleDrawer("mobile-asset-open"); return; }
      if (which === "preview") {
        closeDrawers();
        closeOverlays();
        toggleDrawer("mobile-preview-open");
        return;
      }
      if (which === "look") {
        closeDrawers();
        closeOverlays();
        if (window.__mExport) window.__mExport.restore();   // 上一屏是导出就把参数区放回来
        var ui = $("btnUIDesign");
        if (ui) ui.click();
        // 从「导出」模式切回「外观」：把藏起来的参数区放回来，标题改回
        var toLook = function () {
          var cp = document.querySelector(".center-page.open"); if (cp) cp.scrollTop = 0;
          if (cp && cp.classList.contains("mode-export")) { cp.classList.remove("mode-export"); var t = cp.querySelector(".cp-title"); if (t) t.textContent = "UI 设计区"; }
        };
        [260, 760].forEach(function (d) { setTimeout(toLook, d); });
        return;
      }
      if (which === "export") {
        closeDrawers(); closeOverlays();
        if (window.MYONLExport && window.MYONLExport.open) { window.MYONLExport.open(); return; }  // P363：手机端已有独立导出页
        var ui2 = $("btnUIDesign");
        if (ui2) ui2.click();       // 导出在「界面设计」弹窗里，手机端一步到位
        // P197b：手机上把这个弹窗收成"导出页"——只留导出条，参数区全收起。
        // 之前点导出看到一整屏 UI 参数，人以为点错了，以为按钮坏了。
        if (window.__mExport) {
          setTimeout(function () { window.__mExport.focus(); }, 200);
          setTimeout(function () { window.__mExport.focus(); }, 700);
        }
        // 导出卡在「界面设计」最底下：打开后把中心页面切成「导出」模式，
        // 只留说明 + 导出按钮，否则用户点导出看到的是一屏 UI 参数，以为点错了
        var toExport = function () {
          var cp = document.querySelector(".center-page.open");
          if (cp) {
            cp.classList.add("mode-export");
            var t = cp.querySelector(".cp-title");
            if (t) t.textContent = "导出";
          }
          var card = document.querySelector(".uid-web");
          if (card && card.scrollIntoView) {
            card.scrollIntoView({ block: "start", behavior: "smooth" });
          }
        };
        setTimeout(toExport, 260);
        setTimeout(toExport, 760);   // 弹窗转「中心页面」有一次动画，补一次
        return;
      }
    });

    // 顶栏「⋯」：展开/收起工具条（默认收起，正文优先）
    var mainEl2 = document.querySelector(".main") || document.body;
    var more = document.createElement("button");
    more.className = "icon-btn";
    more.id = "mToolsToggle";
    more.type = "button";
    more.title = "展开工具条";
    more.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" '
      + 'stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'
      + '<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/>'
      + '<circle cx="19" cy="12" r="1.4"/></svg>';
    var fsBtn = document.createElement("button");
    fsBtn.className = "icon-btn";
    fsBtn.id = "mFullscreen";
    fsBtn.type = "button";
    fsBtn.title = "全屏（隐藏浏览器工具栏）";
    fsBtn.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" '
      + 'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" aria-hidden="true">'
      + '<path d="M4 9V5h4M16 5h4v4M20 15v4h-4M8 19H4v-4"/></svg>';
    var mbActs = document.querySelector(".menubar .mb-acts");
    var anchor = mbActs || document.querySelector(".menubar");
    if (anchor) {
      // 手机端左上角「‹ 作品」：回工作台（否则进了编辑器就出不去）
      var back = document.createElement("button");
      back.className = "icon-btn";
      back.id = "mHomeBack";
      back.type = "button";
      back.title = "返回作品列表";
      back.innerHTML = '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" '
        + 'stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'
        + '<path d="M14.5 5.5L8 12l6.5 6.5"/></svg>';
      back.addEventListener("click", function () {
        if (window.__myonlShowHome) window.__myonlShowHome();
      });
      anchor.parentNode.insertBefore(back, anchor.parentNode.firstChild);
      anchor.parentNode.insertBefore(fsBtn, anchor);
      anchor.parentNode.insertBefore(more, anchor);
      // P103：390 宽的顶栏原来只有「‹」贴左、「文件 ⛶ ⋯」贴右，中间空 300px 一片死黑。
      // 中间放当前文件名（#filePath 由编辑器自己维护，切标签会变），既填空又是有用的信息。
      var fpEl = document.getElementById("filePath");
      var titleEl = document.createElement("span");
      titleEl.className = "m-title";
      var syncTitle = function () {
        var t = ((fpEl && fpEl.textContent) || "").trim();
        titleEl.textContent = t;
        if (t) titleEl.title = t;
      };
      syncTitle();
      if (fpEl && window.MutationObserver) {
        new MutationObserver(syncTitle).observe(fpEl, {
          childList: true, characterData: true, subtree: true
        });
      }
      anchor.parentNode.insertBefore(titleEl, fsBtn);
      more.addEventListener("click", function () {
        var open = mainEl2.classList.toggle("m-tools-open");
        more.classList.toggle("active", open);
        more.title = open ? "收起工具条" : "展开工具条";
        if (open) closeDrawers();
      });
      fsBtn.addEventListener("click", function () {
        // 手机上「竖屏必须全屏」：进全屏后浏览器工具栏消失，视口高度才是整块屏幕。
        var el = document.documentElement;
        var req = el.requestFullscreen || el.webkitRequestFullscreen || el.msRequestFullscreen;
        if (!req) return;
        var p = req.call(el);
        if (p && p.then) p.catch(function () {});
      });
    }

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeDrawers();
    });

    // 搜索框在手机上收成一个图标，点一下才展开（不然 390 宽塞不下菜单 + 搜索 + 入口）
    var sWrap = $("mbSearchWrap");
    if (sWrap) {
      sWrap.addEventListener("click", function () {
        if (!mobileMQ.matches || sWrap.classList.contains("open")) return;
        sWrap.classList.add("open");
        var inp = $("mbSearchInput");
        if (inp) { setTimeout(function () { inp.focus(); }, 0); }
      });
      document.addEventListener("click", function (e) {
        if (!sWrap.classList.contains("open")) return;
        if (sWrap.contains(e.target)) return;
        sWrap.classList.remove("open");
      });
    }
  }

  // P65 诊断口：手机上的定位偏差必须靠数据判，不靠猜。
  // 加 ?diag=1 才显示（普通用户看不到，验收脚本和真机排查用）。
  (function setupDiag() {
    if (location.search.indexOf("diag=1") < 0) return;
    var d = document.createElement("div");
    d.style.cssText = "position:fixed;left:0;top:0;z-index:9999;background:#000c;"
      + "color:#7f7;font:11px/1.5 monospace;padding:6px;white-space:pre;pointer-events:none";
    document.body.appendChild(d);
    setInterval(function () {
      var t = document.querySelector(".m-tabbar");
      var r = t ? t.getBoundingClientRect() : null;
      var cs = t ? getComputedStyle(t) : null;
      d.textContent = [
        "inner " + window.innerWidth + "x" + window.innerHeight,
        "vv " + (window.visualViewport
          ? Math.round(window.visualViewport.width) + "x" + Math.round(window.visualViewport.height)
            + " s" + window.visualViewport.scale.toFixed(2) : "-"),
        "dpr " + (window.devicePixelRatio || 1),
        "body " + document.body.scrollHeight + " doc " + document.documentElement.scrollHeight,
        "tab " + (r ? "top" + Math.round(r.top) + " h" + Math.round(r.height)
          + " gap" + Math.round(window.innerHeight - r.bottom) : "-"),
        "css " + (cs ? cs.height + " / bottom " + cs.bottom : "-"),
      ].join("\n");
    }, 400);
  })();

  function syncMobileLayout() {
    if (mobileMQ.matches) {
      buildMobileUI();
      buildKeybar();
    } else {
      closeDrawers();
      if (keybarEl) keybarEl.classList.remove("show");
      document.body.classList.remove("m-kb-open");
    }
  }
  // ---- 手机键盘快捷条：@ 系列指令 + 标点 + 缩进 + 撤销。手机上打 "@choice:" / "@[名字]" 太慢。----
  var keybarEl = null;
  var KB_KEYS = [
    ["hash", "#", "# ", null], ["gt", ">", "> ", null], ["lb", "[", "[", null], ["rb", "]", "]", null],
    ["at", "@", "@", null],
    ["bg", "@bg", "@bg ", null],
    ["show", "@show", "@show ", null],
    ["chapter", "@chapter", "@chapter ", null],
    ["voice", "@voice", "@voice ", null],
    ["choice", "@choice:", "@choice:\n    ", null],
    ["if", "@if", "@if ", null], ["set", "@set", "@set ", null],
    ["label", "@label", "@label ", null],
    ["transition", "@transition", "@transition ", null],
    ["fg", "@fg", "@fg ", null],
    ["arrow", "→", "-> ", null],
    ["indent", "缩进", null, "indent"],
    ["newline", "换行", "\n", null],
    ["undo", "撤销", null, "undo"]
  ];

  function insertAtCursor(text) {
    var e = $("source");
    if (!e) return;
    e.focus();
    var s = e.selectionStart;
    if (typeof s !== "number") s = e.value.length;
    var t = e.selectionEnd;
    if (typeof t !== "number") t = s;
    // 手机上没法把光标精确挪到行尾：点 @bg 若插在一句台词中间，整行就被撕成两半。
    // 指令键（以 @ 开头）遇到「光标前这一行已有内容」时，先自己换一行再插。
    if (text && text.charAt(0) === "@") {
      var lineStart = e.value.lastIndexOf("\n", s - 1) + 1;
      var prefix = e.value.slice(lineStart, s);
      if (prefix.trim() !== "") {
        text = "\n" + text;
        s = t = s;
      }
    }
    e.setRangeText(text, s, t, "end");
    e.dispatchEvent(new Event("input", { bubbles: true }));
    e.dispatchEvent(new Event("keyup", { bubbles: true }));
  }

  function indentCurrentLine() {
    var e = $("source");
    if (!e) return;
    e.focus();
    var s = e.selectionStart || 0;
    var lineStart = e.value.lastIndexOf("\n", s - 1) + 1;
    e.setRangeText("    ", lineStart, lineStart, "end");
    e.selectionStart = e.selectionEnd = s + 4;
    e.dispatchEvent(new Event("input", { bubbles: true }));
  }

  // 键盘弹起时（尤其 iOS 不缩 viewport）把快捷条顶到键盘上方，dock / 状态栏让位
  function syncKeyboardOffset() {
    var vv = window.visualViewport;
    var gap = 0;
    if (vv) gap = Math.max(0, window.innerHeight - (vv.height + vv.offsetTop));
    var kbOpen = gap > 80;
    if (keybarEl) keybarEl.style.bottom = (kbOpen ? Math.round(gap) : 30) + "px";
    document.body.classList.toggle("m-kb-open", kbOpen);
  }

  function buildKeybar() {
    if (keybarEl) return;
    keybarEl = document.createElement("div");
    keybarEl.className = "m-keybar";
    KB_KEYS.forEach(function (k) {
      var b = document.createElement("button");
      b.type = "button";
      b.id = "m-kb-" + k[0];
      b.className = "m-kb" + (k[2] ? "" : " act");
      b.textContent = k[1];
      // pointerdown + preventDefault：点快捷键时输入框不能失焦，否则插入位置丢失
      b.addEventListener("pointerdown", function (ev) { ev.preventDefault(); });
      b.addEventListener("click", function () {
        if (k[3] === "indent") indentCurrentLine();
        else if (k[3] === "undo") { try { document.execCommand("undo"); } catch (err) {} }
        else insertAtCursor(k[2]);
        syncKeyboardOffset();
      });
      keybarEl.appendChild(b);
    });
    document.body.appendChild(keybarEl);

    var src = $("source");
    if (src) {
      src.addEventListener("focus", function () {
        if (!mobileMQ.matches) return;
        keybarEl.classList.add("show");
        document.body.classList.add("m-typing");
        syncKeyboardOffset();
      });
      src.addEventListener("blur", function () {
        // 点快捷条本身不该收起来（pointerdown 已 preventDefault，正常不会失焦）
        setTimeout(function () {
          if (document.activeElement === src || keybarEl.contains(document.activeElement)) return;
          keybarEl.classList.remove("show");
          document.body.classList.remove("m-typing", "m-kb-open");
          if (keybarEl) keybarEl.style.bottom = "30px";
        }, 60);
      });
    }
    if (window.visualViewport) {
      window.visualViewport.addEventListener("resize", syncKeyboardOffset);
      window.visualViewport.addEventListener("scroll", syncKeyboardOffset);
    }
  }

  // 所有函数/变量都就位后再初始化一次（var 提升会让早调用拿到 undefined）
  if (mobileMQ.addEventListener) mobileMQ.addEventListener("change", syncMobileLayout);
  else if (mobileMQ.addListener) mobileMQ.addListener(syncMobileLayout);
  syncMobileLayout();

  // 状态栏版本号：问后端要（engine.__version__ 是唯一来源）。
  // 纯静态打开时没有后端，就老实写「本地」—— 不在页面上瞎报一个 rcNN。
  (async function fillVersion() {
    const el = document.getElementById("sbVersion");
    if (!el) return;
    try {
      const r = await fetch("/api/version", {cache: "no-store"});
      const isJson = (r.headers.get("content-type") || "").toLowerCase().includes("json");
      if (r.ok && isJson) {
        const d = await r.json();
        if (d && d.version) { el.textContent = "MYONL v" + d.version; return; }
      }
    } catch (e) { /* 静态模式没有这个端点 */ }
    el.textContent = "MYONL · 本地";
  })();
})();
