/* 运行日志（P510）—— 手机和桌面都能开一眼，看引擎此刻在做什么。
 *
 * 为什么要有这一页：桌面上早就有底部 Dock 的三个 tab（问题 / 输出 / 运行日志），手机上没有。
 * 而手机上最常撞的正是「点了没反应」—— 那时屏上什么都不变，只有日志能留下痕迹。
 *
 * 做法是不改老代码、加一层观察者：
 *   ① 包住 window.dockLog（toast、运行请求、导出进度本来就都走它），顺手存进环形缓冲；
 *   ② 盯住源码框，打字停下 500ms 跑一次体检，只记「新出现的」和「刚消失的」，不是每次全列一遍；
 *   ③ 真失败要认出来说真话（§8 不许假成功）：消息里带失败/错误/无法/超时的一律记 error。
 *
 * 上限 200 行：日志是给人扫一眼用的，滚到几百行之外没人看，还占内存。
 */
(function () {
  "use strict";

  var CAP = 200;
  var buf = [];
  var seq = 0;
  var openNow = false;
  var lintSeen = null;      // 上一次体检的 key 集合，用来算增删
  var lastPaintAt = 0;

  var ERR_RE = /失败|错误|无法|超时|不存在|没找到|error|fail|timeout/i;

  function pad(v) { return ("0" + v).slice(-2); }
  function stamp() {
    var d = new Date();
    return pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds());
  }

  function push(level, msg) {
    msg = String(msg == null ? "" : msg).replace(/\s+/g, " ").trim();
    if (!msg) return;
    var last = buf[buf.length - 1];
    // 同一句话 1.2 秒内连发（toast 叠提示、进度条每帧刷）只留一条
    if (last && last.msg === msg && Date.now() - last.at < 1200) return;
    if (level !== "error" && ERR_RE.test(msg)) level = "error";
    buf.push({ t: stamp(), at: Date.now(), lv: level || "info", msg: msg });
    seq++;
    if (buf.length > CAP) buf.splice(0, buf.length - CAP);
    if (openNow) laterPaint();
  }

  function laterPaint() {
    // 一次事件里可能连推好几条，合并到一帧再画
    var t = Date.now();
    if (t - lastPaintAt < 120) return;
    lastPaintAt = t;
    setTimeout(paint, 60);
  }

  // ---------- ① 包住 dockLog ----------
  function hookDock() {
    var raw = window.dockLog;
    if (!raw || raw.__mLogHook) return;
    var wrapped = function (channel, msg) {
      push("info", msg);
      return raw.apply(this, arguments);
    };
    wrapped.__mLogHook = true;
    window.dockLog = wrapped;
  }

  // ---------- ② 边写边查 ----------
  function lintOpts() {
    var a = (window.MYONLAssets && MYONLAssets.list) ? MYONLAssets.list() : null;
    var o = (a && a.length) ? { assets: a } : {};
    var shell = document.documentElement.classList.contains("m-shell");
    o.mobile = !!shell;
    return o;
  }

  function keyOf(i) { return i.level + "|" + i.code + "|" + (i.line || 0) + "|" + (i.name || ""); }

  function runLint(first) {
    var box = document.getElementById("source");
    if (!box || !window.MYONLLint) return;
    var r;
    try { r = MYONLLint.run(box.value, lintOpts()); } catch (e) { return; }
    var cur = {}, list = {};
    for (var k = 0; k < r.issues.length; k++) {
      var it = r.issues[k];
      cur[keyOf(it)] = it;
    }
    if (first || !lintSeen) {
      var e = r.counts.error, w = r.counts.warn;
      if (!r.issues.length) push("info", "体检通过：没查出问题");
      else push(e ? "error" : "warn", "体检：错误 " + e + " · 警告 " + w + " · 提示 " + r.counts.info);
      // 首次只列错误与警告，提示（未使用的角色、孤立 label）太多，扫一遍扫不完
      for (var j = 0; j < r.issues.length; j++) {
        var ii = r.issues[j];
        if (ii.level === "info") continue;
        list[keyOf(ii)] = 1;
        push(ii.level, "第 " + (ii.line || 0) + " 行 " + whyOf(ii));
      }
      lintSeen = cur;
      return;
    }
    // 之后只记增删
    var added = 0, gone = 0;
    for (var kk in cur) {
      if (lintSeen[kk]) continue;
      added++;
      if (cur[kk].level === "info") continue;
      push(cur[kk].level, "第 " + (cur[kk].line || 0) + " 行 " + whyOf(cur[kk]));
    }
    for (var k3 in lintSeen) {
      if (cur[k3]) continue;
      gone++;
    }
    if (!added && !gone) { lintSeen = cur; return; }
    if (added) push("warn", "新增 " + added + " 条问题");
    if (gone) push("info", "已消失 " + gone + " 条");
    lintSeen = cur;
  }

  function whyOf(i) {
    if (window.MYONLLint && MYONLLint.msgOf) {
      try { return MYONLLint.msgOf(i); } catch (e) {}
    }
    return (i.name || i.code || "") + "";
  }

  function watchSource() {
    var box = document.getElementById("source");
    if (!box) { setTimeout(watchSource, 500); return; }
    var timer = null;
    box.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () { runLint(false); }, 500);
    });
    setTimeout(function () { runLint(true); }, 1200);
  }

  // ---------- ③ 面板 ----------
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]; }); }

  function head() {
    var box = document.getElementById("source");
    var lines = box ? String(box.value || "").split("\n").length : 0;
    // 不写作品名：顶栏已经有身份了，这里再写一遍就是同一件事说两遍（§17.1）
    var bad = 0;
    for (var i = 0; i < buf.length; i++) if (buf[i].lv === "error") bad++;
    var bits = [];
    if (lines) bits.push(lines + " 行");
    bits.push("错误 " + bad);
    bits.push("共 " + buf.length + " 条");
    return bits.join(" · ");
  }

  function paint() {
    var list = document.getElementById("mlogList");
    var h = document.getElementById("mlogHead");
    if (!list) return;
    if (h) h.textContent = head();
    if (!buf.length) {
      list.innerHTML = '<div class="mlog-empty">还没有记录。改一句台词、存一次盘、导一次包，这里会自己往下走。</div>';
      return;
    }
    var rows = "";
    for (var i = buf.length - 1; i >= 0; i--) {   // 新的在上，不用滚到底
      var b = buf[i];
      rows += '<div class="mlog-row" data-lv="' + b.lv + '"><span class="mlog-t">' + b.t +
        '</span><span class="mlog-d"></span><span class="mlog-msg">' + esc(b.msg) + "</span></div>";
    }
    list.innerHTML = rows;
  }

  // index.html 已经顶到 599 行（目标 <600），所以这一页的骨架由脚本自己建，不占入口行数
  function ensureDom() {
    if (document.getElementById("logModal")) return;
    var m = document.createElement("div");
    m.className = "modal-mask";
    m.id = "logModal";
    m.style.display = "none";
    m.innerHTML = '<div class="modal modal-wide mlog"><div class="modal-title">运行日志</div>' +
      '<div class="mlog-head" id="mlogHead"></div><div class="mlog-list" id="mlogList"></div>' +
      '<div class="modal-actions"><button class="icon-btn" id="mlogClear" title="Clear · 清空日志">清空</button>' +
      '<button id="mlogClose">关闭</button></div></div>';
    document.body.appendChild(m);
  }

  function open() {
    ensureDom();
    var m = document.getElementById("logModal");
    if (!m) return;
    openNow = true;
    m.style.display = "";
    runLint(false);
    paint();
  }

  function close() {
    var m = document.getElementById("logModal");
    if (m) m.style.display = "none";
    openNow = false;
  }

  function clear() { buf.length = 0; paint(); }

  window.MYLog = { push: push, open: open, close: close, clear: clear, count: function () { return buf.length; } };
  // 别名：外部脚本习惯写 MYONLLog
  window.MYONLLog = window.MYLog;

  // ---------- ④ 存盘失败要留痕 ----------
  // 成功不记：打字停下就存一次，记了就刷屏；失败必须记，那是「刚才那句没存上」的唯一证据（§8 不许假成功）。
  function watchDraft() {
    var el = document.getElementById("mDraftBar");
    if (!el) { setTimeout(watchDraft, 500); return; }
    var last = el.getAttribute("data-state");
    new MutationObserver(function () {
      var st = el.getAttribute("data-state");
      if (st === last) return;
      if (st === "fail") push("error", "自动保存失败 · 状态栏点一下重试");
      if (st === "draft") push("warn", "存到了草稿，没进剧本文件");
      last = st;
    }).observe(el, { attributes: true, attributeFilter: ["data-state"] });
  }

  function boot() {
    hookDock();
    watchSource();
    watchDraft();
    ensureDom();
    var btn = document.getElementById("mlogClose");
    if (btn) btn.addEventListener("click", close);
    var cb = document.getElementById("mlogClear");
    if (cb) cb.addEventListener("click", clear);
    var mask = document.getElementById("logModal");
    if (mask) mask.addEventListener("mousedown", function (e) { if (e.target === mask) close(); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
