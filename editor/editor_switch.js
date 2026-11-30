/* ============================================================
   P219 桌面「换作品」
   ------------------------------------------------------------
   以前电脑端想换一部作品，唯一的办法是进设置中心改「工程目录」那一格路径，
   或者重新开一遍编辑器。可编辑器里明明有作品台（/api/home 就在返回
   games/* 的清单），只是从来没人把它接到桌面上 —— 前端 0 处调用。

   这里补一个入口：文件菜单 →「换作品」，把 games/ 下的工程列出来，
   点一行 POST /api/project，切成功就整页重载（切工程必须重载，前端状态
   全是按上一份剧本算的，不重载等于半新半旧）。

   只用 /api/home + /api/project 两条现有路由，不新增后端接口。
   样式全部内联：editor.css 已到行数上限，为一个弹窗去改它不划算。
   ============================================================ */
(function () {
  "use strict";
  if (window.__openProjectSwitch) return;

  var maskEl = null, boxEl = null, listEl = null, tipEl = null, busy = false;
  var popEl = null, popOff = null;   // P290：行内「⋯」小浮层

  function el(tag, css, text) {
    var n = document.createElement(tag);
    if (css) n.style.cssText = css;
    if (text != null) n.textContent = text;
    return n;
  }

  function postJSON(url, body) {
    return fetch(url, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (r) { return r.json().catch(function () { return {}; }); });
  }

  function ensure() {
    if (maskEl) return;
    maskEl = el("div", "position:fixed;inset:0;z-index:9000;background:rgba(8,12,20,.55);" +
      "display:flex;align-items:center;justify-content:center;padding:18px");
    maskEl.id = "projSwitchMask";
    boxEl = el("div", "width:min(420px,100%);max-height:min(70vh,560px);display:flex;flex-direction:column;" +
      "background:var(--bg-2,var(--mantle));border:1px solid var(--surface0);border-radius:4px;" +
      "box-shadow:0 18px 50px rgba(0,0,0,.45);overflow:hidden");
    var head = el("div", "padding:14px 16px 10px;border-bottom:1px solid var(--surface0)");
    head.appendChild(el("div", "font-size:15px;font-weight:600;color:var(--fg,var(--text))", "换一个作品"));
    tipEl = el("div", "margin-top:4px;font-size:12px;line-height:1.6;color:var(--subtext0)", "正在读作品列表…");
    head.appendChild(tipEl);
    boxEl.appendChild(head);
    listEl = el("div", "flex:1;overflow:auto;padding:6px");
    boxEl.appendChild(listEl);
    var foot = el("div", "padding:10px 16px 14px;display:flex;justify-content:flex-end;gap:8px;" +
      "border-top:1px solid var(--surface0)");
    var cancel = el("button", "height:32px;padding:0 14px;border-radius:4px;cursor:pointer;" +
      "background:transparent;border:1px solid var(--surface1);color:var(--subtext1)", "取消");
    cancel.type = "button";
    cancel.addEventListener("click", close);
    foot.appendChild(cancel);
    boxEl.appendChild(foot);
    maskEl.appendChild(boxEl);
    maskEl.addEventListener("click", function (e) { if (e.target === maskEl) close(); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && maskEl && maskEl.parentNode) close();
    });
    document.body.appendChild(maskEl);
  }

  function close() {
    if (maskEl && maskEl.parentNode) maskEl.parentNode.removeChild(maskEl);
    maskEl = boxEl = listEl = tipEl = null;
  }

  function coverBox(p) {
    var box = el("span", "flex:0 0 auto;width:44px;height:44px;border-radius:4px;overflow:hidden;" +
      "background:var(--surface0);display:flex;align-items:center;justify-content:center;" +
      "color:var(--subtext0);font-size:16px;font-weight:600", String(p.name || p.folder || "?").slice(0, 1));
    var img = new Image();
    img.alt = "";
    img.style.cssText = "width:100%;height:100%;object-fit:cover;display:block";
    img.onload = function () { box.textContent = ""; box.appendChild(img); };
    img.src = "/api/thumb?folder=" + encodeURIComponent(p.folder || "");
    return box;
  }

  function row(p) {
    var on = !!p.current;
    var r = el("button", "display:flex;align-items:center;gap:10px;width:100%;text-align:left;" +
      "padding:10px 12px;margin-bottom:4px;border-radius:4px;cursor:pointer;border:1px solid transparent;" +
      (on ? "background:rgba(14,99,156,.14);border-color:rgba(14,99,156,.45);" : "background:transparent;") +
      "color:var(--fg,var(--text))");
    r.type = "button";
    r.appendChild(coverBox(p));
    var name = el("span", "flex:1;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap",
      String(p.name || p.folder || ""));
    r.appendChild(name);
    r.appendChild(el("span", "font-size:12px;color:var(--subtext0);flex:0 0 auto", (p.says == null ? p.ins : p.says) + " 句"));
    if (on) r.appendChild(el("span", "font-size:12px;color:var(--blue);flex:0 0 auto", "现在这部"));
    // P290：行内「⋯」菜单 = 复制一份 / 改名（桌面工程入口，后端 /api/duplicate、/api/project/rename）
    var more = el("span", "flex:0 0 auto;width:32px;height:32px;display:inline-flex;align-items:center;" +
      "justify-content:center;border-radius:4px;cursor:pointer;color:var(--subtext0);font-size:16px;line-height:1", "⋯");
    more.setAttribute("role", "button");
    more.title = "复制 / 改名";
    more.addEventListener("click", function (e) {
      e.stopPropagation();
      openMore(p, more);
    });
    r.appendChild(more);
    if (!on) {
      r.addEventListener("mouseenter", function () { r.style.background = "var(--surface0)"; });
      r.addEventListener("mouseleave", function () { r.style.background = "transparent"; });
      r.addEventListener("click", function () { pick(p); });
    }
    return r;
  }

  function closePop() {
    if (popEl && popEl.parentNode) popEl.parentNode.removeChild(popEl);
    popEl = null;
    if (popOff) { document.removeEventListener("pointerdown", popOff, true); popOff = null; }
  }

  function openMore(p, anchor) {
    closePop();
    var rect = anchor.getBoundingClientRect();
    popEl = el("div", "position:fixed;z-index:9100;min-width:132px;background:var(--mantle);border:1px solid var(--surface0);" +
      "border-radius:4px;box-shadow:0 10px 30px rgba(0,0,0,.4);padding:4px");
    var items = [
      { label: "复制一份", act: function () { closePop(); actDup(p); } },
      { label: "改名", act: function () { closePop(); actRename(p); } }
    ];
    items.forEach(function (it) {
      var b = el("button", "display:block;width:100%;text-align:left;padding:8px 10px;border:0;background:transparent;" +
        "color:var(--fg,var(--text));font-size:13px;border-radius:4px;cursor:pointer", it.label);
      b.type = "button";
      b.addEventListener("mouseenter", function () { b.style.background = "rgba(255,255,255,.07)"; });
      b.addEventListener("mouseleave", function () { b.style.background = "transparent"; });
      b.addEventListener("click", it.act);
      popEl.appendChild(b);
    });
    document.body.appendChild(popEl);
    var pr = popEl.getBoundingClientRect();
    var left = Math.min(rect.left, window.innerWidth - pr.width - 12);
    var top = rect.bottom + 6;
    if (top + pr.height > window.innerHeight - 12) top = rect.top - pr.height - 6;
    popEl.style.left = left + "px";
    popEl.style.top = top + "px";
    popOff = function off(e) {
      if (popEl && !popEl.contains(e.target)) closePop();
    };
    document.addEventListener("pointerdown", popOff, true);
  }

  function actDup(p) {
    if (busy) return;
    busy = true;
    if (tipEl) tipEl.textContent = "正在复制「" + (p.name || "") + "」…";
    postJSON("/api/duplicate", { folder: p.folder || p.name || "" }).then(function (r) {
      busy = false;
      if (!r.ok) throw new Error(r.message || "复制失败");
      if (tipEl) tipEl.textContent = "已复制一份「" + (r.name || r.folder) + "」";
      loadList();
    }).catch(function (e) {
      if (tipEl) tipEl.textContent = "没复制成：" + ((e && e.message) || e);
    });
  }

  function actRename(p) {
    openRenameDlg(p);
  }

  function openRenameDlg(p) {
    if (busy) return;
    var oldName = String(p.name || p.folder || "");
    var dlg = el("div", "position:fixed;inset:0;z-index:9200;background:rgba(8,12,20,.55);" +
      "display:flex;align-items:center;justify-content:center;padding:18px");
    var box = el("div", "width:min(380px,100%);background:var(--bg-2,var(--mantle));border:1px solid var(--surface0);" +
      "border-radius:4px;box-shadow:0 18px 50px rgba(0,0,0,.45);padding:16px");
    box.appendChild(el("div", "font-size:15px;font-weight:600;color:var(--fg,var(--text))", "改个名字"));
    var inp = el("input", "width:100%;margin-top:10px;height:36px;padding:0 10px;border-radius:4px;" +
      "border:1px solid var(--surface1);background:var(--crust);color:var(--fg,var(--text));font-size:14px");
    inp.value = oldName;
    inp.setAttribute("maxlength", "20");
    inp.setAttribute("autocomplete", "off");
    box.appendChild(inp);
    var msg = el("div", "margin-top:8px;font-size:12px;line-height:1.6;color:var(--subtext0);min-height:18px");
    box.appendChild(msg);
    var foot = el("div", "margin-top:12px;display:flex;justify-content:flex-end;gap:8px");
    var cancel = el("button", "height:32px;padding:0 14px;border-radius:4px;cursor:pointer;background:transparent;" +
      "border:1px solid var(--surface1);color:var(--subtext1)", "取消");
    cancel.type = "button";
    var ok = el("button", "height:32px;padding:0 14px;border-radius:4px;cursor:pointer;background:var(--blue);color:#fff", "改名");
    ok.type = "button";
    foot.appendChild(cancel);
    foot.appendChild(ok);
    box.appendChild(foot);
    dlg.appendChild(box);
    document.body.appendChild(dlg);

    function close() { dlg.parentNode && dlg.parentNode.removeChild(dlg); }
    cancel.addEventListener("click", close);
    dlg.addEventListener("click", function (e) { if (e.target === dlg) close(); });

    function submit(confirm) {
      var v = String(inp.value || "").trim();
      if (!v || v === oldName) { close(); return; }
      busy = true;
      ok.disabled = true;
      postJSON("/api/project/rename", { folder: p.folder || oldName, name: v, confirm: !!confirm })
        .then(function (r) {
          if (r.ok) { location.reload(); return; }
          busy = false; ok.disabled = false;
          // 撞名：默认硬报错；后端带 suggest 时给「存为 原名_2」二次确认，取消什么都不做
          if (r.suggest) {
            msg.textContent = r.message || "已经有同名作品了";
            var old = foot.querySelector(".p290-saveas");
            if (old) old.parentNode.removeChild(old);
            var saveAs = el("button", "height:32px;padding:0 14px;border-radius:4px;cursor:pointer;" +
              "background:var(--blue);color:#fff;margin-left:8px", "存为「" + r.suggest + "」");
            saveAs.className = "p290-saveas";
            saveAs.type = "button";
            saveAs.addEventListener("click", function () { submit(true); });
            foot.insertBefore(saveAs, ok.nextSibling);
          } else {
            msg.textContent = r.message || "改名失败";
          }
        }).catch(function (e) {
          busy = false; ok.disabled = false;
          msg.textContent = "改名失败：" + ((e && e.message) || e);
        });
    }
    ok.addEventListener("click", function () { submit(false); });
    inp.addEventListener("keydown", function (e) { if (e.key === "Enter") submit(false); });
    inp.focus(); inp.select();
  }

  function pick(p) {
    if (busy) return;
    busy = true;
    if (tipEl) tipEl.textContent = "正在切到「" + (p.name || "") + "」…";
    // 桌面 /api/project 只收 {folder}（games/ 的直接子目录名），传绝对路径会被挡回来
    var abs = p.folder || "";
    postJSON("/api/project", { folder: abs }).then(function (r) {
      if (!r.ok) throw new Error(r.message || "切不过去");
      location.reload();          // 切工程必须整页重载，见文件头
    }).catch(function (e) {
      busy = false;
      if (tipEl) tipEl.textContent = "没切成：" + ((e && e.message) || e);
    });
  }

  function loadList() {
    listEl.innerHTML = "";
    fetch("/api/home").then(function (r) { return r.json(); }).then(function (d) {
      var rows = (d && d.projects) || [];
      rows.forEach(function (p) {
        if (!p.folder) p.folder = String(p.name || "");
      });
      if (!rows.length) {
        tipEl.textContent = "这个 games 目录里还没有作品";
        listEl.appendChild(el("div", "padding:18px 12px;font-size:13px;line-height:1.7;color:var(--subtext0)",
          "先「新建游戏」建一部，它会出现在这里。"));
        return;
      }
      tipEl.textContent = rows.length + " 个作品 · 点一行切过去（会自动重载）；⋯ 复制 / 改名";
      rows.forEach(function (p) { listEl.appendChild(row(p)); });
    }).catch(function (e) {
      if (tipEl) tipEl.textContent = "读不到作品列表：" + ((e && e.message) || e);
    });
  }

  window.__openProjectSwitch = function () {
    ensure();
    loadList();
  };
})();
