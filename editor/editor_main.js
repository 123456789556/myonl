(() => {
  const $ = (id) => document.getElementById(id);
  const source = $("source");
  const lineNumbers = $("lineNumbers");
  const sourceWrap = $("sourceWrap");
  const statusEl = $("status");
  const filePathEl = $("filePath");
  const previewWrap = $("previewWrap");
  const previewBar = $("previewBar");
  const jsonView = $("jsonView");
  const cardView = $("cardView");
  const errorOverlay = $("errorOverlay");
  const autocomplete = $("autocomplete");
  const btnRun = $("btnRun");
  // 纯函数工具层（editor_utils.js）：不接触本闭包状态，可独立演进/复用
  const {
    escapeText, lineIndent, _clKey, assetURL, thumbURL, el, field, selectField, row,
    iconBtn, summaryOf, fieldRow, mkInput, mkTextarea, mkSelect,
  } = window.MyonlEditorUtils;

  let debounceTimer = null;
  let lastError = null;
  // P10/P11：检查与预览的请求治理
  let checkAbort = null;        // 当前一轮检查/预览的取消句柄（新一次开始即取消旧的）
  let lastPreviewKey = "";      // 上一次成功预览的「路径 + 文本」，相同则跳过重复渲染
  let forcePreview = false;     // 手动「重载预览」时置位，强制忽略上面的去重
  // P12：预览取消标记。每个标签页固定 client，序号随每次检查/预览递增，
  // 服务端据此在帧间放弃已被新输入取代的旧渲染，避免 600ms 白跑。
  const previewClient = (window.crypto && crypto.randomUUID)
    ? crypto.randomUUID()
    : ("c" + Math.random().toString(36).slice(2) + Date.now().toString(36));
  let previewSeq = 0;

  // ---- P17 协同钩子：内容/光标变化广播（editor_pro.js 订阅）----
  const _changeFns = [];
  const _cursorFns = [];
  function _emitChange() { _changeFns.forEach(f => { try { f(); } catch (e) {} }); }
  function _emitCursor() {
    const line = source.value.slice(0, source.selectionStart).split("\n").length;
    _cursorFns.forEach(f => { try { f(line); } catch (e) {} });
  }

  // ---- E-2：撤销/重做历史栈（覆盖原生打字 + 卡片/拖拽/补全等程序化修改）----
  const _hist = { stack: [], idx: -1, typingTimer: null, max: 500 };
  function _histSnap() {
    return { v: source.value, s: source.selectionStart, e: source.selectionEnd };
  }
  function _histPush() {
    const cur = _histSnap();
    const top = _hist.stack[_hist.idx];
    if (top && top.v === cur.v && top.s === cur.s && top.e === cur.e) return;
    _hist.stack = _hist.stack.slice(0, _hist.idx + 1);
    _hist.stack.push(cur);
    if (_hist.stack.length > _hist.max) { _hist.stack.shift(); } else { _hist.idx++; }
  }
  function _histApply(snap) {
    source.value = snap.v;
    source.selectionStart = snap.s;
    source.selectionEnd = snap.e;
    source.dispatchEvent(new Event("input"));   // 派发 input：让 editor_pro.js 同步缓冲/脏标记
    _emitChange();
  }
  function undo() {
    clearTimeout(_hist.typingTimer);
    const top = _hist.stack[_hist.idx];
    if (!top || source.value !== top.v) _histPush();   // 打字中途先把当前压栈
    if (_hist.idx <= 0) return;
    _hist.idx--;
    _histApply(_hist.stack[_hist.idx]);
  }
  function redo() {
    clearTimeout(_hist.typingTimer);
    if (_hist.idx >= _hist.stack.length - 1) return;
    _hist.idx++;
    _histApply(_hist.stack[_hist.idx]);
  }
  // 程序化修改专用：压"修改前"→设值→压"修改后"，调用方自行 updateLineNumbers/scheduleCheck
  function setSourceValue(v, selStart, selEnd) {
    clearTimeout(_hist.typingTimer);
    _histPush();
    source.value = v;
    if (selStart != null) source.selectionStart = selStart;
    if (selEnd != null) source.selectionEnd = selEnd;
    _histPush();
  }
  // 文件加载/切换：不进撤销栈，直接重置历史
  function resetHistory() {
    _hist.stack = [_histSnap()];
    _hist.idx = 0;
    clearTimeout(_hist.typingTimer);
  }
  // 打字停顿 400ms 后压一次快照（一段连续输入 = 一个撤销步）
  source.addEventListener("input", () => {
    clearTimeout(_hist.typingTimer);
    _hist.typingTimer = setTimeout(_histPush, 400);
  });
  resetHistory();

  // ---- M1.5：Trae/VSCode 式面包屑（工程 › 文件 › 当前 @label） ----
  const breadcrumbEl = $("breadcrumb");
  function _bcProjectName() {
    try {
      const rootPath = (editorCfg && editorCfg.project_root) || "";
      const parts = String(rootPath).replace(/[\\/]+$/, "").split(/[\\/]/).filter(Boolean);
      return parts.length ? parts[parts.length - 1] : "工程";
    } catch (e) {
      return "工程";
    }
  }
  function updateBreadcrumb() {
    if (!breadcrumbEl) return;
    const items = [{ t: _bcProjectName(), cls: "dim" }];
    let rel = "";
    try {
      rel = (window.__proCurPath && window.__proCurPath()) || (filePathEl && filePathEl.textContent) || "";
    } catch (e) {}
    rel = String(rel || "").trim();
    items.push({ t: rel || "script.gal", cls: "cur" });
    const upTo = source.value.slice(0, source.selectionStart);
    const labels = upTo.match(/@label\s+([^\s#]+)/g);
    if (labels && labels.length) {
      items.push({ t: labels[labels.length - 1].replace(/@label\s+/, ""), cls: "label" });
    }
    breadcrumbEl.innerHTML = items.map((it, i) =>
      '<span class="bc-item ' + it.cls + '">' + escapeText(it.t) + "</span>" +
      (i < items.length - 1 ? '<span class="bc-sep">›</span>' : "")
    ).join("");
  }

  // ---- 行号 ----
  // 大剧本每次敲键都重建全部行号 DOM 是主要输入卡顿（3123 行实测约 150ms）；
  // 只有行数 / 错误行 / @include 行这三类可见状态变化时才重建，其余只更新当前行标记。
  let lineNoCount = -1;
  let lineNoErr = 0;
  let lineNoInc = "";
  let lineNumDirty = false;   // 行号刚重建，等高亮层就绪后需要一次全量对齐
  function incSignature(arr) {
    let sig = "";
    for (let i = 1; i <= arr.length; i++) {
      if (/^@include\s+\S+/.test(arr[i - 1].trim())) sig += i + ",";
    }
    return sig;
  }
  function updateLineNumbers() {
    const arr = source.value.split("\n");
    const errLine = lastError ? lastError.line : 0;
    const inc = incSignature(arr);
    if (arr.length === lineNoCount && errLine === lineNoErr && inc === lineNoInc) {
      markCurrentLine(cursorLineIndex());
      updateBreadcrumb();
      return;
    }
    let html = "";
    for (let i = 1; i <= arr.length; i++) {
      let cls = (lastError && lastError.line === i) ? 'ln err' : 'ln';
      if (/^@include\s+\S+/.test(arr[i - 1].trim())) cls += ' inc';  // @include 行号可点跳
      html += `<div class="${cls}" data-line="${i}">${i}</div>`;
    }
    lineNumbers.innerHTML = html;
    lineNoCount = arr.length;
    lineNoErr = errLine;
    lineNoInc = inc;
    // 软换行后每行高度不等，行号要逐行对齐高亮层真实高度
    lineNumDirty = true;
    scheduleLineNumHeights(0, arr.length, true);
    markCurrentLine(cursorLineIndex());
    updateBreadcrumb();
  }
  // 行号逐行等高：读写分两趟、且推迟到下一帧，避免读一次写一次触发 3124 次强制重排
  let numRaf = 0, numFrom = Infinity, numTo = -1, numAll = false;
  function scheduleLineNumHeights(from, count, all) {
    if (all) numAll = true;
    else {
      numFrom = Math.min(numFrom, Math.max(0, from || 0));
      numTo = Math.max(numTo, Math.max(0, from || 0) + (count || 0));
    }
    if (numRaf) return;
    numRaf = requestAnimationFrame(() => {
      numRaf = 0;
      const full = numAll, f = numFrom, t = numTo;
      numAll = false; numFrom = Infinity; numTo = -1;
      applyLineNumHeights(full ? 0 : f, full ? lineNumbers.children.length : t - f);
    });
  }
  function applyLineNumHeights(from, count) {
    const kids = lineNumbers.children;
    if (!kids.length) return;
    const ready = window.__hlLineReady ? window.__hlLineReady() : -1;
    const start = Math.max(0, from == null ? 0 : from);
    const end = Math.min(kids.length, start + (count == null ? kids.length : count));
    // 先只读一遍（同帧内不再插入写操作，避免强制重排）
    const hs = [];
    if (ready === kids.length && window.__hlLineMetrics) {
      for (let i = start; i < end; i++) hs.push(window.__hlLineMetrics(i).h);
    }
    for (let i = start; i < end; i++) {
      // 不要 toFixed：Chromium 会把 px 值向下取整到 1/64，逐行少 0.0156 累计 3000 行就偏 49px
      const h = hs[i - start] != null ? hs[i - start] + "px" : "";
      if (kids[i].style.height !== h) kids[i].style.height = h;
    }
    if (ready === kids.length) lineNumDirty = false;
  }
  window.addEventListener("myonl:hl-lines", (e) => {
    const d = e.detail || {};
    if (d.reset || lineNumDirty) scheduleLineNumHeights(0, lineNumbers.children.length, true);
    else scheduleLineNumHeights(d.from || 0, d.count || 0);
  });
  source.addEventListener("input", () => updateLineNumbers());
  source.addEventListener("scroll", () => {
    lineNumbers.scrollTop = source.scrollTop;
  });

  // ---- tab 切换 ----
  function switchTab(name) {
    document.querySelectorAll(".tab").forEach(t => {
      t.classList.toggle("active", t.dataset.tab === name);
    });
    const isSource = name === "source";
    sourceWrap.style.display = isSource ? "" : "none";
    source.style.display = isSource ? "" : "none";
    lineNumbers.style.display = isSource ? "" : "none";
    jsonView.classList.toggle("active", name === "json");
    cardView.classList.toggle("active", name === "card");
    if (name === "card") {
      enterCardView();
    }
  }
  document.querySelectorAll(".tab").forEach(tab => {
    tab.addEventListener("click", () => switchTab(tab.dataset.tab));
  });
  // P1：视图菜单（editor_shell.js）复用同一入口，卡片视图才会触发 enterCardView 渲染
  window.__switchTab = switchTab;

  // ---- 状态 ----
  function setStatus(ok, msg) {
    statusEl.textContent = msg;
    statusEl.className = "status " + (ok ? "ok" : "err");
  }
  // P43：后续流程（LetsGal 式）——从剧本解析 @label 与选项跳转目标
  function updateFlowNext(text) {
    const labels = [];
    const reLabel = /@label\s+([^\s#]+)/g;
    let m;
    while ((m = reLabel.exec(text)) !== null) labels.push(m[1]);
    const targets = [];
    const reChoice = /-\s*>\s*([^\s#]+)/g;
    while ((m = reChoice.exec(text)) !== null && targets.length < 8) targets.push(m[1]);
    const box = $("flowNextTargets");
    if (!box) return;
    const items = [...labels.map(l => ({t: l, kind: "label"})), ...targets.map(t => ({t, kind: "goto"}))];
    box.innerHTML = items.length
      ? items.map(i => `<span class="tgt">${i.kind === "label" ? "⚑ " : "→ "}${i.t}</span>`).join("")
      : "本章无跳转目标";
  }
  let _pulseTimer = null;
  function setPreviewBar(ok, msg) {
    const st = $("previewState");
    if (st) st.textContent = msg;
    previewBar.className = "preview-bar" + (ok ? "" : " err");
    // M1.5：保存/预览成功的轻微正反馈（0.6s 脉冲；不弹窗、可被 CSS 关闭）
    if (ok && /已保存|已更新|解析成功/.test(String(msg || ""))) {
      previewBar.classList.remove("pulse");
      void previewBar.offsetWidth;   // 重启动画
      previewBar.classList.add("pulse");
      clearTimeout(_pulseTimer);
      _pulseTimer = setTimeout(() => previewBar.classList.remove("pulse"), 700);
    }
  }

  // ---- 高亮错误行 ----
  function highlightError(line) {
    if (!line) {
      errorOverlay.style.display = "none";
      return;
    }
    const lineHeight = 1.6 * 14; // line-height * font-size
    // 软换行行高不等：按高亮层真实行顶/行高定位，否则错误行会越往下偏越多
    const ready = window.__hlLineReady ? window.__hlLineReady() : -1;
    const met = (ready === source.value.split("\n").length && window.__hlLineMetrics)
      ? window.__hlLineMetrics(line - 1) : null;
    const top = source.offsetTop + (met ? met.top : (line - 1) * lineHeight + 10) - source.scrollTop;
    errorOverlay.style.display = "block";
    errorOverlay.style.left = lineNumbers.offsetWidth + "px";
    errorOverlay.style.width = (source.offsetWidth - lineNumbers.offsetWidth) + "px";
    errorOverlay.style.top = top + "px";
    errorOverlay.style.height = (met ? met.h : lineHeight) + "px";
    // 滚动到错误行
    source.focus();
    source.scrollTop = window.__hlScrollTopForLine
      ? window.__hlScrollTopForLine(line, 0) : (line - 1) * lineHeight;
  }
  source.addEventListener("scroll", () => { if (lastError) highlightError(lastError.line); });
  window.addEventListener("resize", () => { if (lastError) highlightError(lastError.line); });

  // ---- D1：底部 Dock 面板体系（问题 / 输出 / 运行日志）----
  const problemsPanel = $("problemsPanel");
  const problemsList = $("problemsList");
  const dockBadge = $("dockProblemBadge");
  const dockOutput = $("dockOutput");
  const dockRun = $("dockRun");
  const actProblemBadge = $("actProblemBadge");   // D2：活动栏「问题数」红徽标
  const actDirtyDot = $("actDirtyDot");           // D2：活动栏「未保存」黄点
  const actImportSpin = $("actImportSpin");       // D2：素材导入中转圈
  const DOCK_H_KEY = "moyul_dock_h";
  const DOCK_MAX_LINES = 500;
  let dockPane = "problems";     // 当前激活 tab
  let dockOpen = false;          // 面板显隐
  let lastProblemCount = 0;      // 问题数 0→N 跳变才自动弹出（手动关后不反复弹）

  function jumpToLine(line) {
    const lines = source.value.split("\n");
    const n = Math.max(1, Math.min(Number(line) || 1, lines.length));
    let pos = 0;
    for (let i = 0; i < n - 1; i++) pos += lines[i].length + 1;
    source.focus();
    source.setSelectionRange(pos, pos + (lines[n - 1] || "").length);
    source.scrollTop = window.__hlScrollTopForLine
      ? window.__hlScrollTopForLine(n, 3) : Math.max(0, (n - 4) * 22);
    highlightError(n);
  }

  function dockActivate(pane) {
    dockPane = pane;
    document.querySelectorAll("#dockTabs .dock-tab").forEach(function (t) {
      t.classList.toggle("active", t.dataset.pane === pane);
    });
    problemsPanel.querySelectorAll(".dock-pane").forEach(function (p) {
      p.classList.toggle("hidden", p.dataset.pane !== pane);
    });
    $("dockView").classList.toggle("hidden", pane !== "problems");   // A2：视图切换只在问题页出现
    const cur = problemsPanel.querySelector('.dock-pane[data-pane="' + pane + '"]');
    if (cur) cur.scrollTop = cur.scrollHeight;
  }

  function dockShow(open, pane) {
    dockOpen = !!open;
    problemsPanel.classList.toggle("hidden", !dockOpen);
    if (dockOpen && pane) dockActivate(pane);
  }
  window.__dockToggle = function () { dockShow(!dockOpen); };

  // 轻量日志 API：输出 / 运行日志共用（时间戳 + 文本行，500 行上限滚动）
  function dockLog(channel, msg) {
    const el = channel === "run" ? dockRun : dockOutput;
    if (!el) return;
    const d = new Date();
    const pad = function (v) { return ("0" + v).slice(-2); };
    const line = document.createElement("div");
    line.className = "dock-line";
    line.innerHTML = '<span class="dock-ts">' + pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds()) +
      '</span><span class="dock-msg">' + escapeText(msg) + "</span>";
    el.appendChild(line);
    while (el.children.length > DOCK_MAX_LINES) el.removeChild(el.firstChild);
    if (dockOpen && dockPane === (channel === "run" ? "run" : "output")) el.scrollTop = el.scrollHeight;
  }
  window.dockLog = dockLog;

  // ---- A2：问题面板「简单 / 详细」两视图（详细含指令原文与建议，可复制）----
  let problemItems = [];
  let problemView = "simple";
  try {
    const savedView = localStorage.getItem("moyul_problem_view");
    if (savedView === "detail") problemView = "detail";
  } catch (e) {}

  function sourceLineText(lineNo) {
    const lines = source.value.split("\n");
    const n = Number(lineNo) || 0;
    return n > 0 && n <= lines.length ? lines[n - 1] : "";
  }

  function problemText(it) {
    let out = (it.detail || it.message || "语法错误");
    const raw = sourceLineText(it.line);
    if (raw) out += "\n指令原文：" + raw;
    if (it.hint) out += "\n建议：" + it.hint;
    return out;
  }

  function copyProblem(it) {
    const done = function () { toast("已复制问题详情"); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(problemText(it)).then(done, function () { toast("复制失败，请手动选中", true); });
      return;
    }
    try {
      const ta = document.createElement("textarea");
      ta.value = problemText(it);
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      done();
    } catch (e) { toast("复制失败，请手动选中", true); }
  }

  function renderProblemRows() {
    problemsList.innerHTML = "";
    problemItems.forEach(function (it) {
      const row = document.createElement("div");
      row.className = "problem-row" + (problemView === "detail" ? " detail" : "");
      const summary = escapeText(it.summary || it.message || "语法错误");
      if (problemView === "simple") {
        row.innerHTML = '<span class="problem-line">第 ' + (Number(it.line) || "?") + ' 行</span>' +
          '<span class="problem-msg">' + summary + "</span>";
        row.addEventListener("click", function () { jumpToLine(it.line); });
      } else {
        const raw = escapeText(sourceLineText(it.line));
        row.innerHTML =
          '<div class="pd-head"><span class="problem-line">第 ' + (Number(it.line) || "?") + ' 行</span>' +
          '<span class="problem-msg">' + summary + "</span>" +
          '<button type="button" class="icon-btn pd-copy" title="Copy · 复制问题详情">复制</button></div>' +
          (raw ? '<div class="pd-raw">指令原文：' + raw + "</div>" : "") +
          (it.hint ? '<div class="pd-hint">建议：' + escapeText(it.hint) + "</div>" : "");
        // 详细视图：点行号区跳转，点「复制」只复制
        row.querySelector(".pd-copy").addEventListener("click", function (ev) {
          ev.stopPropagation();
          copyProblem(it);
        });
        row.querySelector(".pd-head").addEventListener("click", function () { jumpToLine(it.line); });
      }
      problemsList.appendChild(row);
    });
  }

  function setProblemView(view) {
    problemView = view === "detail" ? "detail" : "simple";
    document.querySelectorAll("#dockView .dock-seg").forEach(function (b) {
      b.classList.toggle("active", b.dataset.view === problemView);
    });
    try { localStorage.setItem("moyul_problem_view", problemView); } catch (e) {}
    renderProblemRows();
  }

  $("dockView").addEventListener("click", function (ev) {
    const seg = ev.target.closest(".dock-seg");
    if (seg) setProblemView(seg.dataset.view);
  });
  setProblemView(problemView);   // 恢复上次视图偏好（记忆 localStorage）

  // ---- D2：活动栏徽标（问题数 / 未保存 / 素材导入中）----
  // editor_pro.js 在脏状态变化时回调（该脚本先于本文件定义，调用时已可用）
  window.__actSetDirty = function (dirty) {
    if (actDirtyDot) actDirtyDot.classList.toggle("hidden", !dirty);
  };
  function setActImporting(on) {
    if (actImportSpin) actImportSpin.classList.toggle("hidden", !on);
  }

  function renderProblems(items) {
    const n = items && items.length ? items.length : 0;
    const sbp = $("sbProblems");
    if (sbp) { sbp.textContent = "⚠ " + n; sbp.className = n ? "sb-item warn" : "sb-item"; }
    dockBadge.textContent = n;
    dockBadge.classList.toggle("hidden", !n);
    actProblemBadge.textContent = n;
    actProblemBadge.classList.toggle("hidden", !n);
    problemItems = (items || []).slice();
    renderProblemRows();
    // 问题数 0→N 跳变时自动弹出并切到问题 tab；手动关闭期间不反复弹
    if (n > 0 && lastProblemCount === 0) dockShow(true, "problems");
    lastProblemCount = n;
  }

  // dock tab 切换 / 清空 / 关闭
  $("dockTabs").addEventListener("click", function (ev) {
    const tab = ev.target.closest(".dock-tab");
    if (tab) dockActivate(tab.dataset.pane);
  });
  $("dockClear").addEventListener("click", function () {
    const cur = problemsPanel.querySelector('.dock-pane[data-pane="' + dockPane + '"]');
    if (cur) cur.innerHTML = "";
  });
  $("dockClose").addEventListener("click", function () { dockShow(false); });

  // 顶部拖拽把手：120px ~ 60vh，记忆 localStorage
  function applyDockHeight(h) {
    // 上限 60vh；窗口很矮时再给编辑区留 300px，避免把正文压成一条缝
    const limit = Math.max(120, Math.min(window.innerHeight * 0.6, window.innerHeight - 300));
    problemsPanel.style.height = Math.max(120, Math.min(h, limit)) + "px";
  }
  try {
    const savedH = parseInt(localStorage.getItem(DOCK_H_KEY), 10);
    if (savedH) applyDockHeight(savedH);
  } catch (e) {}
  // 窗口变矮后，记忆的像素高度可能超过 60vh：不重新夹紧会把编辑器区压到 0，缩小时必须跟随重算
  window.addEventListener("resize", function () {
    if (!dockOpen) return;
    const h = parseFloat(problemsPanel.style.height) || problemsPanel.getBoundingClientRect().height;
    if (h) applyDockHeight(h);
  });
  let dockDrag = null;
  $("dockResize").addEventListener("mousedown", function (ev) {
    dockDrag = { y: ev.clientY, h: problemsPanel.getBoundingClientRect().height };
    ev.preventDefault();
  });
  window.addEventListener("mousemove", function (ev) {
    if (dockDrag) applyDockHeight(dockDrag.h + (dockDrag.y - ev.clientY));
  });
  window.addEventListener("mouseup", function () {
    if (!dockDrag) return;
    dockDrag = null;
    try { localStorage.setItem(DOCK_H_KEY, String(parseInt(problemsPanel.style.height, 10) || 0)); } catch (e) {}
  });

  // inspector / timeline 分区折叠（VSCode 式，记忆不落盘）
  const inspectorEl = $("inspector");
  $("inspectorToggle").addEventListener("click", function () {
    const collapsed = inspectorEl.classList.toggle("collapsed");
    $("inspectorToggle").textContent = collapsed ? "+" : "−";
  });
  const timelineEl = $("timeline");
  timelineEl.addEventListener("click", function (ev) {
    if (ev.target && ev.target.classList && ev.target.classList.contains("tl-title")) {
      timelineEl.classList.toggle("collapsed");
    }
  });

  // 多标签切换/打开文件时同步面包屑
  if (window.MutationObserver && $("editorTabs")) {
    new MutationObserver(updateBreadcrumb).observe($("editorTabs"), {
      childList: true, subtree: true, attributes: true,
    });
  }

  const sbProblemsEl = $("sbProblems");
  if (sbProblemsEl) {
    sbProblemsEl.addEventListener("click", function () {
      if (!problemsList.children.length) return;
      dockShow(true, "problems");
    });
  }

  // ---- 语法检查 + 预览（防抖 500ms）----
  // P10：一次防抖只发一次 /api/check（旧实现为了填 JSON 视图又重复请求一次，大剧本白付一遍解析与传输）
  // P11：新一轮检查会取消上一轮未完成的请求，旧结果不再覆盖新编辑，避免预览请求排队堆积
  function scheduleCheck(force) {
    if (force) forcePreview = true;
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      const forceNow = forcePreview;
      forcePreview = false;
      checkAndPreview(forceNow);
    }, 500);
  }

  // 手机/平板上，检查与试玩都按整部作品（script.gal 展开 @include）跑。
  // 只查当前文件会把「跳转到别的章节的 label」误报成不存在，作者看到的检查结果和成品不是一回事。
  function wholeScript(editorText) {
    if (!document.documentElement.classList.contains("m-shell")) return null;
    if (!window.MYONLFiles || !window.MYONLFiles.rootTextMap) return null;
    window.MYONLFiles.applyEditorText(null, editorText);
    return window.MYONLFiles.rootTextMap();
  }

  function mapCheckError(resp, map) {
    if (!map || !resp || !resp.line) return resp;
    var src = map[resp.line - 1];
    if (!src) return resp;
    return Object.assign({}, resp, { line: src.line, file: src.file, flatLine: resp.line });
  }

  function sameFile(a, b) {
    if (!a || !b) return true;
    var na = String(a).replace(/\\/g, "/");
    var nb = String(b).replace(/\\/g, "/");
    return na === nb || na.split("/").pop() === nb.split("/").pop();
  }

  async function checkAndPreview(force) {
    const editorText = source.value;
    const curPath = (window.__proCurPath && window.__proCurPath()) || undefined;
    let text = editorText;
    let sourceMap = null;
    let wholeRoot = null;
    if (document.documentElement.classList.contains("m-shell") && window.MYONLFiles) {
      try {
        var whole = wholeScript(editorText);
        if (whole) { text = whole.text; sourceMap = whole.map; wholeRoot = whole.root; }
      } catch (e) {
        checkAbort = null;
        lastError = null;
        setStatus(false, "剧本文件不完整");
        setPreviewBar(false, String(e.message || e));
        highlightError(null);
        renderProblems([]);
        return;
      }
    } else if (window.__proRootPath && window.__proText) {
      // 桌面：文件树里正在编辑的是某一章时，检查/预览也从 script.gal 跑整部作品。
      // 章节自己的标签、跳转仍然按目录解析，不把 @include 拍平。
      const rootPath = window.__proRootPath();
      if (rootPath && curPath && rootPath !== curPath) {
        const rootText = window.__proText(rootPath);
        if (rootText && rootText.trim()) { text = rootText; wholeRoot = rootPath; }
      }
    }
    if (window.__proRootPath && !wholeRoot) {
      const rp = window.__proRootPath();
      if (rp && curPath === rp) wholeRoot = rp;
    }
    const checkPath = sourceMap ? undefined : (wholeRoot || curPath);
    const reqSeq = ++previewSeq;
    if (checkAbort) checkAbort.abort();
    const ctrl = new AbortController();
    checkAbort = ctrl;
    // 被新一轮取代或主动取消时，旧请求的后续步骤一律停手
    const stale = () => checkAbort !== ctrl || ctrl.signal.aborted;
    if (!text.trim()) {
      checkAbort = null;
      lastPreviewKey = "";
      window.__previewWholeRoot = false;
      setStatus(true, "空剧本");
      previewWrap.innerHTML = '<div class="preview-placeholder">输入剧本后自动预览</div>';
      setPreviewBar(true, "就绪");
      updateFlowNext("");   // 空剧本也要清掉上一文件的后续流程残留
      updateMissingBar();   // 同步清掉上一文件的缺素材条
      lastError = null;
      highlightError(null);
      renderProblems([]);
      updateLineNumbers();
      _emitChange();
      return;
    }
    // 检查进行中：预览栏切到进行态，避免仍显示上一轮的「解析成功 · 实时预览」
    setPreviewBar(true, "检查中…");
    // 语法检查
    let checkResp;
    try {
      checkResp = await fetch("/api/check", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({text, path: checkPath, client: previewClient, seq: reqSeq}),
        signal: ctrl.signal,
      }).then(r => r.json());
    } catch (e) {
      if (stale()) return;   // 主动取消不算失败，不弹错误
      setStatus(false, "检查请求失败");
      // 预览栏不能停在「检查中…」，否则看起来像一直在等结果
      setPreviewBar(false, "检查请求失败：无法连接编辑器服务，请稍后重试");
      return;
    }
    if (stale()) return;
    if (!checkResp.ok) {
      checkAbort = null;
      // 非语法错误（工程目录不可写、路径非法等）：给中文提示，不冒充「第 undefined 行」
      if (!checkResp.line) {
        lastError = null;
        const msg = checkResp.message || "未知错误";
        setStatus(false, "检查失败");
        setPreviewBar(false, `检查失败：${msg}`);
        highlightError(null);
        renderProblems([{
          line: 0,
          summary: msg,
          detail: checkResp.detail || "",
          hint: checkResp.hint || "请检查工程目录权限与文件路径",
          message: msg,
        }]);
        updateLineNumbers();
        return;
      }
      const mapped = mapCheckError(checkResp, sourceMap);
      const errLine = mapped.line || checkResp.line;
      const errFile = String(mapped.file || checkResp.file || "script.gal").replace(/\\/g, "/").split("/").pop();
      const activeFile = sourceMap
        ? (window.MYONLFiles ? window.MYONLFiles.activeName() : "")
        : (curPath || "");
      const inActive = sameFile(errFile, activeFile);
      const otherPrefix = inActive ? "" : (errFile + " 第 " + errLine + " 行：");
      lastError = inActive
        ? {line: errLine, file: errFile, message: mapped.message}
        : null;
      setStatus(false, inActive
        ? `语法错误 · 第 ${errLine} 行`
        : `语法错误 · ${errFile} 第 ${errLine} 行`);
      setPreviewBar(false, `解析失败：${errFile} 第 ${errLine} 行：${mapped.message}`);
      highlightError(inActive ? errLine : null);
      renderProblems([{
        line: inActive ? errLine : 0,
        summary: otherPrefix + (mapped.summary || mapped.message),
        detail: mapped.detail || "",
        hint: mapped.hint || "",
        message: mapped.message || "语法错误",
      }]);
      updateLineNumbers();
      return;
    }
    lastError = null;
    // 手机状态栏只有一格宽：长文案会把自己挤成半行，窄屏用短的
    const narrow = window.matchMedia && window.matchMedia("(max-width:860px), (max-height:520px), (pointer:coarse) and (hover:none) and (max-width:1400px)").matches;
    setStatus(true, narrow
      ? `检查无误 · ${checkResp.count} 条`
      : `${wholeRoot && wholeRoot !== curPath ? "整部作品 · " : ""}语法检查通过 · ${checkResp.count} 条指令`);
    highlightError(null);
    renderProblems([]);
    updateLineNumbers();
    updateFlowNext(text);
    _emitChange();
    updateMissingBar();  // 缺素材红字随剧本实时更新
    // 更新 JSON 视图：复用本次检查返回的 instructions
    jsonView.textContent = JSON.stringify(checkResp.instructions || checkResp, null, 2);
    // 预览：文本/文件/光标行都没变时不重复渲染（撤销/重做、重载同一文件、同一位置刷新等场景）
    // 光标行参与 key，是因为 T4 预览会按光标台词锚定，换行位置不同画面可能不同
    // 预览：整部作品时从 script.gal 的 @label start 起，不跟随正在编辑章节的光标行
    window.__previewWholeRoot = !!wholeRoot && wholeRoot !== curPath;
    const cursorLine = window.__previewWholeRoot ? 0 : text.slice(0, source.selectionStart).split("\n").length;
    const previewKey = (wholeRoot || curPath || "") + "\n" + cursorLine + "\n" + text;
    if (!force && previewKey === lastPreviewKey) {
      setPreviewBar(true, window.__previewWholeRoot ? "解析成功 · 整部作品预览" : "解析成功 · 实时预览");
      checkAbort = null;
      return;
    }
    // 预览（T4：editor_pro.js 把请求改写成「锚定 @label start / 光标台词」的小剧本）
    try {
      const blob = await fetch("/api/preview", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({text, frames: 30, path: checkPath,
                              client: previewClient, seq: reqSeq,
                              portrait: window.innerWidth < window.innerHeight}),
        signal: ctrl.signal,
      }).then(async r => {
        if (r.status === 422) {
          const err = await r.json();
          const m = mapCheckError(err, sourceMap);
          setPreviewBar(false, `解析失败：${String(m.file || "script.gal").replace(/\\/g, "/").split("/").pop()} 第 ${m.line || "?"} 行：${m.message}`);
          return null;
        }
        // 不是图就别当图用：离线版（手机 / 单文件 HTML）没有渲染服务，
        // /api/preview 回的是 JSON 提示。直接 blob() 塞进 <img> 只会得到一个破图图标。
        const ct = (r.headers.get("content-type") || "").toLowerCase();
        if (!ct.startsWith("image/")) {
          let msg = "这一版不渲染画面，想看画面请在电脑上打开";
          try {
            const j = await r.json();
            if (j && j.message) msg = j.message;
          } catch (e) { /* 不是 JSON 就用默认话 */ }
          return {__noimg: msg};
        }
        return r.blob();
      });
      if (stale()) return;
      if (blob && blob.__noimg) {
        previewWrap.innerHTML = "";
        const ph = document.createElement("div");
        ph.className = "preview-placeholder";
        ph.textContent = blob.__noimg;
        previewWrap.appendChild(ph);
        // 这不是报错，是「这一版就是不做渲染」——标红会让人以为自己点坏了
        setPreviewBar(true, blob.__noimg);
      } else if (blob) {
        const url = URL.createObjectURL(blob);
        previewWrap.innerHTML = `<img src="${url}" alt="预览">`;
        setPreviewBar(true, window.__previewWholeRoot ? "解析成功 · 整部作品预览" : "解析成功 · 实时预览");
        lastPreviewKey = previewKey;
        pushPreviewHistory(url, curPath);
      }
    } catch (e) {
      if (stale()) return;
      // 失败时清掉旧图，避免把上一轮画面当成这一版脚本的结果
      previewWrap.innerHTML = '<div class="preview-placeholder">预览请求失败，请稍后重试</div>';
      setPreviewBar(false, "预览请求失败：无法连接编辑器服务，请稍后重试");
    } finally {
      if (checkAbort === ctrl) checkAbort = null;
    }
  }

  source.addEventListener("input", () => {
    updateLineNumbers();
    hideAutocomplete();
    scheduleCheck();
  });
  source.addEventListener("click", _emitCursor);
  source.addEventListener("keyup", _emitCursor);

  // ===== P20 属性检查器：点源码行 → 表单改参数 → 源码/预览实时同步 =====
  let inspIdx = -1;
  let inspStamp = "";
  let inspSuppress = false;

  function cursorLineIndex() {
    const before = source.value.slice(0, source.selectionStart);
    return before.split("\n").length - 1;
  }
  function markCurrentLine(idx) {
    lineNumbers.querySelectorAll(".ln.cur").forEach(e => e.classList.remove("cur"));
    const el = lineNumbers.querySelector('.ln[data-line="' + (idx + 1) + '"]');
    if (el && !el.classList.contains("err")) el.classList.add("cur");
  }
  // ---- M1.5：素材晾衣绳（Asset Clothesline）----
  // 交互灵感：Tendedero（MIT）。只借「悬停滑出 + 悬挂卡片 + 点击即用」的想法，未复制其代码/名称/图标。
  // 能力：最近素材 / 置顶常用 / 点击或拖拽插入指令 / 预览历史。
  const clEl = $("clothesline");
  const clItemsEl = $("clItems");
  const clTrigger = $("clTrigger");
  const CL_PIN_KEY = "myonl_cl_pins";
  const CL_PREVIEW_MAX = 6;
  let clHideTimer = null;
  let clTab = "assets";
  let clPreviewHistory = [];
  let clPins = [];
  try {
    const raw = localStorage.getItem(CL_PIN_KEY);
    clPins = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(clPins)) clPins = [];
  } catch (e) { clPins = []; }
  function _clSavePins() {
    try { localStorage.setItem(CL_PIN_KEY, JSON.stringify(clPins)); } catch (e) {}
  }
  function _clAssetCards() {
    const all = [];
    (assets.images || []).forEach((n) => all.push({ cat: "images", name: n, ins: "@bg " + n }));
    // P131：视频走 file 形式，和素材页拖拽出来的指令保持一致
    (assets.videos || []).forEach((n) => all.push({ cat: "videos", name: n, ins: "@video " + n + " file" }));
    (assets.audio || []).forEach((n) => all.push({ cat: "audio", name: n, ins: "@music " + n }));
    (assets.anims || []).forEach((n) => all.push({ cat: "anims", name: n, ins: "@anim " + n }));
    const pinned = [];
    const rest = [];
    all.forEach((c) => {
      c.key = _clKey(c.cat, c.name);
      c.pinned = clPins.indexOf(c.key) >= 0;
      (c.pinned ? pinned : rest).push(c);
    });
    // 置顶的在前，其余最多凑 6 个；置顶已失效的从存储里清掉
    const validPins = clPins.filter((k) => all.some((c) => c.key === k));
    if (validPins.length !== clPins.length) { clPins = validPins; _clSavePins(); }
    return pinned.concat(rest).slice(0, 8);
  }
  function _clRenderAssets() {
    const cards = _clAssetCards();
    if (!cards.length) {
      clItemsEl.innerHTML = '<div class="cl-empty">还没有素材——把图片/音频拖进编辑器试试</div>';
      return;
    }
    cards.forEach((c) => {
      const card = document.createElement("div");
      card.className = "cl-card cat-" + c.cat + (c.pinned ? " pinned" : "");
      card.title = c.ins + "（点击插入 / 拖到左侧代码区）";
      card.draggable = true;
      const pin = document.createElement("button");
      pin.className = "cl-pin";
      pin.textContent = c.pinned ? "★" : "☆";
      pin.title = c.pinned ? "取消置顶" : "置顶：常用素材钉在绳子最左";
      pin.addEventListener("click", (ev) => {
        ev.stopPropagation();
        if (c.pinned) clPins = clPins.filter((k) => k !== c.key);
        else clPins.push(c.key);
        _clSavePins();
        refreshClothesline();
      });
      const thumb = document.createElement(c.cat === "audio" ? "div" : "img");
      if (c.cat === "audio") {
        thumb.className = "cl-audio";
        thumb.textContent = "♪";
      } else {
        thumb.src = assetURL(c.cat, c.name);
        thumb.alt = c.name;
        thumb.loading = "lazy";
      }
      const nm = document.createElement("div");
      nm.className = "cl-nm";
      nm.textContent = c.name;
      card.appendChild(pin);
      card.appendChild(thumb);
      card.appendChild(nm);
      card.addEventListener("click", () => {
        insertDirective(c.ins);
        hideClothesline();
      });
      card.addEventListener("dragstart", (ev) => {
        try {
          ev.dataTransfer.setData("text/plain", c.ins + "\n");
          ev.dataTransfer.effectAllowed = "copy";
        } catch (e) {}
        card.classList.add("dragging");
      });
      card.addEventListener("dragend", () => card.classList.remove("dragging"));
      clItemsEl.appendChild(card);
    });
  }
  function _clRenderPreviews() {
    if (!clPreviewHistory.length) {
      clItemsEl.innerHTML = '<div class="cl-empty">还没有预览记录——改一句台词，右侧预览成功后会挂在这里</div>';
      return;
    }
    clPreviewHistory.forEach((hst) => {
      const card = document.createElement("div");
      card.className = "cl-card preview";
      card.title = hst.file + " · " + hst.time + "（点击回到这次预览）";
      const img = document.createElement("img");
      img.src = hst.url;
      img.alt = "预览 " + hst.time;
      const nm = document.createElement("div");
      nm.className = "cl-nm";
      nm.textContent = hst.time;
      card.appendChild(img);
      card.appendChild(nm);
      card.addEventListener("click", () => {
        previewWrap.innerHTML = '<img src="' + hst.url + '" alt="历史预览">';
        setPreviewBar(true, "历史预览 · " + hst.file + " · " + hst.time);
        hideClothesline();
      });
      clItemsEl.appendChild(card);
    });
  }
  function refreshClothesline() {
    if (!clItemsEl) return;
    clItemsEl.innerHTML = "";
    if (clTab === "previews") _clRenderPreviews();
    else _clRenderAssets();
  }
  function pushPreviewHistory(url, file) {
    if (!url) return;
    const d = new Date();
    const pad = (n) => (n < 10 ? "0" + n : "" + n);
    const time = pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds());
    clPreviewHistory.unshift({ url: url, file: file || "script.gal", time: time });
    while (clPreviewHistory.length > CL_PREVIEW_MAX) {
      const old = clPreviewHistory.pop();
      try { URL.revokeObjectURL(old.url); } catch (e) {}
    }
    if (clEl && clEl.classList.contains("open") && clTab === "previews") refreshClothesline();
  }
  function showClothesline() {
    clearTimeout(clHideTimer);
    clEl.classList.add("open");
    refreshClothesline();
  }
  function hideClothesline() {
    clEl.classList.remove("open");
  }
  function scheduleHideClothesline() {
    clearTimeout(clHideTimer);
    clHideTimer = setTimeout(hideClothesline, 260);
  }
  if (clTrigger) {
    clTrigger.addEventListener("mouseenter", showClothesline);
    clTrigger.addEventListener("click", () => { clEl.classList.contains("open") ? hideClothesline() : showClothesline(); });
    clTrigger.addEventListener("mouseleave", scheduleHideClothesline);
  }
  if (clEl) {
    clEl.addEventListener("mouseenter", () => clearTimeout(clHideTimer));
    clEl.addEventListener("mouseleave", scheduleHideClothesline);
  }
  document.querySelectorAll(".cl-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      clTab = tab.dataset.cltab || "assets";
      document.querySelectorAll(".cl-tab").forEach((t) => t.classList.toggle("active", t === tab));
      refreshClothesline();
    });
  });
  // 拖拽到左侧代码区 → 在光标处插入指令
  const leftPaneDrop = document.querySelector(".left-pane");
  function _dropDirective(ev) {
    let text = "";
    try { text = (ev.dataTransfer && ev.dataTransfer.getData("text/plain")) || ""; } catch (e) { text = ""; }
    if (!text) return false;
    ev.preventDefault();
    insertDirective(text.replace(/\s+$/, ""));
    return true;
  }
  if (leftPaneDrop) {
    leftPaneDrop.addEventListener("dragover", (ev) => {
      ev.preventDefault();
      try { ev.dataTransfer.dropEffect = "copy"; } catch (e) {}
      leftPaneDrop.classList.add("drop-ready");
    });
    leftPaneDrop.addEventListener("dragleave", (ev) => {
      if (!leftPaneDrop.contains(ev.relatedTarget)) leftPaneDrop.classList.remove("drop-ready");
    });
    leftPaneDrop.addEventListener("drop", (ev) => {
      leftPaneDrop.classList.remove("drop-ready");
      _dropDirective(ev);
    });
  }
  // ---- A1 检查器候选联想：input + datalist，候选取自素材库缓存（assets）----
  let _dlSeq = 0;
  function charIdList() {
    // 立绘命名约定「角色_表情」，角色 ID 即下划线前缀去重；bg_/cg_ 是背景与 CG，排除
    return [...new Set((assets.images || [])
      .filter(n => n.includes("_") && !/^(bg|cg)_/.test(n))
      .map(n => n.split("_")[0]))];
  }
  function candidateField(body, value, ph, getList) {
    const i = field(value, ph);
    const dl = document.createElement("datalist");
    dl.id = "insp-dl-" + (++_dlSeq);
    i.setAttribute("list", dl.id);
    const refill = () => {
      dl.innerHTML = "";
      (getList() || []).forEach(v => {
        const o = document.createElement("option");
        o.value = v;
        dl.appendChild(o);
      });
    };
    refill();
    // 素材库刷新或联动字段（如角色名）改动后，焦点进来时重取候选
    i.addEventListener("focus", refill);
    body.appendChild(dl);   // 随检查器重绘一起销毁，不泄漏
    return i;
  }
  function appendTag(body, text) {
    body.appendChild(el("div", "insp-tag", text));
  }
  function bindLive(control, apply) {
    let timer = null;
    control.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => apply(true), 180);
    });
    control.addEventListener("change", () => { clearTimeout(timer); apply(false); });
  }
  function writeLines(lines, keepIdx, quiet, focusSel) {
    setSourceValue(lines.join("\n"));
    // A2：程序化改写也要派发 input，让 editor_pro.js 同步缓冲并刷新脏标记
    source.dispatchEvent(new Event("input", { bubbles: true }));
    updateLineNumbers();
    hideAutocomplete();
    scheduleCheck();
    const line = lines[keepIdx] || "";
    inspIdx = keepIdx;
    inspStamp = keepIdx + "|" + line;
    if (!quiet) {
      const offset = lines.slice(0, keepIdx).reduce((n, l) => n + l.length + 1, 0) + line.length;
      source.focus();
      source.setSelectionRange(offset, offset);
      renderInspector(keepIdx, line);
      if (focusSel) {
        const target = $("inspectorBody").querySelector(focusSel);
        if (target) target.focus();
      }
    }
  }
  function updateInspectorFromCursor() {
    const idx = cursorLineIndex();
    const line = source.value.split("\n")[idx] || "";
    const stamp = idx + "|" + line;
    if (stamp === inspStamp) return;
    inspIdx = idx; inspStamp = stamp;
    markCurrentLine(idx);
    renderInspector(idx, line);
  }

  function renderInspector(idx, line) {
    const body = $("inspectorBody");
    $("inspectorLine").textContent = "第 " + (idx + 1) + " 行";
    body.innerHTML = "";
    const t = (line || "").trim();
    const pad = lineIndent(line || "");
    if (!t) {
      body.innerHTML = '<div class="insp-empty">空行。点击有指令的行来编辑参数。</div>';
      return;
    }
    let m;

    // 对话行：@ 角色 文本
    if ((m = t.match(/^@\s+(\S+)\s+(.*)$/))) {
      appendTag(body, "对话");
      const who = field(m[1], "角色名");
      const said = field(m[2], "台词");
      body.appendChild(row("角色", who));
      body.appendChild(row("台词", said));
      const apply = (quiet) => {
        const lines = source.value.split("\n");
        if (idx < 0 || idx >= lines.length) return;
        lines[idx] = lineIndent(lines[idx]) + "@ " + who.value.trim() + " " + said.value.trim();
        writeLines(lines, idx, quiet);
      };
      bindLive(who, apply);
      bindLive(said, apply);
      return;
    }

    // @bg 图片 + 过渡
    if ((m = t.match(/^@bg\s+(\S+)/))) {
      appendTag(body, "@bg");
      const name = candidateField(body, m[1], "图片名", () => assets.images || []);
      body.appendChild(row("图片名", name));
      const next = source.value.split("\n")[idx + 1] || "";
      let transVal = "";
      const tm = next.trim().match(/^@transition\s+(\S+)(?:\s+(\S+))?\s+(\S+)\s*$/);
      if (tm) transVal = tm[1] === "dissolve" ? ("dissolve " + tm[3]) : (tm[1] + " " + tm[2] + " " + tm[3]);
      const trans = selectField([
        ["", "无过渡（硬切）"],
        ["dissolve 0.5", "溶解 0.5 秒"],
        ["dissolve 1.0", "溶解 1.0 秒"],
        ["wipe 左 0.5", "擦除 左 0.5 秒"],
        ["slide 右 0.5", "滑动 右 0.5 秒"],
      ], transVal);
      body.appendChild(row("过渡", trans));
      const apply = (quiet) => {
        const lines = source.value.split("\n");
        if (idx < 0 || idx >= lines.length) return;
        const p = lineIndent(lines[idx]);
        lines[idx] = p + "@bg " + name.value.trim();
        const has = lines[idx + 1] !== undefined && /^\s*@transition\s+/.test(lines[idx + 1]);
        if (trans.value) {
          const tl = p + "@transition " + trans.value;
          if (has) lines[idx + 1] = tl; else lines.splice(idx + 1, 0, tl);
        } else if (has) {
          lines.splice(idx + 1, 1);
        }
        writeLines(lines, idx, quiet);
      };
      bindLive(name, apply);
      trans.addEventListener("change", () => apply(false));
      return;
    }

    // @choice: 选项列表
    if (/^@choice\s*:/.test(t)) {
      appendTag(body, "@choice");
      const all = source.value.split("\n");
      const labels = (source.value.match(/^@label\s+(\S+)/gm) || []).map(s => s.trim().split(/\s+/)[1]);
      const defTarget = labels[0] || "标签名";
      let end = idx + 1;
      while (end < all.length && all[end].trim().startsWith(">")) end++;
      const parsed = [];
      for (let i = idx + 1; i < end; i++) {
        const om = all[i].trim().slice(1).trim().match(/^(.*?)(?::\s*(.*?))?\s*->\s*(\S+)$/);
        parsed.push(om
          ? {text: om[1].trim(), cond: (om[2] || "").trim(), target: om[3].trim()}
          : {text: all[i].trim().slice(1).trim(), cond: "", target: defTarget});
      }
      const inputs = [];
      const applyChoice = (quiet) => {
        const lines = source.value.split("\n");
        if (idx < 0 || idx >= lines.length) return;
        const p = lineIndent(lines[idx]);
        lines[idx] = p + "@choice:";
        const opts = inputs.map(r => {
          const cond = r.cond.value.trim();
          return p + "    > " + (r.text.value.trim() || "选项")
            + (cond ? ": " + cond : "") + " -> " + (r.target.value.trim() || defTarget);
        });
        let stop = idx + 1;
        while (stop < lines.length && lines[stop].trim().startsWith(">")) stop++;
        lines.splice(idx + 1, stop - (idx + 1), ...opts);
        writeLines(lines, idx, quiet);
      };
      parsed.forEach(o => {
        const holder = el("div", "insp-opt");
        const ti = field(o.text, "选项文本");
        const ci = field(o.cond, "条件（可空）");
        const gi = field(o.target, "跳转标签");
        const del = el("button", "insp-del", "×");
        del.type = "button"; del.title = "删除该选项";
        const obj = {text: ti, cond: ci, target: gi};
        [ti, ci, gi].forEach(i => bindLive(i, applyChoice));
        del.addEventListener("click", () => {
          const at = inputs.indexOf(obj);
          if (at >= 0) inputs.splice(at, 1);
          holder.remove();
          applyChoice(false);
        });
        holder.append(ti, ci, gi, del);
        body.appendChild(holder);
        inputs.push(obj);
      });
      const add = el("button", "insp-add", "＋ 添加选项");
      add.type = "button";
      add.addEventListener("click", () => {
        const lines = source.value.split("\n");
        let stop = idx + 1;
        while (stop < lines.length && lines[stop].trim().startsWith(">")) stop++;
        lines.splice(stop, 0, pad + "    > 新选项 -> " + defTarget);
        writeLines(lines, idx, false);
      });
      const wrap = el("div", "insp-actions");
      wrap.appendChild(add);
      body.appendChild(wrap);
      return;
    }

    // @show 角色 表情 [anim=] [pos=] [scale=]
    if ((m = t.match(/^@show\s+(\S+)\s+(\S+)(.*)$/))) {
      appendTag(body, "@show");
      const args = {};
      (m[3] || "").replace(/(\w+)=(\S+)/g, (_, k, v) => { args[k] = v; });
      const who = candidateField(body, m[1], "角色ID", charIdList);
      // 表情候选联动角色 ID：立绘命名「角色_表情」，只列该角色的表情后缀
      const exp = candidateField(body, m[2], "表情名", () => {
        const w = who.value.trim();
        if (!w) return [];
        const pre = w + "_";
        return (assets.images || []).filter(n => n.startsWith(pre)).map(n => n.slice(pre.length));
      });
      const anim = candidateField(body, args.anim || "", "呼吸", () => assets.anims || []);
      const pos = selectField([["", "不指定"], ["左", "左"], ["中", "中"], ["右", "右"]], args.pos || "");
      const scale = field(args.scale || "", "0.5~2.0");
      body.appendChild(row("角色", who));
      body.appendChild(row("表情", exp));
      body.appendChild(row("动画", anim));
      body.appendChild(row("位置", pos));
      body.appendChild(row("缩放", scale));
      const apply = (quiet) => {
        const lines = source.value.split("\n");
        if (idx < 0 || idx >= lines.length) return;
        let s = lineIndent(lines[idx]) + "@show " + who.value.trim() + " " + exp.value.trim();
        if (anim.value.trim()) s += " anim=" + anim.value.trim();
        if (pos.value) s += " pos=" + pos.value;
        if (scale.value.trim()) s += " scale=" + scale.value.trim();
        lines[idx] = s;
        writeLines(lines, idx, quiet);
      };
      [who, exp, anim, scale].forEach(i => bindLive(i, apply));
      pos.addEventListener("change", () => apply(false));
      return;
    }

    // @set 变量 运算符 值
    if ((m = t.match(/^@set\s+(\S+)\s*([+\-]?=)\s*(.+)$/))) {
      appendTag(body, "@set");
      const v = field(m[1], "变量名");
      const op = selectField([["=", "="], ["+=", "+="], ["-=", "-="]], m[2]);
      const rhs = field(m[3], "数值或表达式");
      body.appendChild(row("变量", v));
      body.appendChild(row("运算", op));
      body.appendChild(row("值", rhs));
      const apply = (quiet) => {
        const lines = source.value.split("\n");
        if (idx < 0 || idx >= lines.length) return;
        lines[idx] = lineIndent(lines[idx]) + "@set " + v.value.trim() + " " + op.value + " " + rhs.value.trim();
        writeLines(lines, idx, quiet);
      };
      [v, rhs].forEach(i => bindLive(i, apply));
      op.addEventListener("change", () => apply(false));
      return;
    }

    // @if 条件:
    if (t.startsWith("@if ")) {
      appendTag(body, "@if");
      const cond = field(t.replace(/^@if\s+/, "").replace(/:\s*$/, ""), "变量 > 3 或表达式");
      body.appendChild(row("条件", cond));
      const apply = (quiet) => {
        const lines = source.value.split("\n");
        if (idx < 0 || idx >= lines.length) return;
        lines[idx] = lineIndent(lines[idx]) + "@if " + cond.value.trim().replace(/:\s*$/, "") + ":";
        writeLines(lines, idx, quiet);
      };
      bindLive(cond, apply);
      return;
    }

    // @character 名 颜色 / 单参数指令 / @video
    if ((m = t.match(/^@character\s+(\S+)(?:\s+(#\S+))?/))) {
      appendTag(body, "@character");
      const nm = field(m[1], "角色名");
      const color = field(m[2] || "#ffffff", "#rrggbb");
      body.appendChild(row("角色", nm));
      body.appendChild(row("颜色", color));
      const apply = (quiet) => {
        const lines = source.value.split("\n");
        if (idx < 0 || idx >= lines.length) return;
        lines[idx] = lineIndent(lines[idx]) + "@character " + nm.value.trim() + " " + color.value.trim();
        writeLines(lines, idx, quiet);
      };
      [nm, color].forEach(i => bindLive(i, apply));
      return;
    }
    if ((m = t.match(/^@video\s+(\S+)(?:\s+fps=(\d+))?/))) {
      appendTag(body, "@video");
      const nm = candidateField(body, m[1], "视频名", () => assets.videos || []);
      const fps = field(m[2] || "", "fps（可空）");
      body.appendChild(row("视频", nm));
      body.appendChild(row("帧率", fps));
      const apply = (quiet) => {
        const lines = source.value.split("\n");
        if (idx < 0 || idx >= lines.length) return;
        lines[idx] = lineIndent(lines[idx]) + "@video " + nm.value.trim()
          + (fps.value.trim() ? " fps=" + fps.value.trim() : "");
        writeLines(lines, idx, quiet);
      };
      [nm, fps].forEach(i => bindLive(i, apply));
      return;
    }
    if ((m = t.match(/^@(music|sfx|voice|cg|label|jump|hide)\s+(\S+)/))) {
      const kind = m[1];
      appendTag(body, "@" + kind);
      // A1：素材类指令按素材库联想；label/jump 是剧本内符号，不给素材候选
      const cat = kind === "cg" ? "images"
        : (kind === "music" || kind === "sfx" || kind === "voice") ? "audio" : null;
      const nm = cat
        ? candidateField(body, m[2], "素材名", () => assets[cat] || [])
        : field(m[2], kind === "jump" || kind === "label" ? "名称" : "素材名");
      body.appendChild(row("名称", nm));
      const apply = (quiet) => {
        const lines = source.value.split("\n");
        if (idx < 0 || idx >= lines.length) return;
        lines[idx] = lineIndent(lines[idx]) + "@" + kind + " " + nm.value.trim();
        writeLines(lines, idx, quiet);
      };
      bindLive(nm, apply);
      return;
    }
    if ((m = t.match(/^@transition\s+(\S+)(?:\s+(\S+))?\s+(\S+)\s*$/))) {
      appendTag(body, "@transition");
      const kind = selectField([["dissolve", "溶解"], ["wipe", "擦除"], ["slide", "滑动"]], m[1]);
      const dir = selectField([["", "（无方向）"], ["左", "左"], ["右", "右"], ["上", "上"], ["下", "下"]],
                              m[1] === "dissolve" ? "" : (m[2] || ""));
      const secs = field(m[1] === "dissolve" ? m[3] : m[3], "秒数");
      body.appendChild(row("类型", kind));
      body.appendChild(row("方向", dir));
      body.appendChild(row("秒数", secs));
      const apply = (quiet) => {
        const lines = source.value.split("\n");
        if (idx < 0 || idx >= lines.length) return;
        const parts = ["@transition", kind.value];
        if (kind.value !== "dissolve" && dir.value) parts.push(dir.value);
        parts.push(secs.value.trim());
        lines[idx] = lineIndent(lines[idx]) + parts.join(" ");
        writeLines(lines, idx, quiet);
      };
      kind.addEventListener("change", () => apply(false));
      dir.addEventListener("change", () => apply(false));
      bindLive(secs, apply);
      return;
    }

    // 普通叙述行
    if (!t.startsWith("@")) {
      appendTag(body, "叙述");
      const txt = field(t, "旁白文本");
      body.appendChild(row("文本", txt));
      const apply = (quiet) => {
        const lines = source.value.split("\n");
        if (idx < 0 || idx >= lines.length) return;
        lines[idx] = lineIndent(lines[idx]) + txt.value.trim();
        writeLines(lines, idx, quiet);
      };
      bindLive(txt, apply);
      return;
    }

    // 其余指令（@camera / @plug / @end 等）：直接编辑整行
    appendTag(body, (t.split(/\s+/)[0] || "指令"));
    const rawInput = field(t, "整行文本");
    body.appendChild(row("整行", rawInput));
    const apply = (quiet) => {
      const lines = source.value.split("\n");
      if (idx < 0 || idx >= lines.length) return;
      lines[idx] = lineIndent(lines[idx]) + rawInput.value.trim();
      writeLines(lines, idx, quiet);
    };
    bindLive(rawInput, apply);
  }

  source.addEventListener("click", updateInspectorFromCursor);
  source.addEventListener("keyup", updateInspectorFromCursor);

  // ---- 自动补全 ----
  let acItems = [];
  let acSelected = 0;
  function showAutocomplete(items) {
    if (!items.length) { hideAutocomplete(); return; }
    acItems = items;
    acSelected = 0;
    autocomplete.innerHTML = items.map((it, i) =>
      `<div class="item ${i === 0 ? 'selected' : ''}" data-i="${i}">${it}</div>`
    ).join("");
    autocomplete.style.display = "block";
    positionAutocomplete();
  }
  function positionAutocomplete() {
    // 简单定位：在 textarea 光标附近（用行高估算）
    const rect = source.getBoundingClientRect();
    const lineHeight = 1.6 * 14;
    const lines = source.value.substring(0, source.selectionStart).split("\n");
    const top = rect.top + lines.length * lineHeight - source.scrollTop + 4;
    autocomplete.style.top = top + "px";
    autocomplete.style.left = rect.left + 4 + "px";
  }
  function hideAutocomplete() {
    autocomplete.style.display = "none";
    acItems = [];
  }
  function selectAc(i) {
    acSelected = Math.max(0, Math.min(i, acItems.length - 1));
    autocomplete.querySelectorAll(".item").forEach((el, idx) => {
      el.classList.toggle("selected", idx === acSelected);
    });
  }
  function applyAc() {
    if (!acItems.length) return;
    const val = acItems[acSelected];
    // 替换当前 token
    const start = source.selectionStart;
    const before = source.value.substring(0, start);
    const tokenMatch = before.match(/\S+$/);
    const tokenStart = tokenMatch ? before.length - tokenMatch[0].length : start;
    const endPos = tokenStart + val.length;
    setSourceValue(source.value.substring(0, tokenStart) + val + source.value.substring(start), endPos, endPos);
    hideAutocomplete();
    scheduleCheck();
  }

  async function triggerComplete() {
    const text = source.value;
    const lines = text.split("\n");
    const curLineIdx = text.substring(0, source.selectionStart).split("\n").length - 1;
    const line = lines[curLineIdx] || "";
    try {
      const resp = await fetch("/api/complete", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({line, text}),
      }).then(r => r.json());
      showAutocomplete(resp.items || []);
    } catch (e) {}
  }

  source.addEventListener("keydown", (e) => {
    if (autocomplete.style.display === "block" && acItems.length) {
      if (e.key === "ArrowDown") { e.preventDefault(); selectAc(acSelected + 1); return; }
      if (e.key === "ArrowUp") { e.preventDefault(); selectAc(acSelected - 1); return; }
      if (e.key === "Tab" || e.key === "Enter") { e.preventDefault(); applyAc(); return; }
      if (e.key === "Escape") { e.preventDefault(); hideAutocomplete(); return; }
    }
    // 输入 @ 后弹补全
    if (e.key === "@") {
      setTimeout(triggerComplete, 10);
    }
    // 指令名后敲空格：列出该指令的素材名（@bg / @show / @voice …）
    if (e.key === " ") {
      const before = source.value.substring(0, source.selectionStart) + " ";
      const curLine = before.split("\n").pop();
      if (/^@[A-Za-z]+\s+$/.test(curLine)) setTimeout(triggerComplete, 10);
    }
  });
  source.addEventListener("click", () => hideAutocomplete());

  autocomplete.addEventListener("mousedown", (e) => {
    const item = e.target.closest(".item");
    if (item) {
      e.preventDefault();
      acSelected = parseInt(item.dataset.i);
      applyAc();
    }
  });

  // ==================== 卡片视图 ====================
  // 数据流：卡片表单 → 指令 dict 列表（cardModel）→ /api/render → .gal 文本 → 源码区 → 预览
  // 前端绝不自己拼 .gal 文本，序列化只在后端 parser.dump_text 一份
  let cardModel = [];
  let expandedPath = null;   // 当前展开卡片的路径串（如 "[0,1]"），重渲染后保持展开
  let cardErrorMsg = "";

  const BADGE = {
    say: ["对话", "say"], bg: ["背景", "bg"], music: ["音乐", "music"], sfx: ["音效", "sfx"],
    show: ["立绘", "show"], hide: ["隐藏", "hide"], character: ["角色", "character"],
    label: ["标签", "label"], jump: ["跳转", "jump"], set: ["变量", "set"],
    if: ["条件", "if"], choice: ["选项", "choice"], end: ["结束", "end"],
  };
  const ADD_TYPES = [
    ["say", "对话"], ["bg", "背景"], ["music", "音乐"], ["sfx", "音效"],
    ["show", "立绘"], ["hide", "隐藏"], ["character", "角色"], ["label", "标签"],
    ["jump", "跳转"], ["set", "变量"], ["if", "条件"], ["choice", "选项"], ["end", "结束"],
  ];

  function postJSON(url, body) {
    return fetch(url, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body),
    }).then(r => r.json());
  }

  // 深拷贝一份指令列表（保留 line 用于卡片上显示行号；line/file 由后端 /api/render 剔除）
  function cloneInstrs(list) {
    return JSON.parse(JSON.stringify(list || []));
  }

  function collectCharacters() {
    const out = [];
    (function walk(list) {
      for (const i of list) {
        if (i.op === "character" && i.name && !out.includes(i.name)) out.push(i.name);
        if (Array.isArray(i.body)) walk(i.body);
      }
    })(cardModel);
    return out;
  }
  function collectLabels() {
    const out = [];
    (function walk(list) {
      for (const i of list) {
        if (i.op === "label" && i.name && !out.includes(i.name)) out.push(i.name);
        if (Array.isArray(i.body)) walk(i.body);
      }
    })(cardModel);
    return out;
  }

  // ---------- 渲染 ----------
  function renderCards() {
    cardView.innerHTML = "";
    if (cardErrorMsg) {
      const bar = document.createElement("div");
      bar.className = "card-error-bar";
      bar.textContent = cardErrorMsg;
      cardView.appendChild(bar);
    }
    if (!cardModel.length) {
      const empty = document.createElement("div");
      empty.className = "card-empty";
      empty.textContent = "还没有指令，点下面的「＋ 添加指令」开始写剧本。";
      cardView.appendChild(empty);
    }
    cardView.appendChild(buildList(cardModel, [], 0));
    // 顶层添加按钮
    cardView.appendChild(makeAddButton(cardModel, [], "＋ 添加指令"));
  }

  function buildList(list, parentPath, depth) {
    const wrap = document.createElement("div");
    list.forEach((ins, idx) => {
      const path = parentPath.concat([idx]);
      wrap.appendChild(buildCard(ins, list, idx, path, depth));
    });
    return wrap;
  }

  function buildCard(ins, list, index, path, depth) {
    const pathKey = JSON.stringify(path);
    const card = document.createElement("div");
    card.className = "card";
    card.dataset.path = pathKey;

    const [label, cls] = BADGE[ins.op] || ["未知", "end"];

    // ---- 头部 ----
    const head = document.createElement("div");
    head.className = "card-head";

    const badge = document.createElement("span");
    badge.className = "badge badge-" + cls;
    badge.textContent = label;
    head.appendChild(badge);

    const sum = document.createElement("span");
    sum.className = "card-summary";
    sum.textContent = summaryOf(ins);
    head.appendChild(sum);

    if (ins.line) {
      const ln = document.createElement("span");
      ln.className = "card-line";
      ln.textContent = "第 " + ins.line + " 行";
      head.appendChild(ln);
    }

    const btns = document.createElement("span");
    btns.className = "card-btns";
    btns.appendChild(iconBtn("↑", "上移", (e) => { e.stopPropagation(); moveIn(list, index, -1, card, path); }));
    btns.appendChild(iconBtn("↓", "下移", (e) => { e.stopPropagation(); moveIn(list, index, 1, card, path); }));
    btns.appendChild(iconBtn("✕", "删除", (e) => { e.stopPropagation(); list.splice(index, 1); expandedPath = null; applyModel(null); }));
    head.appendChild(btns);

    head.addEventListener("click", () => {
      expandedPath = (expandedPath === pathKey) ? null : pathKey;
      renderCards();
    });
    card.appendChild(head);

    // ---- 展开的表单 ----
    if (expandedPath === pathKey) {
      card.appendChild(buildForm(ins, list, index, path, card));
    }

    // ---- 嵌套：@if 的 body 子卡片（始终缩进显示，结构一眼可读）----
    if (ins.op === "if") {
      const kids = document.createElement("div");
      kids.className = "card-children";
      if (ins.body && ins.body.length) {
        kids.appendChild(buildList(ins.body, path.concat(["body"]), depth + 1));
      } else {
        const note = document.createElement("div");
        note.className = "card-note";
        note.textContent = "条件内暂无指令";
        kids.appendChild(note);
      }
      kids.appendChild(makeAddButton(ins.body || (ins.body = []), path.concat(["body"]), "＋ 在条件内添加指令"));
      card.appendChild(kids);
    }
    return card;
  }

  function makeAddButton(list, parentPath, text) {
    const holder = document.createElement("div");
    const btn = document.createElement("button");
    btn.className = "card-add";
    btn.type = "button";
    btn.textContent = text;
    btn.title = "Add · 添加新指令卡片";
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      showAddPicker(holder, list, parentPath);
    });
    holder.appendChild(btn);
    return holder;
  }

  function showAddPicker(holder, list, parentPath) {
    holder.innerHTML = "";
    const row = document.createElement("div");
    row.className = "option-row";
    row.style.marginTop = "8px";
    const sel = document.createElement("select");
    sel.className = "opt-text";
    ADD_TYPES.forEach(([v, label]) => {
      const o = document.createElement("option");
      o.value = v; o.textContent = label;
      sel.appendChild(o);
    });
    const ok = document.createElement("button");
    ok.className = "icon-btn";
    ok.textContent = "添加";
    ok.title = "Confirm Add · 确认添加";
    ok.addEventListener("click", (e) => {
      e.stopPropagation();
      list.push(defaultInstr(sel.value));
      expandedPath = JSON.stringify(parentPath.concat([list.length - 1]));
      applyModel(null);
    });
    const cancel = document.createElement("button");
    cancel.className = "icon-btn";
    cancel.textContent = "取消";
    cancel.title = "Cancel · 取消添加";
    cancel.addEventListener("click", (e) => {
      e.stopPropagation();
      renderCards();
    });
    row.appendChild(sel); row.appendChild(ok); row.appendChild(cancel);
    holder.appendChild(row);
  }

  function defaultInstr(op) {
    const labels = collectLabels();
    const tgt = labels[0] || "start";
    switch (op) {
      case "say": return {op: "say", char: null, text: "新对话"};
      case "bg": return {op: "bg", image: "classroom"};
      case "music": return {op: "music", track: "bgm_main"};
      case "sfx": return {op: "sfx", sound: "click"};
      case "show": return {op: "show", char: collectCharacters()[0] || "林晚", expr: "normal"};
      case "hide": return {op: "hide", char: collectCharacters()[0] || "林晚"};
      case "character": return {op: "character", name: "新角色", color: "#aaccff"};
      case "label": return {op: "label", name: "new_label"};
      case "jump": return {op: "jump", target: tgt};
      case "set": return {op: "set", var: "好感", operator: "+=", value: 1};
      case "if": return {op: "if", cond: {var: "好感", op: ">=", value: 1}, body: []};
      case "choice": return {op: "choice", options: [{text: "选项一", target: tgt}]};
      case "end": return {op: "end"};
      default: return {op: "end"};
    }
  }

  // ---------- 表单 ----------
  function buildForm(ins, list, index, path, card) {
    const form = document.createElement("div");
    form.className = "card-form";
    form.addEventListener("click", (e) => e.stopPropagation());

    const chars = collectCharacters();
    const labels = collectLabels();

    switch (ins.op) {
      case "character":
        form.appendChild(fieldRow("名字", mkInput("name", ins.name)));
        form.appendChild(fieldRow("颜色", mkInput("color", ins.color || "#aaccff", "color")));
        break;
      case "bg":
        form.appendChild(fieldRow("图片名", mkInput("image", ins.image)));
        break;
      case "music":
        form.appendChild(fieldRow("音乐名", mkInput("track", ins.track)));
        break;
      case "sfx":
        form.appendChild(fieldRow("音效名", mkInput("sound", ins.sound)));
        break;
      case "show":
        form.appendChild(fieldRow("角色ID", mkInput("char", ins.char)));
        form.appendChild(fieldRow("表情", mkInput("expr", ins.expr)));
        break;
      case "hide":
        form.appendChild(fieldRow("角色ID", mkInput("char", ins.char)));
        break;
      case "say": {
        const opts = [["__none__", "旁白"]].concat(chars.map(c => [c, c]));
        form.appendChild(fieldRow("角色", mkSelect("char", ins.char || "__none__", opts)));
        form.appendChild(fieldRow("文本", mkTextarea("text", ins.text)));
        break;
      }
      case "label":
        form.appendChild(fieldRow("标签名", mkInput("name", ins.name)));
        break;
      case "jump": {
        if (!labels.length) {
          const note = document.createElement("div");
          note.className = "card-note";
          note.textContent = "剧本里还没有 @label，请先在别处添加一个「标签」卡片，再来选跳转目标。";
          form.appendChild(note);
          form.appendChild(fieldRow("目标标签", mkInput("target", ins.target)));
        } else {
          const opts = labels.map(l => [l, l]);
          if (ins.target && !labels.includes(ins.target)) opts.unshift([ins.target, ins.target + "（不存在）"]);
          form.appendChild(fieldRow("目标标签", mkSelect("target", ins.target, opts)));
        }
        break;
      }
      case "set":
        form.appendChild(fieldRow("变量名", mkInput("var", ins.var)));
        form.appendChild(fieldRow("运算符", mkSelect("operator", ins.operator,
          [["+=", "+="], ["-=", "-="], ["=", "="]])));
        form.appendChild(fieldRow("数值", mkInput("value", ins.value, "number")));
        break;
      case "if": {
        const c = ins.cond || {var: "好感", op: ">=", value: 1};
        form.appendChild(fieldRow("变量", mkInput("condVar", c.var)));
        form.appendChild(fieldRow("运算符", mkSelect("condOp", c.op, [[">=", ">="], ["==", "=="]])));
        form.appendChild(fieldRow("数值", mkInput("condValue", c.value, "number")));
        const note = document.createElement("div");
        note.className = "card-note";
        note.textContent = "条件成立时执行下方缩进的子卡片。";
        form.appendChild(note);
        break;
      }
      case "choice": {
        const box = document.createElement("div");
        box.dataset.f = "optionsBox";
        // 从当前输入框读回选项（增删前先同步，避免丢失未保存的输入）
        const readRows = () => {
          const out = [];
          box.querySelectorAll(".option-row").forEach(row => {
            const t = row.querySelector('[data-k="text"]');
            const c = row.querySelector('[data-k="cond"]');
            const tg = row.querySelector('[data-k="target"]');
            if (!t) return;
            const o = {text: t.value.trim(), target: tg.value};
            const cs = (c.value || "").trim();
            if (cs) {
              const m = cs.match(/^(\S+)\s*(>=|==)\s*(-?\d+(?:\.\d+)?)$/);
              if (m) o.cond = {var: m[1], op: m[2], value: Number(m[3])};
            }
            out.push(o);
          });
          return out;
        };
        form.readOptions = readRows;
        const renderOpts = () => {
          box.innerHTML = "";
          (ins.options || []).forEach((o, oi) => {
            const row = document.createElement("div");
            row.className = "option-row";
            const t = document.createElement("input");
            t.className = "opt-text"; t.value = o.text || ""; t.placeholder = "选项文本";
            t.dataset.o = oi; t.dataset.k = "text";
            const cond = document.createElement("input");
            cond.className = "opt-cond";
            cond.value = o.cond ? `${o.cond.var} ${o.cond.op} ${o.cond.value}` : "";
            cond.placeholder = "条件（可选）：好感 >= 2";
            cond.dataset.o = oi; cond.dataset.k = "cond";
            const tg = document.createElement("select");
            tg.className = "opt-target";
            tg.dataset.o = oi; tg.dataset.k = "target";
            const tgOpts = labels.length ? labels.map(l => [l, l]) : [["", "（无标签）"]];
            if (o.target && !labels.includes(o.target)) tgOpts.unshift([o.target, o.target + "（不存在）"]);
            tgOpts.forEach(([v, label]) => {
              const op = document.createElement("option");
              op.value = v; op.textContent = label;
              tg.appendChild(op);
            });
            tg.value = o.target || "";
            const del = iconBtn("✕", "删除选项", (e) => {
              e.stopPropagation();
              ins.options = readRows();
              ins.options.splice(oi, 1);
              renderOpts();
            });
            row.appendChild(t); row.appendChild(cond); row.appendChild(tg); row.appendChild(del);
            box.appendChild(row);
          });
          const add = document.createElement("button");
          add.className = "card-add";
          add.style.marginTop = "8px";
          add.textContent = "＋ 添加选项";
          add.title = "Add Option · 添加新的分支选项";
          add.addEventListener("click", (e) => {
            e.stopPropagation();
            ins.options = readRows();
            ins.options.push({text: "新选项", target: labels[0] || "start"});
            renderOpts();
          });
          box.appendChild(add);
        };
        renderOpts();
        form.appendChild(box);
        break;
      }
      case "end": {
        const note = document.createElement("div");
        note.className = "card-note";
        note.textContent = "@end 表示剧本到此结束，不需要参数。";
        form.appendChild(note);
        break;
      }
      default:
        break;
    }

    // 保存按钮
    const actions = document.createElement("div");
    actions.className = "field-actions";
    const save = document.createElement("button");
    save.textContent = "保存这一项";
    save.title = "Save Changes · 保存当前卡片修改";
    save.addEventListener("click", async (e) => {
      e.stopPropagation();
      const g = (f) => form.querySelector(`[data-f="${f}"]`);
      const num = (v) => {
        const n = Number(v);
        return Number.isFinite(n) ? n : 0;
      };
      switch (ins.op) {
        case "character": ins.name = g("name").value.trim(); ins.color = g("color").value; break;
        case "bg": ins.image = g("image").value.trim(); break;
        case "music": ins.track = g("track").value.trim(); break;
        case "sfx": ins.sound = g("sound").value.trim(); break;
        case "show": ins.char = g("char").value.trim(); ins.expr = g("expr").value.trim(); break;
        case "hide": ins.char = g("char").value.trim(); break;
        case "say": {
          const v = g("char").value;
          ins.char = v === "__none__" ? null : v;
          ins.text = g("text").value.trim();
          if (!ins.char) delete ins.char;
          break;
        }
        case "label": ins.name = g("name").value.trim(); break;
        case "jump": ins.target = g("target").value.trim(); break;
        case "set":
          ins.var = g("var").value.trim();
          ins.operator = g("operator").value;
          ins.value = num(g("value").value);
          break;
        case "if": {
          const c = ins.cond || (ins.cond = {});
          c.var = g("condVar").value.trim();
          c.op = g("condOp").value;
          c.value = num(g("condValue").value);
          break;
        }
        case "choice": {
          if (form.readOptions) ins.options = form.readOptions();
          break;
        }
        default: break;
      }
      await applyModel(card);
    });
    actions.appendChild(save);

    const close = document.createElement("button");
    close.className = "icon-btn";
    close.textContent = "收起";
    close.title = "Collapse · 收起卡片详情";
    close.addEventListener("click", (e) => {
      e.stopPropagation();
      expandedPath = null;
      renderCards();
    });
    actions.appendChild(close);
    form.appendChild(actions);
    return form;
  }

  function moveIn(list, index, delta, card, path) {
    const j = index + delta;
    if (j < 0 || j >= list.length) return;
    const tmp = list[index];
    list[index] = list[j];
    list[j] = tmp;
    // 保持展开状态跟着卡片一起移动
    if (expandedPath === JSON.stringify(path)) {
      const moved = path.slice();
      moved[moved.length - 1] = j;
      expandedPath = JSON.stringify(moved);
    }
    applyModel(null);
  }

  // ---------- 应用改动：卡片模型 → 文本 → 源码 → 预览 ----------
  async function applyModel(badCard) {
    cardErrorMsg = "";
    let resp;
    try {
      resp = await postJSON("/api/render", {instructions: cardModel});
    } catch (e) {
      cardErrorMsg = "生成剧本请求失败：" + e;
      renderCards();
      return;
    }
    if (!resp.ok) {
      cardErrorMsg = resp.message || "生成剧本失败";
      if (badCard) badCard.classList.add("bad");
      renderCards();
      if (badCard) {
        const again = cardView.querySelector(`.card[data-path='${badCard.dataset.path}']`);
        if (again) again.classList.add("bad");
      }
      return;
    }
    // 后端生成的文本写回源码区（前端不拼文本）
    setSourceValue(resp.text);
    updateLineNumbers();
    // 重新解析刷新行号，保持展开的卡片
    const chk = await postJSON("/api/check", {text: resp.text});
    if (chk.ok) {
      cardModel = cloneInstrs(chk.instructions);
    }
    renderCards();
    scheduleCheck();  // 预览联动（沿用源码视图的防抖）
  }

  async function enterCardView() {
    cardErrorMsg = "";
    expandedPath = null;
    const text = source.value;
    const hasInclude = /^\s*@include\b/m.test(text);
    let resp;
    try {
      resp = await postJSON("/api/check", {text, path: (window.__proCurPath && window.__proCurPath()) || undefined});
    } catch (e) {
      cardView.innerHTML = '<div class="card-error-bar">检查请求失败：' + e + '</div>';
      return;
    }
    if (!resp.ok) {
      // 语法错误：切回源码视图并高亮错误行
      switchTab("source");
      lastError = {line: resp.line, file: resp.file, message: resp.message};
      setStatus(false, `语法错误 · 第 ${resp.line} 行`);
      setPreviewBar(false, `解析失败：${String(resp.file || "script.gal").replace(/\\/g, "/").split("/").pop()} 第 ${resp.line} 行：${resp.message}`);
      highlightError(resp.line);
      updateLineNumbers();
      return;
    }
    if (hasInclude) {
      // 多文件剧本：卡片视图切换为跨文件只读总览（editor_pro.js 渲染）
      if (window.__proCards) {
        window.__proCards(resp.instructions || []);
      } else {
        cardView.innerHTML = '<div class="card-disabled">检测到 <b>@include</b>：多文件剧本请用「源码」视图编辑。</div>';
      }
      return;
    }
    cardModel = cloneInstrs(resp.instructions);
    renderCards();
  }

  // ==================== P12 素材库 ====================
  // 素材清单只列文件名（后端 stat），缩略图按需加载；拖素材到代码区生成指令行
  const assetPane = $("assetPane");
  const assetBody = $("assetBody");
  const assetHint = $("assetHint");
  const assetFile = $("assetFile");
  const assetTabs = $("assetTabs");
  const assetSearch = $("assetSearch");
  const assetSearchClear = $("assetSearchClear");
  const assetProgress = $("assetProgress");
  const assetProgressFill = $("assetProgressFill");
  const assetProgressText = $("assetProgressText");
  const missingBar = $("missingBar");

  const CAT_LABEL = { images: "图片", characters: "角色", audio: "音频", fonts: "字体", videos: "视频", anims: "动画" };
  let assets = { images: [], characters: [], audio: [], fonts: [], videos: [], anims: [] };
  let assetCat = "images";
  let assetQuery = "";              // E-3：素材搜索关键词（当前分类内过滤）
  let assetsReady = false;
  let playingAudio = null;
  let insertMenuEl = null;
  let insertMenuOnClose = null;
  let editorCfg = { project_root: "", data_root: "", auto_insert: true };
  let pendingInserts = [];
  let lastImportPoint = { x: window.innerWidth / 2, y: 120 };

  // ---- P20：轻提示（toast，中文，右下角，2.8 秒自动消失）----
  function toast(msg, isErr) {
    if (window.dockLog) window.dockLog("output", msg);   // D1：同步进底部 Dock「输出」页
    const wrap = $("toastWrap");
    if (!wrap) return;
    const el = document.createElement("div");
    el.className = "toast" + (isErr ? " err" : "");
    el.textContent = msg;
    wrap.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity .25s";
      setTimeout(() => el.remove(), 260);
    }, 2800);
  }

  function setAssetHint(msg, err) {
    assetHint.textContent = msg;
    assetHint.style.color = err ? "#f38ba8" : "#585b70";
  }

  // ---- E-3：素材搜索（当前分类内过滤，Esc / ✕ 清空）----
  function setAssetQuery(v) {
    assetQuery = (v || "").trim();
    assetSearch.value = assetQuery;
    assetSearchClear.classList.toggle("hidden", !assetQuery);
    renderAssets();
  }
  assetSearch.addEventListener("input", () => setAssetQuery(assetSearch.value));
  assetSearch.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") { ev.preventDefault(); setAssetQuery(""); }
  });
  assetSearchClear.addEventListener("click", () => { setAssetQuery(""); assetSearch.focus(); });

  // ---- E-3：批量导入进度（≥2 个文件时显示，结束后停留 0.9s 再收起）----
  let importProgressTimer = null;
  function setImportProgress(done, total, failed) {
    if (!assetProgress || total < 2) return;
    if (importProgressTimer) { clearTimeout(importProgressTimer); importProgressTimer = null; }
    assetProgress.classList.remove("hidden");
    const pct = total ? Math.min(100, Math.round(done * 100 / total)) : 0;
    assetProgressFill.style.width = pct + "%";
    assetProgressText.textContent = "导入中 " + done + "/" + total + "（" + pct + "%）"
      + (failed ? " · 失败 " + failed : "");
  }
  function finishImportProgress() {
    if (!assetProgress || assetProgress.classList.contains("hidden")) return;
    importProgressTimer = setTimeout(() => {
      assetProgress.classList.add("hidden");
      assetProgressFill.style.width = "0%";
    }, 900);
  }

  async function refreshAssets() {
    try {
      const r = await fetch("/api/assets", {cache: "no-store"});
      // 纯静态打开（双击 index.html、或把编辑器当网页分发）时没有 Python 原稿后端，
      // /api/assets 会回一段 404 的 HTML —— 这时 json() 抛错，旧代码把它当"读取失败"红字挂出来，
      // 让人以为自己把素材弄坏了。没有后端不是错误：素材本来就走浏览器存储，静默降级即可。
      const isJson = (r.headers.get("content-type") || "").toLowerCase().includes("json");
      if (!r.ok || !isJson) {
        assetsReady = false;
      } else {
        const resp = await r.json();
        if (resp && resp.ok) {
          assets = resp.assets || assets;
          refreshClothesline();
          assetsReady = true;
        } else {
          setAssetHint((resp && resp.message) || "素材清单读取失败", true);
        }
      }
    } catch (e) {
      assetsReady = false;
      if (window.console && console.debug) console.debug("素材清单：静态模式，跳过", e);
    }
    if (assetCat === "characters") window.__characterLib = null;  // V1：刷新按钮同时重读角色库
    renderAssets();
    updateMissingBar();
    if (window.__proAfterAssets) window.__proAfterAssets();
  }
  // 离线素材库加完图后要能立刻刷出来（editor/gal_offline.js 那边调这个）
  window.__refreshAssets = refreshAssets;

  function renderAssets() {
    if (assetCat === "characters") { renderCharacterAssets(); return; }
    assetBody.innerHTML = "";
    if (window.__MYONLAssetsExt) window.__MYONLAssetsExt.afterRender(assetBody, assetCat, assetQuery);  // P309/P310：封面角标 + 其他作品（逻辑在新文件）
    const all = assets[assetCat] || [];
    const q = assetQuery.trim().toLowerCase();   // E-3：当前分类内按文件名过滤
    const list = q ? all.filter(n => String(n).toLowerCase().includes(q)) : all;
    if (!list.length) {
      const empty = document.createElement("div");
      empty.className = "asset-empty";
      empty.textContent = q
        ? CAT_LABEL[assetCat] + "：没有匹配「" + assetQuery + "」的素材"
        : CAT_LABEL[assetCat] + "：暂无素材，把文件拖到这里导入";
      assetBody.appendChild(empty); return;
    }
    list.forEach(name => {
      const card = document.createElement("div");
      card.className = "asset-card";
      card.draggable = true;
      card.title = name + "（拖到代码区生成指令）";
      card.addEventListener("dragstart", (e) => {
        e.dataTransfer.effectAllowed = "copy";
        e.dataTransfer.setData("text/plain", JSON.stringify({ category: assetCat, name }));
        setAssetHint("把「" + name + "」拖到左侧代码区即可生成指令");
      });

      if (assetCat === "audio") {
        const ph = document.createElement("div");
        ph.className = "ph";
        ph.textContent = "♪";
        card.appendChild(ph);
        const play = document.createElement("div");
        play.className = "play";
        play.textContent = "▶ 试听";
        play.addEventListener("click", (e) => {
          e.stopPropagation();
          toggleAudio(name, play);
        });
        card.appendChild(play);
      } else if (assetCat === "fonts") {
        const ph = document.createElement("div");
        ph.className = "ph";
        ph.textContent = "Aa";
        card.appendChild(ph);
      } else {
        const img = document.createElement("img");
        img.loading = "lazy";  // 按需加载，20GB 项目也不卡
        img.alt = name;
        img.src = thumbURL(assetCat, name);
        card.appendChild(img);
      }

      const nm = document.createElement("div");
      nm.className = "nm";
      nm.textContent = name;
      card.appendChild(nm);
      assetBody.appendChild(card);
    });
  }

  // ---- V1：素材库「角色」分类（与图片/音频并列）----
  function characterLib() {
    const lib = window.__characterLib;
    return (lib && Array.isArray(lib.characters)) ? lib.characters : [];
  }

  function characterAvatar(c) {
    const av = (c && c.avatars) || {};
    const keys = Object.keys(av);
    if (!keys.length) return "";
    const preferred = av["默认"] ? "默认" : (av["normal"] ? "normal" : keys[0]);
    return av[preferred] || "";
  }

  function ensureCharacters() {
    if (window.__characterLib) return Promise.resolve();
    return fetch("/api/characters", { cache: "no-store" })
      .then(r => r.json())
      .then(d => {
        window.__characterLib = (d && d.data) || { schema: 1, characters: [] };
        if (assetCat === "characters") renderAssets();
      })
      .catch(() => {});
  }

  function renderCharacterAssets() {
    assetBody.innerHTML = "";
    ensureCharacters();
    const q = assetQuery.trim().toLowerCase();
    const list = characterLib().filter(c =>
      !q || String(c.id + " " + (c.name || "")).toLowerCase().includes(q));
    if (!list.length) {
      const empty = document.createElement("div");
      empty.className = "asset-empty";
      empty.textContent = q
        ? "角色：没有匹配「" + assetQuery + "」的角色"
        : "角色：暂无角色，先在角色库里建一个";
      assetBody.appendChild(empty);
      if (!q) {
        const add = document.createElement("button");
        add.type = "button";
        add.className = "icon-btn";
        add.id = "assetCharAdd";
        add.textContent = "＋ 新建角色";
        add.addEventListener("click", () => {
          if (window.__openCharacterManager) window.__openCharacterManager();
        });
        assetBody.appendChild(add);
      }
      return;
    }
    list.forEach(c => {
      const expr = Object.keys(c.avatars || {})[0] || "默认";
      const card = document.createElement("div");
      card.className = "asset-card";
      card.draggable = true;
      card.title = (c.name || c.id) + "（拖到代码区生成 @show；单击编辑角色）";
      card.addEventListener("dragstart", (e) => {
        e.dataTransfer.effectAllowed = "copy";
        e.dataTransfer.setData("text/plain",
          JSON.stringify({ category: "characters", name: c.id + " " + expr }));
        setAssetHint("把「" + (c.name || c.id) + "」拖到左侧代码区即可生成登场指令");
      });
      card.addEventListener("click", () => {
        if (window.__openCharacterManager) window.__openCharacterManager(c.id);
      });
      const av = characterAvatar(c);
      if (av) {
        const img = document.createElement("img");
        img.loading = "lazy";
        img.alt = c.id;
        img.src = assetURL("images", av);
        card.appendChild(img);
      } else {
        const ph = document.createElement("div");
        ph.className = "ph";
        ph.textContent = String((c.name || c.id) || "?").slice(0, 2);
        card.appendChild(ph);
      }
      const nm = document.createElement("div");
      nm.className = "nm";
      nm.textContent = c.name || c.id;
      card.appendChild(nm);
      assetBody.appendChild(card);
    });
  }

  function toggleAudio(name, el) {
    if (playingAudio && playingAudio.dataset.name === name) {
      playingAudio.pause();
      playingAudio = null;
      el.textContent = "▶ 试听";
      return;
    }
    if (playingAudio) {
      playingAudio.pause();
      playingAudio = null;
      assetBody.querySelectorAll(".play").forEach(p => { p.textContent = "▶ 试听"; });
    }
    const audio = new Audio(assetURL("audio", name));
    audio.dataset.name = name;
    audio.onended = () => {
      el.textContent = "▶ 试听";
      if (playingAudio === audio) playingAudio = null;
    };
    audio.play().catch(() => setAssetHint("试听失败：浏览器无法播放该音频", true));
    el.textContent = "■ 停止";
    playingAudio = audio;
  }

  // ---- 拖拖导入 ----
  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(String(r.result).split(",", 2)[1] || "");
      r.onerror = () => reject(r.error);
      r.readAsDataURL(file);
    });
  }

  // D2：导入期间在活动栏「素材库」按钮上转圈（批量多文件也只在结束时停一次）
  async function importFiles(fileList, dropPoint) {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    setActImporting(true);
    try {
      await importFilesInner(files, dropPoint);
    } finally {
      setActImporting(false);
      finishImportProgress();
    }
  }

  async function importFilesInner(files, dropPoint) {
    const at = dropPoint || lastImportPoint;
    const msgs = [];
    const imported = [];
    let okCount = 0, errCount = 0;
    const total = files.length;
    let processed = 0;
    const step = () => setImportProgress(++processed, total, errCount);   // E-3：逐个更新进度
    for (const f of files) {
      const ext = (f.name.split(".").pop() || "").toLowerCase();
      let category = null;
      if (["png", "jpg", "jpeg", "webp"].includes(ext)) category = "images";
      else if (["wav", "ogg", "mp3"].includes(ext)) category = "audio";
      else if (["ttf", "otf"].includes(ext)) category = "fonts";
      if (!category) {
        msgs.push("「" + f.name + "」类型不支持（只收图片/音频/字体）");
        errCount++;
        step();
        continue;
      }
      // 同名冲突三选：覆盖 / 改名 / 取消
      let overwrite = false;
      const stem = f.name.replace(/\.[^.]+$/, "");
      if ((assets[category] || []).includes(stem)) {
        const choice = await askAssetConflict(f.name);
        if (choice === "cancel") {
          msgs.push("「" + f.name + "」已取消");
          step();
          continue;
        }
        overwrite = choice === "overwrite";
      }
      let b64;
      try {
        b64 = await fileToBase64(f);
      } catch (e) {
        msgs.push("「" + f.name + "」读取失败");
        errCount++;
        step();
        continue;
      }
      try {
        const resp = await postJSON("/api/import", {
          category, filename: f.name, data_b64: b64, overwrite,
        });
        if (resp.ok) {
          const note = resp.overwritten ? "（已覆盖同名文件）"
            : (resp.renamed_from ? "（重名，改存为 " + resp.name + "）" : "");
          msgs.push("已导入 " + resp.path + note);
          // P64：手机拍的照片动辄 3–8 MB，导出成单文件会直接翻倍
          if (category === "images" && f.size > 1536 * 1024) {
            msgs.push("「" + resp.name + "」有 " + (f.size / 1048576).toFixed(1)
              + " MB，发出去的单文件会跟着变大（导出时会自动缩到 1600 边内）");
          }
          imported.push({ category, name: resp.name, path: resp.path });
          assetCat = category;
          okCount++;
        } else {
          msgs.push("「" + f.name + "」导入失败：" + (resp.message || "未知错误"));
          errCount++;
        }
      } catch (e) {
        msgs.push("「" + f.name + "」导入请求失败");
        errCount++;
      }
      step();
    }
    // B2：批量导入只发一条汇总 toast，不再每个文件一条
    if (errCount === 0 && total === 1) {
      toast(msgs[0]);  // 单文件成功：显示具体路径
    } else if (errCount === 0) {
      toast("已导入 " + okCount + " 个素材");
    } else if (okCount === 0) {
      toast("导入失败 " + errCount + " 个，请检查素材栏详细提示", true);
    } else {
      toast("已导入 " + okCount + " 个，失败 " + errCount + " 个");
    }
    setAssetHint(msgs.join("；"), msgs.some(m => m.includes("失败") || m.includes("不支持")));
    assetTabs.querySelectorAll(".asset-tab").forEach(t => {
      t.classList.toggle("active", t.dataset.cat === assetCat);
    });
    await refreshAssets();
    queueInserts(imported, at);
  }

  // ---- P20：同名冲突弹窗（覆盖 / 改名 / 取消），返回 Promise<'overwrite'|'rename'|'cancel'> ----
  function askAssetConflict(filename) {
    const modal = $("conflictModal");
    $("conflictDesc").textContent =
      "素材库已有「" + filename + "」。覆盖会替换原文件，改名会自动保存为「名字_1」。";
    modal.style.display = "flex";
    return new Promise((resolve) => {
      const done = (choice) => {
        modal.style.display = "none";
        $("conflictOverwrite").onclick = null;
        $("conflictRename").onclick = null;
        $("conflictCancel").onclick = null;
        resolve(choice);
      };
      $("conflictOverwrite").onclick = () => done("overwrite");
      $("conflictRename").onclick = () => done("rename");
      $("conflictCancel").onclick = () => done("cancel");
    });
  }

  // ---- P20：导入后自动生成指令（图片弹 @bg / @show / @cg 菜单）----
  function queueInserts(items, at) {
    if (!items.length) return;
    if (!editorCfg.auto_insert) {
      if (items.length > 1) toast("已导入 " + items.length + " 个素材（自动生成指令已关闭）");
      return;
    }
    pendingInserts = pendingInserts.concat(items.map(it => ({ ...it, at })));
    processInsertQueue();
  }

  function processInsertQueue() {
    if (insertMenuEl) return;  // 已有菜单打开：等它关闭后继续
    const item = pendingInserts.shift();
    if (!item) return;
    const options = directiveOptions(item.category, item.name);
    if (!options.length) {
      toast("字体已导入：" + item.path + "（在主题里使用）");
      processInsertQueue();
      return;
    }
    options.push({ label: "跳过（不生成指令）", skip: true });
    showInsertMenu(item.at.x, item.at.y, options, (opt) => {
      if (!opt.skip) insertDirective(opt.text);
      processInsertQueue();
    });
  }

  // ---- P20 设置面板：工程目录 / 数据目录 / 自动生成指令 ----
  async function loadConfig() {
    try {
      const cfg = await fetch("/api/config", {cache: "no-store"}).then(r => r.json());
      if (cfg && cfg.ok) editorCfg = cfg;
    } catch (e) { /* 配置读取失败不阻断编辑器 */ }
  }

  function openSettings() {
    $("settingsErr").textContent = "";
    $("setProject").value = editorCfg.project_root || "";
    $("setData").value = editorCfg.custom_data_root ? (editorCfg.data_root || "") : "";
    $("setAutoInsert").checked = editorCfg.auto_insert !== false;
    // 启动动画开关走 localStorage（纯前端，不随工程）
    try { $("setSplash").checked = localStorage.getItem("moyul_splash") !== "off"; } catch (e) { $("setSplash").checked = true; }
    $("setProjectPath").textContent = "当前：" + (editorCfg.project_root || "");
    $("setDataPath").textContent = editorCfg.custom_data_root
      ? "当前：绝对路径 " + editorCfg.data_root + "（移动工程后需重设）"
      : "当前：随工程（" + (editorCfg.project_root || "") + "/images 等）";
    $("setStorageInfo").textContent = MyonlEditorUtils.storageInfoText(editorCfg); $("settingsModal").style.display = "flex";
  }

  function closeSettings() { $("settingsModal").style.display = "none"; }

  async function saveSettings() {
    const project = $("setProject").value.trim();
    if (!project) { $("settingsErr").textContent = "工程目录不能为空"; return; }
    const projectChanged = project !== (editorCfg.project_root || "");
    if (projectChanged && !confirm("切换工程会重新加载编辑器，未保存的修改将丢失。继续？")) return;
    try {
      const body = {project_root: project};
      if (!projectChanged) {
        // 切换工程时不覆盖新工程自己的配置（数据目录/自动插指令跟随新工程）
        body.data_root = $("setData").value.trim();
        body.auto_insert = $("setAutoInsert").checked;
      }
      const resp = await postJSON("/api/config", body);
      if (!resp.ok) { $("settingsErr").textContent = resp.message || "保存失败"; return; }
      // 启动动画开关：纯前端 localStorage
      try {
        localStorage.setItem("moyul_splash", $("setSplash").checked ? "on" : "off");
      } catch (e) {}
      closeSettings();
      if (projectChanged) {
        toast("已切换工程：" + resp.project_root + "，正在重新加载…");
        setTimeout(() => location.reload(), 400);
        return;
      }
      editorCfg = resp;
      toast("设置已保存（.editor_config.json）");
      await refreshAssets();
    } catch (e) {
      $("settingsErr").textContent = "保存请求失败：" + e;
    }
  }

  $("btnSettings").addEventListener("click", openSettings);
  $("settingsCancel").addEventListener("click", closeSettings);
  $("settingsOk").addEventListener("click", saveSettings);
  $("setProjectReset").addEventListener("click", () => {
    $("setProject").value = editorCfg.project_root || "";
  });
  $("setDataReset").addEventListener("click", () => {
    $("setData").value = "";
    $("setDataPath").textContent = "留空 = 随工程（移动工程不失效）";
  });


  ["dragenter", "dragover"].forEach(type => {
    assetPane.addEventListener(type, (e) => {
      e.preventDefault();
      assetPane.classList.add("dragover");
    });
  });
  assetPane.addEventListener("dragleave", (e) => {
    if (!assetPane.contains(e.relatedTarget)) assetPane.classList.remove("dragover");
  });
  assetPane.addEventListener("drop", (e) => {
    e.preventDefault();
    assetPane.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files.length) {
      lastImportPoint = { x: e.clientX, y: e.clientY };
      importFiles(e.dataTransfer.files, lastImportPoint);
    }
  });
  $("assetImportBtn").addEventListener("click", () => {
    const r = $("assetImportBtn").getBoundingClientRect();
    lastImportPoint = { x: r.left, y: r.bottom + 6 };
    assetFile.click();
  });
  assetFile.addEventListener("change", () => {
    importFiles(assetFile.files, lastImportPoint);
    assetFile.value = "";
  });

  // 从网址导入：贴一条图片/音频直链，由后端下载下来存成本地素材。
  // 不做"运行时就加载远程图"——那样导出的单文件一出网就花，发给别人等于发个空壳。
  (function setupUrlImport() {
    const btn = $("assetUrlBtn");
    if (!btn) return;
    btn.addEventListener("click", async () => {
      const url = prompt("粘贴图片或音频的直链（http:// 或 https:// 开头）：", "https://");
      if (!url) return;
      const u = url.trim();
      if (!/^https?:\/\//i.test(u)) { toast("要 http:// 或 https:// 开头的直链"); return; }
      btn.disabled = true;
      const old = btn.textContent;
      btn.textContent = "…";
      try {
        const r = await postJSON("/api/import_url", { url: u });
        if (r && r.ok) {
          toast("已从网址导入" + (r.bytes ? ("（" + Math.round(r.bytes / 1024) + " KB）") : ""));
          await refreshAssets();
        } else {
          toast((r && r.message) || "导入失败");
        }
      } catch (e) {
        toast("导入失败：" + (e && e.message ? e.message : e));
      } finally {
        btn.disabled = false;
        btn.textContent = old;
      }
    });
  })();

  // P64：手机素材导入。手机上「点 ＋ 选文件」和电脑不是一个手感：
  // 相册里全是图、还常常想现场拍一张。所以窄屏多给一个「拍照」入口，
  // 走 capture=environment 直接开相机，拍完当素材导入。
  (function setupCaptureImport() {
    if (!window.matchMedia("(max-width:860px), (max-height:520px), (pointer:coarse) and (hover:none) and (max-width:1400px)").matches) return;
    const cam = document.createElement("input");
    cam.type = "file";
    cam.accept = "image/*";
    cam.capture = "environment";
    cam.style.display = "none";
    cam.id = "assetCam";
    document.body.appendChild(cam);
    const anchor = $("assetImportBtn");
    if (!anchor || !anchor.parentNode) return;
    const btn = document.createElement("button");
    btn.className = "icon-btn";
    btn.id = "assetCamBtn";
    btn.title = "拍一张当素材";
    btn.textContent = "◉";
    anchor.parentNode.insertBefore(btn, anchor.nextSibling);
    btn.addEventListener("click", () => cam.click());
    cam.addEventListener("change", () => {
      importFiles(cam.files, lastImportPoint);
      cam.value = "";
    });
  })();
  $("assetRefresh").addEventListener("click", refreshAssets);
  $("assetCollapse").addEventListener("click", () => setAssetOpen(false));

  // ---- P20 三栏布局：可拖分隔条 + 宽度记忆 + 素材抽屉 ----
  const LAYOUT_KEY = "gal_editor_layout";
  const splitTree = $("splitTree");
  const splitEdit = $("splitEdit");
  const filePane = $("filePane");
  const mainEl = document.querySelector(".main");

  function loadLayout() {
    let o = {};
    try { o = JSON.parse(localStorage.getItem(LAYOUT_KEY) || "{}"); } catch (e) {}
    if (o.tree) document.documentElement.style.setProperty("--tree-w", o.tree + "px");
    if (o.right) document.documentElement.style.setProperty("--right-w", o.right + "px");
    // P42：默认展开三列（文件树），折叠只由用户手动触发，不再恢复上次折叠状态
  }
  function saveLayout(patch) {
    try {
      const o = JSON.parse(localStorage.getItem(LAYOUT_KEY) || "{}");
      Object.assign(o, patch);
      localStorage.setItem(LAYOUT_KEY, JSON.stringify(o));
    } catch (e) {}
  }
  function setTreeCollapsed(on) {
    filePane.classList.toggle("collapsed", on);
    $("fpCollapse").textContent = on ? "⟩" : "⟨";
    $("fpCollapse").title = on ? "展开文件栏" : "折叠文件栏";
    saveLayout({treeCollapsed: on});
  }

  // ---- D3：侧栏分区分组折叠（工程文件 / 章节大纲，chevron + 状态记忆）----
  const SIDE_GROUP_KEY = "moyul_side_groups";
  const sideGroups = {};
  try { Object.assign(sideGroups, JSON.parse(localStorage.getItem(SIDE_GROUP_KEY) || "{}")); } catch (e) {}

  function applySideGroup(name, collapsed) {
    sideGroups[name] = !!collapsed;
    const body = name === "tree" ? $("fpTree") : $("fpOutline");
    const chev = name === "tree" ? $("fpTreeChev") : $("fpOutlineChev");
    if (body) body.classList.toggle("hidden", !!collapsed);
    if (chev) chev.textContent = collapsed ? "▸" : "▾";
    try { localStorage.setItem(SIDE_GROUP_KEY, JSON.stringify(sideGroups)); } catch (e) {}
  }

  function wireSideGroup(headId, name) {
    const head = $(headId);
    if (!head) return;
    head.addEventListener("click", (ev) => {
      if (ev.target.closest("button")) return;   // 头部按钮（＋章节 / 折叠栏 / 刷新）不触发分组折叠
      applySideGroup(name, !sideGroups[name]);
    });
    applySideGroup(name, !!sideGroups[name]);    // 启动时恢复上次折叠状态
  }
  wireSideGroup("fpTreeHead", "tree");
  wireSideGroup("fpOutlineHead", "outline");
  function setAssetOpen(open) {
    assetPane.classList.toggle("open", open);
    $("btnAssets").classList.toggle("active", open);
    if (open) refreshAssets();
  }

  function dragSplit(splitEl, getStart, apply) {
    splitEl.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      splitEl.classList.add("dragging");
      document.body.classList.add("col-resizing");
      const startX = e.clientX;
      const start = getStart();
      let last = null;
      const move = (ev) => { last = apply(start, ev.clientX - startX); };
      const up = () => {
        splitEl.classList.remove("dragging");
        document.body.classList.remove("col-resizing");
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
        if (last) saveLayout(last);
      };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
    });
  }

  // 章节树 | 编辑区
  dragSplit(splitTree,
    () => filePane.getBoundingClientRect().width,
    (start, dx) => {
      if (filePane.classList.contains("collapsed")) setTreeCollapsed(false);
      const w = Math.max(140, Math.min(460, start + dx));
      document.documentElement.style.setProperty("--tree-w", w + "px");
      return {tree: Math.round(w)};
    });

  // 编辑区 | 预览+检查器
  dragSplit(splitEdit,
    () => $("splitEdit").nextElementSibling.getBoundingClientRect().width,
    (start, dx) => {
      const maxW = Math.max(320, mainEl.clientWidth - 380);
      const w = Math.max(300, Math.min(maxW, start - dx));
      document.documentElement.style.setProperty("--right-w", w + "px");
      return {right: Math.round(w)};
    });

  // 双击分隔条恢复默认宽度
  splitTree.addEventListener("dblclick", () => {
    document.documentElement.style.setProperty("--tree-w", "220px");
    setTreeCollapsed(false);
    saveLayout({tree: 220});
  });
  splitEdit.addEventListener("dblclick", () => {
    document.documentElement.style.setProperty("--right-w", "520px");
    saveLayout({right: 520});
  });

  $("fpCollapse").addEventListener("click", () => setTreeCollapsed(!filePane.classList.contains("collapsed")));
  // P43：预览工具栏（Reload / Go to cursor / Float window）
  $("pvReload").addEventListener("click", () => { scheduleCheck(true); setPreviewBar(true, "已重载"); });
  $("pvGoto").addEventListener("click", () => { source.focus(); const l = source.value.slice(0, source.selectionStart).split("\n").length; setPreviewBar(true, `光标在第 ${l} 行`); });
  $("pvFloat").addEventListener("click", () => { window.open(location.href, "_blank"); });
  $("btnAssets").addEventListener("click", () => setAssetOpen(!assetPane.classList.contains("open")));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && assetPane.classList.contains("open")) setAssetOpen(false);
  });
  assetTabs.addEventListener("click", (e) => {
    const tab = e.target.closest(".asset-tab");
    if (!tab) return;
    assetCat = tab.dataset.cat;
    assetTabs.querySelectorAll(".asset-tab").forEach(t => {
      t.classList.toggle("active", t === tab);
    });
    renderAssets();
  });

  // ---- 拖剪式补全：素材 → 指令行 ----
  function directiveOptions(category, name) {
    if (category === "characters") {
      // V1：素材库「角色」拖拽——名字里带表情（"角色id 表情"）
      const parts = String(name).trim().split(/\s+/);
      const cid = parts[0] || "角色ID";
      const expr = parts.slice(1).join(" ") || "默认";
      return [
        { label: "@show " + cid + " " + expr + "（登场立绘）", text: "@show " + cid + " " + expr },
        { label: "@character " + cid + " #ffffff（注册角色）", text: "@character " + cid + " #ffffff" },
        { label: "@ " + cid + " （写一句台词）", text: "@ " + cid + " " },
      ];
    }
    if (category === "images") {
      const opts = [
        { label: "@bg " + name + "（作背景）", text: "@bg " + name },
        { label: "@cg " + name + "（作 CG / 回忆画面）", text: "@cg " + name },
      ];
      const cut = name.indexOf("_");
      if (cut > 0) {
        opts.push({
          label: "@show " + name.slice(0, cut) + " " + name.slice(cut + 1) + "（作立绘）",
          text: "@show " + name.slice(0, cut) + " " + name.slice(cut + 1),
        });
      } else {
        opts.push({ label: "@show 角色ID 表情（作立绘，需补参数）", text: "@show 角色ID 表情" });
      }
      return opts;
    }
    if (category === "anims") {
      const parts = name.split("_");
      if (parts.length >= 3) {
        const anim = parts[parts.length - 1];
        const expr = parts[parts.length - 2];
        const char = parts.slice(0, parts.length - 2).join("_");
        return [{ label: "@show " + char + " " + expr + " anim=" + anim, text: "@show " + char + " " + expr + " anim=" + anim }];
      }
      return [{ label: "@show 角色ID 表情 anim=" + name, text: "@show 角色ID 表情 anim=" + name }];
    }
    if (category === "videos") {
      // P131：视频有两种来源，别让作者猜。
      // 手机相册进来的是一段真视频文件（mp4/webm），必须带 file 才是「解视频」，
      // 不带 file 那是老的帧序列写法（images/videos/名_001.png 连号）。
      return [
        { label: "@video " + name + " file（真视频，循环播）", text: "@video " + name + " file" },
        { label: "@video " + name + " file loop=0（播完停在最后一帧）", text: "@video " + name + " file loop=0" },
        { label: "@video " + name + "（帧序列，需 images/videos/" + name + "_001.png 起连号）", text: "@video " + name },
      ];
    }
    if (category === "audio") {
      return [
        { label: "@music " + name + "（背景音乐）", text: "@music " + name },
        { label: "@sfx " + name + "（音效）", text: "@sfx " + name },
        { label: "@voice " + name + "（配音，须紧跟台词）", text: "@voice " + name },
      ];
    }
    return [];  // 字体不生成指令
  }

  function closeInsertMenu() {
    if (insertMenuEl) {
      insertMenuEl.remove();
      insertMenuEl = null;
      const onClose = insertMenuOnClose;
      insertMenuOnClose = null;
      if (onClose) onClose();
    }
  }

  function showInsertMenu(x, y, options, onPick, onClose) {
    closeInsertMenu();
    const menu = document.createElement("div");
    menu.className = "insert-menu";
    menu.style.left = Math.max(8, Math.min(x, window.innerWidth - 260)) + "px";
    menu.style.top = y + "px";
    options.forEach(opt => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = opt.label;
      b.addEventListener("click", () => {
        insertMenuOnClose = null;  // 主动选择：不再触发“关闭后继续队列”
        closeInsertMenu();
        onPick(opt);
      });
      menu.appendChild(b);
    });
    document.body.appendChild(menu);
    insertMenuEl = menu;
    insertMenuOnClose = onClose || null;
    setTimeout(() => {
      document.addEventListener("mousedown", onDocDown, { once: true });
    }, 0);
    function onDocDown(e) {
      if (insertMenuEl && !insertMenuEl.contains(e.target)) closeInsertMenu();
    }
  }

  function insertDirective(text) {
    const val = source.value;
    const pos = source.selectionStart;
    const lineStart = val.lastIndexOf("\n", pos - 1) + 1;
    const atLineStart = val.slice(lineStart, pos).trim() === "";
    const payload = (atLineStart ? "" : "\n") + text + "\n";
    const caret = pos + payload.length;
    setSourceValue(val.slice(0, pos) + payload + val.slice(pos), caret, caret);
    updateLineNumbers();
    scheduleCheck();
    setPreviewBar(true, "已生成指令：" + text);
  }

  function handleAssetDrop(e, dataTransfer) {
    const raw = dataTransfer.getData("text/plain");
    if (!raw) return false;
    let payload;
    try { payload = JSON.parse(raw); } catch (err) { return false; }
    if (!payload || !payload.category || !payload.name) return false;
    const options = directiveOptions(payload.category, payload.name);
    if (!options.length) {
      setPreviewBar(false, "字体素材不生成指令：请在游戏设置里使用字体");
      return true;
    }
    showInsertMenu(e.clientX, e.clientY, options, (opt) => insertDirective(opt.text));
    return true;
  }

  source.addEventListener("dragover", (e) => {
    if (e.dataTransfer.types.includes("text/plain")) {
      e.preventDefault();
      e.dataTransfer.dropEffect = "copy";
    }
  });
  source.addEventListener("drop", (e) => {
    if (handleAssetDrop(e, e.dataTransfer)) e.preventDefault();
  });
  // 落在代码区外：不静默，明确提示
  document.addEventListener("drop", (e) => {
    if (e.defaultPrevented) return;
    if (assetPane.contains(e.target)) return;
    if (e.dataTransfer.getData("text/plain")) {
      setPreviewBar(false, "拖拽落点无效：请把素材拖到左侧代码区");
    }
  });

  // ---- 缺素材可视化（本地按素材清单比对，含行号）----
  function scanMissing() {
    if (!assetsReady) return [];
    // 清单整体为空（服务端 data_root 没指向当前工程目录时会这样）就直接闭嘴：
    // 宁可暂时不提示，也不要给用户糊一屏「缺素材」红字，而图明明都在磁盘上
    if (!(assets.images || []).length && !(assets.audio || []).length) return [];
    const lines = source.value.split("\n");
    // 素材清单里的名字有时带扩展名、有时不带：两边都归一化再比，
    // 否则示例工程一打开就满屏红字「缺素材」，明明图都在
    const bare = (s) => String(s || "").replace(/\.(png|jpg|jpeg|webp|gif|ogg|mp3|wav|m4a)$/i, "");
    const has = (cat, n) => {
      const list = assets[cat] || [];
      const want = bare(n);
      return list.some((x) => bare(x) === want);
    };
    const out = [];
    lines.forEach((raw, i) => {
      const line = raw.trim();
      let m;
      if ((m = line.match(/^@bg\s+(\S+)/))) {
        if (!has("images", m[1])) out.push({ line: i + 1, what: "@bg", msg: "images/" + m[1] + ".png" });
      } else if ((m = line.match(/^@video\s+(\S+)/))) {
        if (!has("videos", m[1])) out.push({ line: i + 1, what: "@video", msg: "images/videos/" + m[1] + "_001.png" });
      } else if ((m = line.match(/^@(music|sfx|voice)\s+(\S+)/))) {
        if (!has("audio", m[2])) out.push({ line: i + 1, what: "@" + m[1], msg: "audio/" + m[2] + ".ogg" });
      } else if ((m = line.match(/^@show\s+(\S+)\s+(\S+)/))) {
        const key = m[1] + "_" + m[2];
        const animOk = (assets.anims || []).some(n => n.startsWith(key + "_"));
        if (!has("images", key) && !animOk) {
          out.push({ line: i + 1, what: "@show", msg: "images/" + key + ".png" });
        }
      }
    });
    return out;
  }

  function jumpToLine(line) {
    if (!line || line < 1) return;   // 非行级错误（如目录不可写）不跳转
    const lines = source.value.split("\n");
    let pos = 0;
    for (let i = 0; i < line - 1 && i < lines.length; i++) pos += lines[i].length + 1;
    if (sourceWrap.style.display === "none") switchTab("source");
    source.focus();
    source.selectionStart = source.selectionEnd = pos;
    source.scrollTop = window.__hlScrollTopForLine
      ? window.__hlScrollTopForLine(line, 2) : Math.max(0, (line - 3) * (1.6 * 14));
    updateLineNumbers();
  }

  function updateMissingBar() {
    const missing = scanMissing();
    if (!missing.length) {
      missingBar.style.display = "none";
      missingBar.innerHTML = "";
      return;
    }
    missingBar.style.display = "block";
    const shown = missing.slice(0, 8).map(m =>
      `<span class="ml" data-line="${m.line}">第 ${m.line} 行 ${m.what} 缺 ${m.msg}</span>`
    ).join("　·　");
    missingBar.innerHTML = `<b>缺素材 ${missing.length} 处</b>　` + shown +
      (missing.length > 8 ? `　…等共 ${missing.length} 处` : "");
    missingBar.querySelectorAll(".ml").forEach(el => {
      el.addEventListener("click", () => jumpToLine(parseInt(el.dataset.line, 10)));
    });
  }

  // ---- 新建游戏弹窗（与 CLI `py -m engine.cli new` 共用后端生成函数）----
  const newGameModal = $("newGameModal");
  const newGameName = $("newGameName");
  const newGameDir = $("newGameDir");
  const newGameErr = $("newGameErr");

  function openNewGame() {
    newGameErr.textContent = "";
    newGameName.value = "";
    newGameDir.value = "";
    newGameModal.style.display = "flex";
    setTimeout(() => newGameName.focus(), 30);
  }
  function closeNewGame() { newGameModal.style.display = "none"; }

  async function browseNewGameDir() {
    newGameErr.textContent = "";
    try {
      const resp = await fetch("/api/browse", {method: "POST"}).then(r => r.json());
      if (resp.ok && resp.path) {
        newGameDir.value = resp.path;
      } else if (!resp.ok) {
        newGameErr.textContent = resp.message || "目录选择不可用，可手动输入路径";
      }
    } catch (e) {
      newGameErr.textContent = "请求失败：" + e;
    }
  }

  async function submitNewGame() {
    const name = newGameName.value.trim();
    if (!name) { newGameErr.textContent = "游戏名不能为空"; return; }
    const base_dir = newGameDir.value.trim();
    // P46：主题/对齐选项随创建请求下发（后端 newgame.create_game 校验）
    const theme = $("newGameTheme").value;
    const align = $("newGameAlign").value;
    const payload = {name, theme, align};
    if (base_dir) payload.base_dir = base_dir;
    try {
      const resp = await fetch("/api/new", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload),
      }).then(r => r.json());
      if (resp.ok) {
        closeNewGame();
        await loadScript();
        await refreshAssets();
        statusEl.textContent = resp.message || "已创建";
        statusEl.className = "status ok";
      } else {
        newGameErr.textContent = resp.message || "创建失败";
      }
    } catch (e) {
      newGameErr.textContent = "请求失败：" + e;
    }
  }

  $("btnNew").addEventListener("click", openNewGame);
  $("newGameCancel").addEventListener("click", closeNewGame);
  $("newGameOk").addEventListener("click", submitNewGame);

  // ---- P46 富文本工具栏：选中文字包标记（引擎 richtext 渲染，语法见开发者指南）----
  function richWrap(open, close) {
    const ta = $("source");
    const s = ta.selectionStart, e = ta.selectionEnd;
    if (s === e) { statusEl.textContent = "先在剧本里选中一段文字"; statusEl.className = "status warn"; return; }
    ta.setRangeText(open + ta.value.slice(s, e) + close, s, e, "select");
    ta.dispatchEvent(new Event("input", {bubbles: true}));
    ta.focus();
  }
  document.querySelectorAll("#richToolbar [data-rich]").forEach(btn => {
    btn.addEventListener("click", () => richWrap(`{${btn.dataset.rich}}`, `{/${btn.dataset.rich}}`));
  });
  $("richColor").addEventListener("change", ev => {
    if (ev.target.value) richWrap(`{color=${ev.target.value}}`, "{/color}");
    ev.target.value = "";
  });
  $("richSize").addEventListener("change", ev => {
    if (ev.target.value) richWrap(`{size=${ev.target.value}}`, "{/size}");
    ev.target.value = "";
  });
  $("newGameBrowse").addEventListener("click", browseNewGameDir);
  newGameName.addEventListener("keydown", (e) => {
    if (e.key === "Enter") submitNewGame();
    if (e.key === "Escape") closeNewGame();
  });
  newGameModal.addEventListener("click", (e) => { if (e.target === newGameModal) closeNewGame(); });

  // ---- P35 打包发布：项目选择 / 必填档案 / 版本迭代 / 后台构建进度 ----
  const packModal = $("packModal");
  const packProject = $("packProject");
  const packMeta = $("packMeta");
  const packErrors = $("packErrors");
  const packStatusEl = $("packStatus");
  let packProjects = [];
  let packProfile = null;
  let packFolder = "";
  let packPollTimer = null;

  function packEsc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g,
      c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  }
  function packSetStatus(text, cls) {
    packStatusEl.textContent = text;
    packStatusEl.className = "pack-status" + (cls ? " " + cls : "");
  }
  function packShowErrors(errors, fallback) {
    const list = Array.isArray(errors) ? errors : [];
    if (list.length) {
      packErrors.innerHTML = "请先完善以下必填项：<br>" + list.map(packEsc).join("<br>");
    } else {
      packErrors.textContent = fallback || "";
    }
  }
  function packCollectProfile() {
    const base = packProfile && typeof packProfile === "object" ? {...packProfile} : {};
    base.game_name = $("packName").value.trim();
    base.version = $("packVersion").value.trim();
    base.icon = $("packIcon").value.trim();
    base.release_notes = $("packNotes").value.trim();
    base.publisher = {
      name: $("packPublisher").value.trim(),
      account_id: $("packAccount").value.trim(),
      channel: $("packChannel").value.trim(),
      contact: $("packContact").value.trim(),
    };
    return base;
  }
  function packFillProfile(profile) {
    packProfile = profile || {};
    const pub = packProfile.publisher || {};
    $("packName").value = packProfile.game_name || packFolder || "";
    $("packVersion").value = packProfile.version || "1.0.0";
    $("packIcon").value = packProfile.icon || "icon.png";
    $("packPublisher").value = pub.name || "";
    $("packAccount").value = pub.account_id || "";
    $("packChannel").value = pub.channel || "";
    $("packContact").value = pub.contact || "";
    $("packNotes").value = packProfile.release_notes || "";
  }
  function packRenderMeta() {
    const row = packProjects.find(p => p.folder === packFolder);
    if (!row) { packMeta.innerHTML = ""; return; }
    const latest = row.latest || {};
    if (row.packaged) {
      packMeta.innerHTML =
        `<span class="pack-chip">已打包 v${packEsc(row.version)} · 构建 #${row.build_count}</span>` +
        `<span>上次产物：${packEsc(latest.output_dir || "")}</span>` +
        `<span>${packEsc(latest.built_at || "")}</span>`;
    } else {
      packMeta.innerHTML = `<span class="pack-chip warn">尚未打包</span>` +
        `<span>填写游戏名 / 图标 / 运营号后即可生成首个版本</span>`;
    }
  }
  async function packLoadProfile(folder) {
    packFolder = folder;
    packProfile = null;
    packErrors.textContent = "";
    if (!folder) {
      packSetStatus("没有可打包项目：请先在 games/ 下新建游戏。", "fail");
      return;
    }
    let resp;
    try {
      resp = await fetch("/api/pack/profile?project=" + encodeURIComponent(folder))
        .then(r => r.json());
    } catch (e) {
      // 读取失败：清空表单，避免把上一个项目的档案存到新项目名下
      packFillProfile({});
      packSetStatus("读取打包配置失败：无法连接编辑器服务，请稍后重试", "fail");
      return;
    }
    if (!resp.ok) {
      packFillProfile({});
      packSetStatus(resp.message || "读取打包配置失败", "fail");
      return;
    }
    packFillProfile(resp.profile);
    packShowErrors(resp.errors);
    packRenderMeta();
    $("packBump").value = "";
    packSetStatus("已加载打包配置。修改后可直接打包，或先保存配置。");
  }
  async function packLoadProjects() {
    let resp;
    try {
      resp = await fetch("/api/pack/projects").then(r => r.json());
    } catch (e) {
      packSetStatus("读取项目列表失败：无法连接编辑器服务，请稍后重试", "fail");
      return;
    }
    if (!resp.ok) {
      packSetStatus(resp.message || "读取项目列表失败", "fail");
      return;
    }
    packProjects = resp.projects || [];
    packProject.innerHTML = packProjects.length
      ? packProjects.map(p => `<option value="${packEsc(p.folder)}">${packEsc(p.game_name)}` +
          `${p.packaged ? " · v" + packEsc(p.version) + " · #" + p.build_count : " · 未打包"}</option>`).join("")
      : `<option value="">（暂无项目）</option>`;
    const current = packProjects.find(p => p.folder === resp.current);
    packFolder = current ? current.folder : (packProjects[0] ? packProjects[0].folder : "");
    if (packFolder) packProject.value = packFolder;
    await packLoadProfile(packFolder);
  }
  async function packPreviewVersion() {
    const bump = $("packBump").value;
    if (!packFolder) return;
    if (!bump) {
      $("packVersion").value = (packProfile && packProfile.version) || "1.0.0";
      return;
    }
    let resp;
    try {
      resp = await fetch("/api/pack/version?project=" + encodeURIComponent(packFolder) +
        "&bump=" + encodeURIComponent(bump)).then(r => r.json());
    } catch (e) {
      packSetStatus("版本号预览失败：无法连接编辑器服务，请稍后重试", "fail");
      return;
    }
    if (resp.ok) $("packVersion").value = resp.version;
  }
  async function packSaveProfile(silent) {
    if (!packFolder) return false;
    let resp;
    try {
      resp = await fetch("/api/pack/profile", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({project: packFolder, profile: packCollectProfile()}),
      }).then(r => r.json());
    } catch (e) {
      packShowErrors([], "保存失败：无法连接编辑器服务，请稍后重试");
      if (!silent) packSetStatus("保存失败：无法连接编辑器服务，请稍后重试", "fail");
      return false;
    }
    if (!resp.ok) {
      packShowErrors([], resp.message || "保存失败");
      return false;
    }
    packProfile = packCollectProfile();
    packShowErrors(resp.errors);
    if (!silent) packSetStatus(resp.message || "配置已保存", resp.errors && resp.errors.length ? "fail" : "ok");
    return true;
  }
  async function packPollJob(jobId) {
    clearInterval(packPollTimer);
    const tick = async () => {
      let resp;
      try {
        resp = await fetch("/api/pack/status?id=" + encodeURIComponent(jobId))
          .then(r => r.json());
      } catch (e) {
        // 轮询失败：停止定时器并给出可操作提示，避免「正在打包……」永远转圈
        clearInterval(packPollTimer);
        packPollTimer = null;
        packSetStatus("查询打包状态失败：无法连接编辑器服务。打包可能在后台继续，稍后点「刷新」查看结果。", "fail");
        return;
      }
      if (!resp.ok) {
        packSetStatus(resp.message || "查询打包状态失败", "fail");
        clearInterval(packPollTimer);
        packPollTimer = null;
        return;
      }
      const job = resp.job;
      if (job.status === "running") {
        packSetStatus(job.message || "正在打包……", "running");
        return;
      }
      clearInterval(packPollTimer);
      if (job.status === "ok") {
        const r = job.result || {};
        const mb = ((r.size_bytes || 0) / 1024 / 1024).toFixed(2);
        await packLoadProjects();
        packSetStatus(
          `打包完成：${r.game_name} v${r.version}（构建 #${r.build_number}）\n` +
          `产物：${r.output_dir}\n体积：${mb} MB\n运营号：${(r.publisher || {}).name || ""} / ${(r.publisher || {}).account_id || ""}`,
          "ok");
      } else {
        packSetStatus(job.message || "打包失败", "fail");
      }
    };
    tick();
    packPollTimer = setInterval(tick, 1500);
  }
  // 一键打包：给"只想打个 exe 自己玩"的人一条最短路。
  // 面板上 8 个字段（版本号 / 迭代方式 / 图标 / 运营号 / 渠道……）是给要发行的人准备的，
  // 不该成为所有人的门槛。这里只补"不填就过不去"的那两个必填项，其余交给后端默认值。
  async function packOneClick() {
    if (!packFolder) {
      packSetStatus("先在上面选一个作品", "fail");
      return;
    }
    const nameEl = $("packName");
    if (nameEl && !nameEl.value.trim()) nameEl.value = packFolder;
    // 运营号是后端的必填项，不填会直接报错——这里给个默认，不让人卡在这一步
    if (!$("packPublisher").value.trim()) $("packPublisher").value = "MYONL";
    if (!$("packAccount").value.trim()) $("packAccount").value = "MYONL-001";
    // 版本号留空且没选迭代方式时，按补丁 +1 走，避免"必须手填版本号"的假门槛
    if (!$("packVersion").value.trim() && !$("packBump").value) $("packBump").value = "patch";
    await packStart();
  }

  async function packStart() {
    if (!packFolder) {
      packSetStatus("请选择游戏项目", "fail");
      return;
    }
    $("packStart").disabled = true;
    packSetStatus("正在提交打包任务……", "running");
    const bump = $("packBump").value;
    const body = {
      project: packFolder,
      profile: packCollectProfile(),
      bump: bump || null,
      version: bump ? null : $("packVersion").value.trim(),
    };
    let resp;
    try {
      resp = await fetch("/api/pack/build", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body),
      }).then(r => r.json());
    } catch (e) {
      packShowErrors([], "提交打包任务失败：无法连接编辑器服务，请稍后重试");
      packSetStatus("提交打包任务失败：无法连接编辑器服务，请稍后重试", "fail");
      return;
    } finally {
      $("packStart").disabled = false;
    }
    if (!resp.ok) {
      packShowErrors(resp.errors, resp.message || "打包失败");
      packSetStatus(resp.message || "打包失败", "fail");
      return;
    }
    packShowErrors([]);
    packPollJob(resp.job_id);
  }
  async function openPack() {
    packModal.style.display = "flex";
    // 一键打包入口动态插在标题下：index.html 有 <600 行的硬上限，
    // 这块说明不该去挤那个预算
    (function ensureOneClick() {
      const title = packModal.querySelector(".modal-title");
      if (!title || document.getElementById("packOneClick")) return;
      title.insertAdjacentHTML("afterend",
        '<div class="pack-quick">' +
        '<button type="button" class="icon-btn" id="packOneClick">一键打包</button>' +
        '<span class="pack-quick-hint">作品名当游戏名、版本自动 +1、运营号用默认值。下面的字段可以先不管。</span>' +
        '</div>');
      const b = document.getElementById("packOneClick");
      if (b) b.addEventListener("click", packOneClick);
    })();
    packSetStatus("正在读取项目列表……", "running");
    try {
      await packLoadProjects();
    } catch (e) {
      packSetStatus("读取项目列表失败：" + e, "fail");
    }
  }
  function closePack() {
    packModal.style.display = "none";
    clearInterval(packPollTimer);
  }
  $("btnPack").addEventListener("click", openPack);
  $("packClose").addEventListener("click", closePack);
  $("packRefresh").addEventListener("click", async () => {
    packSetStatus("正在刷新项目列表……", "running");
    await packLoadProjects();
  });
  $("packProject").addEventListener("change", () => packLoadProfile($("packProject").value));
  $("packBump").addEventListener("change", packPreviewVersion);
  $("packSave").addEventListener("click", () => packSaveProfile(false));
  $("packStart").addEventListener("click", packStart);
  packModal.addEventListener("click", (e) => { if (e.target === packModal) closePack(); });

  // ---- 新手引导（三步浮层，纯前端，不进存档）----
  const OB_KEY = "gal_onboarding_done";
  const obMask = $("obMask"), obRing = $("obRing"), obCard = $("obCard");
  const obTitle = $("obTitle"), obDesc = $("obDesc"), obStepTag = $("obStepTag");
  const obPrev = $("obPrev"), obNext = $("obNext"), obSkip = $("obSkip");
  let obStep = 0;

  const OB_STEPS = [
    { title: "这是你的创作台",
      desc: "左边是工程文件与章节，中间写剧本，右边实时预览。新建游戏在顶部「文件 → 新建游戏」，场景/角色/素材/设置也在顶部右侧。",
      target: "fpTreeHead" },
    { title: "写第一行",
      desc: "在中间输入剧本。已为你插入一行示例对话「@ 主角 你好。」，改改文字，右侧会实时预览。",
      target: "source", insert: "@ 主角 你好。" },
    { title: "看效果 / 出包",
      desc: "右侧就是游戏画面的实时预览；点顶部「视图 → 运行游戏」或按 Ctrl+R 打开游戏窗口试玩，0 基础也能先看到画面。",
      target: "previewWrap" },
  ];

  // P65：手机上不是三列，前面那套「左边/中间/右边」的说明对不上界面，得换一套。
  const OB_STEPS_MOBILE = [
    { title: "底部五个 tab",
      desc: "剧本：写台词；素材：放图和音乐；外观：调对话框长什么样；预览：直接在手机里试玩；导出：得到一个 html，发给谁都能打开。",
      target: "m-tabbar" },
    { title: "写第一行",
      desc: "每行以 @ 开头。旁白写「@ 放学后的教室只剩两个人。」，角色台词写「@[林晚] 你还不走？」。",
      target: "source", insert: "@ 主角 你好。" },
    { title: "看效果 / 发出去",
      desc: "点底部「预览」试玩；满意了点「导出」，选「导出一个文件」，手机里存成 html，微信/浏览器都能打开。",
      target: "m-tabbar" },
  ];
  const obSteps = () => (
    window.matchMedia && window.matchMedia("(max-width:860px), (max-height:520px), (pointer:coarse) and (hover:none) and (max-width:1400px)").matches
      ? OB_STEPS_MOBILE : OB_STEPS
  );

  function obMarkDone() {
    try { localStorage.setItem(OB_KEY, "1"); localStorage.setItem("gal_welcome_done", "1"); } catch (e) {}
  }
  // T3：首次启动弹一次欢迎卡（沿用本引导 obCard）；「帮助 → 新手引导」可随时重开。

  function obRender() {
    const steps = obSteps();
    const s = steps[obStep];
    obCard.dataset.step = String(obStep + 1);
    obStepTag.textContent = `第 ${obStep + 1} / ${steps.length} 步`;
    obTitle.textContent = s.title;
    obDesc.textContent = s.desc;
    obPrev.style.visibility = obStep === 0 ? "hidden" : "visible";
    obNext.textContent = obStep === steps.length - 1 ? "完成" : "下一步";
    if (s.insert && !source.value.includes(s.insert)) {
      const ins = (source.value && !source.value.endsWith("\n") ? "\n" : "") + s.insert + "\n";
      setSourceValue(source.value + ins, source.value.length + ins.length, source.value.length + ins.length);
      updateLineNumbers();
      scheduleCheck();
    }
    const el = $(s.target);
    if (el) {
      const r = el.getBoundingClientRect();
      const pad = 6;
      obRing.style.display = "block";
      obRing.style.left = (r.left - pad) + "px";
      obRing.style.top = (r.top - pad) + "px";
      obRing.style.width = (r.width + pad * 2) + "px";
      obRing.style.height = (r.height + pad * 2) + "px";
      if (s.target === "source") {
        source.focus();
        source.selectionStart = source.selectionEnd = source.value.length;
      }
    } else {
      obRing.style.display = "none";
    }
  }

  function obStart() {
    obStep = 0;
    obMask.style.display = "block";
    obCard.style.display = "block";
    obRender();
  }
  function obClose(markDone) {
    obMask.style.display = "none";
    obCard.style.display = "none";
    obRing.style.display = "none";
    if (markDone) obMarkDone();
  }

  obSkip.addEventListener("click", () => obClose(true));
  obPrev.addEventListener("click", () => { if (obStep > 0) { obStep--; obRender(); } });
  obNext.addEventListener("click", () => {
    if (obStep < obSteps().length - 1) { obStep++; obRender(); } else { obClose(true); }
  });
  window.addEventListener("resize", () => { if (obCard.style.display !== "none") obRender(); });
  $("btnGuide").addEventListener("click", () => {
    try { localStorage.removeItem(OB_KEY); } catch (e) {}
    obStart();
  });

  // ---- 运行 demo ----
  let runBusy = false;   // 连点保护：一次只拉起一个游戏窗口
  btnRun.addEventListener("click", async () => {
    if (runBusy) return;
    runBusy = true;
    btnRun.disabled = true;
    const text = source.value;
    dockLog("run", "请求运行游戏…");
    try {
      const resp = await fetch("/api/run", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({text, path: (window.__proCurPath && window.__proCurPath()) || undefined}),
      }).then(r => r.json());
      if (resp.ok) {
        dockLog("run", "游戏已启动（独立窗口，游戏输出不进此日志）");
        btnRun.classList.add("started");   // 图标/文字取舍：不覆盖 SVG 图标+文字，只加短暂高亮
        setTimeout(() => { btnRun.classList.remove("started"); }, 2000);
      } else {
        dockLog("run", "运行失败：" + (resp.message || "未知错误"));
        dockShow(true, "run");
        alert("运行失败：" + (resp.message || "未知错误"));
      }
    } catch (e) {
      dockLog("run", "运行请求失败：无法连接编辑器服务");
      dockShow(true, "run");
      alert("运行请求失败：无法连接编辑器服务，请稍后重试");
    } finally {
      runBusy = false;
      btnRun.disabled = !(window.__proCurPath && window.__proCurPath());
    }
  });

  // ---- 加载默认剧本 ----
  async function loadScript() {
    try {
      const resp = await fetch("/api/script", {cache: "no-store"}).then(r => r.json());
      if (resp.text) {
        source.value = resp.text;
        resetHistory();
        filePathEl.textContent = (window.__proLabel && window.__proLabel()) ||
          (resp.path ? resp.path.split(/[\\/]/).pop() : "script.gal");
      }
      updateLineNumbers();
      scheduleCheck();
      updateInspectorFromCursor();
    } catch (e) {
      updateLineNumbers();
    }
  }

  // ---- P17 多文件工程桥：editor_pro.js 通过此对象与编辑器主逻辑协作 ----
  window.__editor = {
    getText: () => source.value,
    setText(t) { source.value = t; resetHistory(); updateLineNumbers(); scheduleCheck(); inspStamp = ""; updateInspectorFromCursor(); },
    gotoLine: jumpToLine,
    getCursorLine: () => source.value.slice(0, source.selectionStart).split("\n").length,
    setFileLabel: (p) => { filePathEl.textContent = p; },
    refresh: scheduleCheck,
    refreshAssets,
    getAssets: () => assets,
    assetURL,
    setPreviewMsg: setPreviewBar,
    toast: toast,          // P44-M1：标签上限等瞬时提示走右下角 toast（不会被异步检查覆盖）
    sourceEl: source,
    lineNumbersEl: lineNumbers,
    cardViewEl: cardView,
    switchToSource: () => switchTab("source"),
    // T5：查找替换的程序化改写（走主脚本撤销栈，undo 可还原）
    setSourceValue(v, a, b) {
      setSourceValue(v, a, b);
      source.dispatchEvent(new Event("input"));   // 同步脏标记/检查，替换后可 Ctrl+Z
    },
    onboardingClose: obClose,
    onCursor: (f) => _cursorFns.push(f),
    onChange: (f) => _changeFns.push(f),
    emitChange: _emitChange,
  };

  // 初始化
  loadLayout();
  (async () => {
    await loadConfig();
    await loadScript();
    refreshAssets();
    // 2026-11-19：不再首次自动弹新手卡。实测它在手机竖屏压住预览框、横屏压住表单，
    // 新手看到的是"满屏都是框"而不是引导。首页已有「三步上手」，
    // 真要看引导走「帮助 → 新手引导」，随时能开。
    // try { if (!localStorage.getItem(OB_KEY) && !localStorage.getItem("gal_welcome_done")) obStart(); } catch (e) {}
  })();
  // E-2：壳层 IIFE（菜单/命令面板）需要的撤销/重做接口
  window.undo = undo;
  window.redo = redo;
})();

