(() => {
  // P352：撤销栈、面包屑、行号从 editor_main.js 拆出。
  // 三者共享「源码文本 → 行号/当前位置」这一层状态，放在同一工厂里，闭包不外泄。
  window.MyonlEditorState = function (ctx) {
    const source = ctx.source;
    const lineNumbers = ctx.lineNumbers;
    const breadcrumbEl = ctx.breadcrumbEl;
    const filePathEl = ctx.filePathEl;
    const emitChange = ctx.emitChange;
    const cursorLineIndex = ctx.cursorLineIndex;
    const markCurrentLine = ctx.markCurrentLine;
    const getLastError = ctx.getLastError;
    const getProjectRoot = ctx.getProjectRoot;
    const escapeText = ctx.utils.escapeText;
    const store = window.MyonlUndoStore ? window.MyonlUndoStore(getProjectRoot, () => { const p = (window.__proCurPath && window.__proCurPath()) || ""; if (p) return p; const abs = window.__myonlUndoPath || ""; const root = getProjectRoot() || ""; return abs && root && abs.indexOf(root) === 0 ? abs.slice(root.length).replace(/^[\\/]+/, "").replace(/\\/g, "/") : (abs || (filePathEl && filePathEl.textContent) || ""); }) : null;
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
    if (_hist.stack.length > _hist.max) { _hist.stack.shift(); } else { _hist.idx++; } store && store.save(_hist.stack, _hist.idx);  // P362：最近 20 帧落盘
  }
  function _histApply(snap) {
    source.value = snap.v;
    source.selectionStart = snap.s;
    source.selectionEnd = snap.e;
    source.dispatchEvent(new Event("input"));   // 派发 input：让 editor_pro.js 同步缓冲/脏标记
    emitChange();
  }
  function undo() {
    clearTimeout(_hist.typingTimer); const top = _hist.stack[_hist.idx];
    if (!top || source.value !== top.v) _histPush();   // 打字中途先把当前压栈
    if (_hist.idx <= 0) return;
    _hist.idx--;
    _histApply(_hist.stack[_hist.idx]);
    store && store.save(_hist.stack, _hist.idx);
  }
  function redo() {
    clearTimeout(_hist.typingTimer); if (_hist.idx >= _hist.stack.length - 1) return;
    _hist.idx++;
    _histApply(_hist.stack[_hist.idx]);
    store && store.save(_hist.stack, _hist.idx);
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
    const old = store && source.value ? store.load() : null;
    const same = old && old.stack.length && old.stack[old.idx].v === source.value;
    _hist.stack = same ? old.stack : [_histSnap()];
    _hist.idx = same ? old.idx : 0;
    clearTimeout(_hist.typingTimer);
  }
  // 打字停顿 400ms 后压一次快照（一段连续输入 = 一个撤销步）
  source.addEventListener("input", () => {
    clearTimeout(_hist.typingTimer);
    _hist.typingTimer = setTimeout(_histPush, 400);
  });
  function flushUndo() { clearTimeout(_hist.typingTimer); _histPush(); store && store.flushNow(_hist.stack, _hist.idx); }
  window.addEventListener("pagehide", flushUndo);
  resetHistory();
  // ---- M1.5：Trae/VSCode 式面包屑（工程 › 文件 › 当前 @label） ----
  function _bcProjectName() {
    try {
      const rootPath = getProjectRoot() || "";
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
    const errLine = getLastError() ? getLastError().line : 0;
    const inc = incSignature(arr);
    if (arr.length === lineNoCount && errLine === lineNoErr && inc === lineNoInc) {
      markCurrentLine(cursorLineIndex());
      updateBreadcrumb();
      return;
    }
    let html = "";
    for (let i = 1; i <= arr.length; i++) {
      let cls = (getLastError() && getLastError().line === i) ? 'ln err' : 'ln';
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
    return {
      setSourceValue: setSourceValue,
      resetHistory: resetHistory,
      undo: undo,
      redo: redo,
      updateLineNumbers: updateLineNumbers,
      updateBreadcrumb: updateBreadcrumb,
    };
  };
})();
