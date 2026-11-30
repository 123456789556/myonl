/* P309/P310：素材面板的两块扩展（不往 editor_main.js 里塞）。
 * 1) 图片卡右上「设为封面」；素材栏新增「换封面」按钮（从电脑选图）
 * 2) 素材列表底部「其他作品 · 点一下借过来」：点一下复制进当前工程，不覆盖同名
 * 宿主只加一行 afterRender 钩子，其余都在这里；没有后端（静态打开）就静默不显示。
 */
(function () {
  var borrowed = null, loading = null, lastGood = 0, coverNow = "", busy = false, expanded = false;
  var coverSheetBtn = null;

  function toast(msg, err) {
    try { if (window.__editor && window.__editor.toast) window.__editor.toast(msg, !!err); } catch (e) {}
  }

  function syncAutoBtn() {
    var b = document.getElementById("assetCoverAutoBtn");
    if (b) b.style.display = coverNow ? "" : "none";
  }

  function api(url, body) {
    var opt = body
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
      : { cache: "no-store" };
    return fetch(url, opt).then(function (r) {
      var ct = (r.headers.get("content-type") || "").toLowerCase();
      if (ct.indexOf("json") < 0) throw new Error("没有后端");
      return r.json().then(function (d) { d._status = r.status; return d; });
    });
  }

  function injectHeadBtn() {
    var head = document.getElementById("assetPane") && document.getElementById("assetPane").querySelector(".asset-head");
    if (!head || document.getElementById("assetCoverBtn")) return;
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "icon-btn";
    btn.id = "assetCoverBtn";
    btn.title = "换作品封面（从电脑选一张图）";
    btn.innerHTML = '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.4" y="3.2" width="11.2" height="9.6" rx="1.6"/><path d="M2.8 11.2l3-3.2 2.6 2.4 2.2-2 2.4 2.4"/></svg>';
    var auto = document.createElement("button");
    auto.type = "button";
    auto.className = "icon-btn";
    auto.id = "assetCoverAutoBtn";
    auto.title = "恢复自动封面（优先用背景图）";
    auto.style.display = "none";
    auto.innerHTML = '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8a5 5 0 1 1 1.6 3.7"/><path d="M3 12V9h3"/></svg>';
    auto.addEventListener("click", function () {
      if (busy) return;
      busy = true;
      api("/api/cover", { name: "" }).then(function (d) {
        if (!d.ok) throw new Error(d.message || "没清掉");
        coverNow = "";
        syncAutoBtn();
        document.querySelectorAll(".cover-chip").forEach(function (c) {
          c.textContent = "设为封面"; c.setAttribute("data-cover", "设为封面");
          c.classList.remove("on");
        });
        toast("恢复自动封面了");
      }).catch(function (e) { toast(e.message || String(e), true); }).then(function () { busy = false; });
    });
    var file = document.createElement("input");
    file.type = "file";
    file.accept = "image/png,image/jpeg,image/webp";
    file.style.display = "none";
    btn.addEventListener("click", function () { file.click(); });
    file.addEventListener("change", function () {
      var f = file.files && file.files[0];
      file.value = "";
      if (!f) return;
      uploadCover(f);
    });
    var videoBtn = document.createElement("button");
    videoBtn.type = "button";
    videoBtn.className = "icon-btn";
    videoBtn.id = "assetCoverVideoBtn";
    videoBtn.title = "从视频取一帧当封面（取 1/5 处，不经过后端）";
    videoBtn.innerHTML = '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.4" y="3.6" width="11.2" height="8.8" rx="1.4"/><path d="M6 6.4l4 1.6-4 1.6z"/></svg>';
    var video = document.createElement("input");
    video.type = "file";
    video.accept = "video/*";
    video.style.display = "none";
    videoBtn.addEventListener("click", function () { video.click(); });
    video.addEventListener("change", function () {
      var f = video.files && video.files[0];
      video.value = "";
      if (!f) return;
      toast("正在从视频取一帧…");
      grabVideoFrame(f, function (err, frame) {
        if (err) { toast(err.message || String(err), true); return; }
        uploadCover(frame);
      });
    });
    head.insertBefore(btn, document.getElementById("assetCollapse"));
    head.insertBefore(videoBtn, document.getElementById("assetCollapse"));
    head.insertBefore(auto, document.getElementById("assetCollapse"));
    head.appendChild(file);
    head.appendChild(video);
  }

  function grabVideoFrame(file, done) {
    var v = document.createElement("video");
    var url = URL.createObjectURL(file);
    var once = false;
    function end(err, out) {
      if (once) return;
      once = true;
      try { URL.revokeObjectURL(url); } catch (e) {}
      v.removeAttribute("src");
      done(err, out);
    }
    v.muted = true;
    v.playsInline = true;
    v.preload = "metadata";
    v.src = url;
    v.onerror = function () { end(new Error("这个视频格式浏览器解不开")); };
    v.onloadeddata = function () {
      var d = Number(v.duration);
      var t = isFinite(d) && d > 0.2 ? Math.min(1, Math.max(0.1, d * 0.2)) : 0.1;
      if (Math.abs(v.currentTime - t) < 0.02) draw(); else v.currentTime = t;
    };
    v.onseeked = draw;
    function draw() {
      try {
        var w = v.videoWidth || 1280, h = v.videoHeight || 720;
        var k = Math.min(1, 1280 / Math.max(w, h));
        var cv = document.createElement("canvas");
        cv.width = Math.max(1, Math.round(w * k));
        cv.height = Math.max(1, Math.round(h * k));
        cv.getContext("2d").drawImage(v, 0, 0, cv.width, cv.height);
        cv.toBlob(function (blob) {
          if (!blob) { end(new Error("取不到这一帧")); return; }
          var stamp = new Date().toISOString().replace(/\D/g, "").slice(0, 14);
          end(null, new File([blob], "封面_" + stamp + ".png", { type: "image/png" }));
        }, "image/png");
      } catch (e) { end(e); }
    }
    v.load();
  }

  function uploadCover(file) {
    var stamp = new Date().toISOString().replace(/\D/g, "").slice(0, 14);
    var ext = (file.name.split(".").pop() || "png").toLowerCase();
    if (["jpeg", "jpg"].indexOf(ext) >= 0) ext = "jpg";
    if (["png", "jpg", "webp"].indexOf(ext) < 0) ext = "png";
    var name = "封面_" + stamp;
    var rd = new FileReader();
    rd.onload = function () {
      var b64 = String(rd.result || "").split(",", 2)[1] || "";
      api("/api/import", { category: "images", filename: name + "." + ext, data_b64: b64 }).then(function (d) {
        if (!d.ok) throw new Error(d.message || "导入失败");
        return api("/api/cover", { name: d.name });
      }).then(function (d) {
        if (!d.ok) throw new Error(d.message || "封面没设上");
        coverNow = d.cover || "";
        syncAutoBtn();
        toast("封面换成这张了");
        if (window.__editor && window.__editor.refreshAssets) window.__editor.refreshAssets();
      }).catch(function (e) { toast(e.message || String(e), true); });
    };
    rd.readAsDataURL(file);
  }

  function sheetOpenName() {
    var sheet = document.querySelector(".m-sheet");
    if (!sheet || !sheet.classList.contains("on")) return "";
    var cap = sheet.querySelector(".m-sheet-cap");
    return cap ? cap.textContent.trim() : "";
  }

  function paintSheetCover() {
    if (!coverSheetBtn) return;
    var name = sheetOpenName();
    if (!name) return;
    var on = name === coverNow;
    coverSheetBtn.textContent = on ? "当前封面" : "设为封面";
    coverSheetBtn.disabled = on;
  }

  // P375：手机上每张素材卡右上角不再挂「设为封面」胶囊；点开大图后在这张卡的动作区设封面。
  // 桌面端保留 hover 角标，鼠标有悬停，不需要多一步。
  function ensureSheetCover() {
    if (!document.documentElement.classList.contains("m-shell")) return;
    var acts = document.querySelector(".m-sheet-acts");
    if (!acts) return;
    if (!acts.querySelector(".m-sheet-cover")) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "m-sheet-act m-sheet-cover";
      btn.textContent = "设为封面";
      btn.addEventListener("click", function () {
        var name = sheetOpenName();
        if (!name || busy || name === coverNow) return;
        busy = true;
        api("/api/cover", { name: name }).then(function (d) {
          if (!d.ok) throw new Error(d.message || "没设上");
          coverNow = name;
          syncAutoBtn();
          toast("「" + name + "」现在是这部作品的封面");
          paintSheetCover();
        }).catch(function (e) { toast(e.message || String(e), true); }).then(function () { busy = false; });
      });
      acts.insertBefore(btn, acts.firstChild);
      coverSheetBtn = btn;
    }
    paintSheetCover();
  }

  function watchSheetCover() {
    var sheet = document.querySelector(".m-sheet");
    if (!sheet) return false;
    ensureSheetCover();
    new MutationObserver(function () { ensureSheetCover(); }).observe(sheet, { attributes: true, attributeFilter: ["class"] });
    return true;
  }

  if (document.documentElement.classList.contains("m-shell")) {
    if (!watchSheetCover()) {
      var sheetWatch = new MutationObserver(function () {
        if (watchSheetCover()) sheetWatch.disconnect();
      });
      sheetWatch.observe(document.body, { childList: true, subtree: true });
    }
  }

  function decorateCover(body) {
    if (!body || body.dataset.extCat !== "images") return;
    api("/api/cover", null).then(function (d) {
      coverNow = (d && d.ok && d.cover) || "";
      syncAutoBtn();
      paintSheetCover();
    }).catch(function () {}).then(function () {
      body.querySelectorAll(".asset-card").forEach(function (card) {
        if (card.dataset.borrow) return;
        if (document.documentElement.classList.contains("m-shell")) return;
        var nm = card.querySelector(".nm");
        var name = nm ? nm.textContent : "";
        if (!name || card.querySelector(".cover-chip")) return;
        card.style.position = "relative";
        var chip = document.createElement("button");
        chip.type = "button";
        chip.className = "cover-chip";
        chip.textContent = name === coverNow ? "当前封面" : "设为封面"; chip.setAttribute("data-cover", chip.textContent);
        if (name === coverNow) chip.classList.add("on");
        var touchX = 0, touchY = 0;
        function setCover(e) {
          e.preventDefault();
          e.stopPropagation();
          if (busy) return;
          busy = true;
          api("/api/cover", { name: name }).then(function (d) {
            if (!d.ok) throw new Error(d.message || "没设上");
            coverNow = name;
            syncAutoBtn();
            toast("「" + name + "」现在是这部作品的封面");
            body.querySelectorAll(".cover-chip").forEach(function (c) {
              var on = c.parentNode.querySelector(".nm").textContent === coverNow;
              c.textContent = on ? "当前封面" : "设为封面"; c.setAttribute("data-cover", c.textContent);
              c.classList.toggle("on", on);
            });
          }).catch(function (err) { toast(err.message || String(err), true); }).then(function () { busy = false; });
        }
        chip.addEventListener("click", setCover);
        // 素材卡本身可拖，触摸落点在这类可拖父元素上时浏览器不再合成 click；直接认 touchend。
        chip.addEventListener("touchstart", function (e) { var t = e.touches[0]; touchX = t.clientX; touchY = t.clientY; }, { passive: true });
        chip.addEventListener("touchend", function (e) {
          var t = e.changedTouches[0];
          if (Math.abs(t.clientX - touchX) > 10 || Math.abs(t.clientY - touchY) > 10) return;
          setCover(e);
        }, { passive: true });
        card.appendChild(chip);
      });
    });
  }

  function thumbOf(p, cat, name) {
    return "/api/thumb?project=" + encodeURIComponent(p) + "&category=" + encodeURIComponent(cat) + "&name=" + encodeURIComponent(name);
  }

  function loadBorrow(force) {
    if (!force && borrowed && Date.now() - lastGood < 20000) return Promise.resolve(borrowed);
    if (loading) return loading;
    loading = api("/api/assets/borrow", null).then(function (d) {
      borrowed = (d && d.ok && d.projects) || [];
      lastGood = Date.now();
      return borrowed;
    }).catch(function () {
      borrowed = [];
      return borrowed;
    }).then(function (v) { loading = null; return v; });
    return loading;
  }

  function paintBorrow(body, cat, query) {
    body.querySelectorAll("[data-borrow-group], [data-borrow-card]").forEach(function (n) { n.remove(); });
    if (!body || body.dataset.extCat !== cat) return;
    loadBorrow(false).then(function (projects) {
      if (body.dataset.extCat !== cat) return;
      var q = String(query || "").trim().toLowerCase();
      var rows = [];
      (projects || []).forEach(function (p) {
        (p[cat] || []).forEach(function (name) {
          if (!q || name.toLowerCase().indexOf(q) >= 0) rows.push({ project: p.project, name: name });
        });
      });
      if (!rows.length) return;
      var head = document.createElement("div");
      head.setAttribute("data-borrow-group", "1");
      head.style.cssText = "grid-column:1/-1;margin:10px 0 0;padding-top:8px;border-top:1px solid var(--surface0);font-size:11px;color:var(--overlay0);display:flex;justify-content:space-between;gap:8px;cursor:" + (rows.length > 8 && !expanded ? "pointer" : "default");
      var t = document.createElement("span");
      t.textContent = "其他作品 · 点一下借过来";
      var n = document.createElement("span");
      n.textContent = rows.length > 8 && !expanded ? ("看全部 " + rows.length + " 个 ›") : (rows.length + " 个");
      if (rows.length > 8 && !expanded) {
        head.addEventListener("click", function () { expanded = true; paintBorrow(body, cat, query); });
      }
      head.appendChild(t); head.appendChild(n);
      body.appendChild(head);
      rows.slice(0, expanded ? 120 : 8).forEach(function (r) {
        var card = document.createElement("div");
        card.className = "asset-card";
        card.setAttribute("data-borrow-card", "1");
        card.style.cursor = "pointer";
        card.title = "从「" + r.project + "」借「" + r.name + "」（复制一份进当前作品）";
        if (cat === "audio") {
          var ph = document.createElement("div");
          ph.className = "ph";
          ph.textContent = "♪";
          card.appendChild(ph);
        } else if (cat === "fonts") {
          var fa = document.createElement("div");
          fa.className = "ph";
          fa.textContent = "Aa";
          card.appendChild(fa);
        } else {
          var img = document.createElement("img");
          img.loading = "lazy";
          img.alt = r.name;
          img.src = thumbOf(r.project, cat, r.name);
          card.appendChild(img);
        }
        var nm = document.createElement("div");
        nm.className = "nm";
        nm.textContent = r.name;
        card.appendChild(nm);
        var from = document.createElement("div");
        from.textContent = "来自 " + r.project + " · 借";
        from.style.cssText = "font-size:10px;color:var(--overlay0);padding:0 6px 4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis";
        card.appendChild(from);
        card.addEventListener("click", function () {
          if (busy) return;
          busy = true;
          card.style.opacity = ".55";
          api("/api/assets/borrow", { project: r.project, category: cat, name: r.name }).then(function (d) {
            if (d._status === 409 || d.code === "ASSET_EXISTS") throw new Error("当前作品里已经有「" + r.name + "」，没有覆盖");
            if (!d.ok) throw new Error(d.message || "没借过来");
            borrowed = null;
            toast("借过来了：「" + r.name + "」");
            if (window.__editor && window.__editor.refreshAssets) window.__editor.refreshAssets();
          }).catch(function (e) { card.style.opacity = ""; toast(e.message || String(e), true); }).then(function () { busy = false; });
        });
        body.appendChild(card);
      });
    });
  }

  // P338：素材卡详情。原来卡片只有一张图 + 名字，大小、尺寸、加入时间全看不见；
  // 现在宿主渲染完后再补一行小字，点卡片能看完整信息。
  function humanBytes(n) {
    n = Number(n) || 0;
    if (n >= 1073741824) return (n / 1073741824).toFixed(2) + " GB";
    if (n >= 1048576) return (n / 1048576).toFixed(1) + " MB";
    if (n >= 1024) return Math.round(n / 1024) + " KB";
    return n + " B";
  }
  function stamp(sec) {
    if (!sec) return "未记录";
    var d = new Date(Number(sec) * 1000);
    function p(v) { return (v < 10 ? "0" : "") + v; }
    return (d.getMonth() + 1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }
  function durText(s) {
    s = Math.round(Number(s) || 0);
    return Math.floor(s / 60) + ":" + ((s % 60) < 10 ? "0" : "") + (s % 60);
  }
  function shortMeta(m) {
    var out = [humanBytes(m.bytes)];
    if (m.width && m.height) out.push(m.width + "×" + m.height);
    else if (m.duration != null) out.push(durText(m.duration));
    return out.join(" · ");
  }
  function openMeta(cat, name, m) {
    var typ = { images: "图片", videos: "视频帧", anims: "动画帧", audio: "音频",
                fonts: "字体", movies: "视频" }[cat] || cat;
    var lines = ["名称：" + name, "类型：" + typ, "大小：" + humanBytes(m.bytes)];
    if (m.width && m.height) lines.push("尺寸：" + m.width + " × " + m.height);
    else if (m.duration != null) lines.push("时长：" + durText(m.duration));
    else lines.push("尺寸 / 时长：未记录");
    lines.push("加入：" + stamp(m.added_at));
    lines.push("文件：" + (m.path || name));
    lines.push("来源：导入时已复制进工程，删掉原文件不影响作品");
    if (!m.valid) lines.push("状态：这个文件现在解不开（" + (m.reason || "内容损坏") + "）");
    if (window.MYONLDialog && window.MYONLDialog.info) {
      window.MYONLDialog.info({ title: "素材详情", msg: lines.join("\n") });
    } else {
      toast(name + " · " + shortMeta(m));
    }
  }
  function decorateMeta(body, cat) {
    if (!body || !cat || cat === "characters") return;
    api("/api/assets/meta?category=" + encodeURIComponent(cat), null).then(function (d) {
      if (!d || !d.ok) throw new Error(d && d.message || "没有元数据");
      var map = d.meta || {};
      if (body.dataset.extCat !== cat) return;   // 宿主已经切到别的分类，别把旧数据贴上来
      body.querySelectorAll(".asset-card").forEach(function (card) {
        if (card.dataset.borrow || card.dataset.metaBound) return;
        var nm = card.querySelector(".nm");
        var name = nm ? nm.textContent : "";
        var m = map[name];
        if (!name || !m) return;
        card.dataset.metaBound = "1";
        var line = document.createElement("div");
        line.className = "asset-meta";
        line.textContent = shortMeta(m);
        line.style.cssText = "padding:0 6px 5px;font-size:10px;line-height:1.4;color:var(--overlay0);" +
          "white-space:nowrap;overflow:hidden;text-overflow:ellipsis";
        card.appendChild(line);
        card.addEventListener("click", function (e) {
          if (e.target.closest && e.target.closest("button")) return;
          openMeta(cat, name, m);
        });
      });
    }).catch(function () { /* 静态打开 / 老服务端：没有元数据就不显示，不挡素材 */ });
  }

  function afterRender(body, cat, query) {
    injectHeadBtn();
    if (!body) return;
    body.dataset.extCat = cat || "";
    // 宿主同步渲染本地卡片；这里等一拍再挂角标 / 追加“其他作品”，不会被下一次 innerHTML 清掉误判
    setTimeout(function () {
      if (body.dataset.extCat !== (cat || "")) return;
      decorateMeta(body, cat || "");
      decorateCover(body);
      paintBorrow(body, cat || "", query || "");
    }, 0);
  }

  window.__MYONLAssetsExt = { afterRender: afterRender, reloadBorrow: function () { borrowed = null; return loadBorrow(true); } };
})();
