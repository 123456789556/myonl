/* P76：手机端多层交互。
 *
 * 上一版手机端最别扭的地方不是样式，是「层」：底部五个 tab，点进去却是三种完全不同的东西
 * —— 剧本留在原位、素材从上边滑出一个抽屉、外观和导出直接开一个桌面弹窗。每个 tab 都是
 * 一屏塞满的表单（外观页 10 个分组 tab 横排换行、十几个滑杆一次铺开），没有「列表 → 详情」
 * 这一层，手指找不到落点。
 *
 * 这里补两件事，都只在窄屏生效（<=860 宽 或 <=520 高），桌面端一行不跑：
 *   1. 外观页：10 个分组变成一份列表，一行一件事（名称 + 当前值 + ›），点进二级页再调参数，
 *      返回键回到列表。参数面板是原封不动搬过去的，编辑逻辑不动。
 *   2. 素材页：110px 的缩略图选不准图，点卡片先看大图，再决定「插入到剧本」。
 */
(function () {
  "use strict";

  // 判据必须和 editor_shell.js 的 MOBILE_MQ 一模一样。
  // 两边不一致时会出现"底部五个 tab 已经建好了，但场景表单没建"的缝合状态——
  // 平板横屏 1280×800 就是这么漏出来的（860 判不到，触摸那一条能判到）。
  var mq = window.matchMedia("(max-width: 860px), (max-height: 520px), " +
    "(pointer: coarse) and (hover: none) and (max-width: 1400px)");
  var subEl = null;      // 二级页容器
  var sheetEl = null;    // 素材大图 sheet
  var sheetMask = null;
  var sheetCard = null;
  var guard = false;     // 拦截一次卡片点击，避免「打开 sheet」也触发「插入」

  function narrow() { return mq.matches; }

  /* ============================ 外观：分组列表 ============================ */

  // 每组一句人话：说清"点进去能改什么"。原来这里显示「当前 10」「当前 420」，
  // 那是开发者参数，创作者不知道 10 是什么单位；数字留在二级页的滑杆旁边（README 13.④）。
  var GROUP_HINT = {
    "对话框": "位置 · 大小",
    "名字框": "显示方式",
    "对话框皮肤": "换外观",
    "选项按钮": "按钮样式",
    "快捷栏": "存读档 / 自动",
    "游戏内菜单": "菜单样式",
    "设置页": "音量 / 文字速度",
    "配色": "主色 / 文字色",
    "界面开关": "显示哪些",
    "全局": "字体 / 缩放"
  };

  function refreshSummaries() {
    var list = document.querySelector(".m-grouplist");
    if (!list) return;
    Array.prototype.forEach.call(list.querySelectorAll(".m-group-row"), function (row) {
      var slot = row.querySelector(".m-gr-val");
      if (!slot) return;
      var name = (row.querySelector(".m-gr-name") || {}).textContent || "";
      slot.textContent = GROUP_HINT[name.trim()] || "";
    });
  }

  function buildGroups() {
    if (!narrow()) return;
    var tabs = document.getElementById("uidTabs");
    if (!tabs || tabs.dataset.mBuilt === "1") return;
    if (document.querySelector(".m-grouplist")) { tabs.dataset.mBuilt = "1"; return; }

    var list = document.createElement("div");
    list.className = "m-grouplist";
    Array.prototype.forEach.call(tabs.querySelectorAll(".uid-tab"), function (btn) {
      var name = (btn.textContent || "").trim();
      var panelId = btn.dataset.panel;
      if (!name || !panelId) return;
      var row = document.createElement("button");
      row.type = "button";
      row.className = "m-group-row";
      row.dataset.panel = panelId;
      row.innerHTML =
        '<span class="m-gr-name"></span>' +
        '<span class="m-gr-val"></span>' +
        '<span class="m-gr-arrow">&#8250;</span>';
      row.querySelector(".m-gr-name").textContent = name;
      row.addEventListener("click", function () { openGroup(btn, name, panelId); });
      list.appendChild(row);
    });
    tabs.parentNode.insertBefore(list, tabs.nextSibling);
    tabs.classList.add("m-tabs-hide");
    tabs.dataset.mBuilt = "1";
    refreshSummaries();
  }

  function ensureSub() {
    if (subEl) return subEl;
    subEl = document.createElement("section");    subEl.className = "m-subpage";
    subEl.innerHTML =
      '<div class="m-subhead">' +
        '<button type="button" class="m-back" aria-label="返回">&#8249;</button>' +
        '<span class="m-subtitle"></span><button type="button" class="m-sub-save">保存</button>' +
      '</div>' +
      '<div class="m-subbody"></div>';
    document.body.appendChild(subEl);
    subEl.querySelector(".m-back").addEventListener("click", closeGroup);
    subEl.querySelector(".m-sub-save").addEventListener("click", function () { var b = document.getElementById("uidSave"); if (b) b.click(); });
    return subEl;
  }

  function openGroup(tabBtn, name, panelId) {
    var panel = document.getElementById(panelId);
    if (!panel) return;
    var sub = ensureSub();
    sub.querySelector(".m-subtitle").textContent = name;
    var body = sub.querySelector(".m-subbody");
    // 预览跟着分组一起进去：调参数时看得见效果，才是这个页面存在的理由
    var pv = document.querySelector(".ui-design-preview");
    if (pv) body.appendChild(pv);
    panel.dataset.mHome = "1";
    body.appendChild(panel);
    panel.style.display = "block";
    makeValuesEditable(body);
    makeRowsCollapsible(body);
    buildXYPad(body);
    // 搬完再切分组：引擎的定位/预览都按容器尺寸算，搬动之后算才准
    tabBtn.click();
    sub.classList.add("on");
    document.body.classList.add("m-sub-open");
  }

  // 滑杆旁的数字原来只是显示，手机上想精确到 26 或 185 只能慢慢拖。
  // 点数字本身改成可直接输入：回车/失焦时按 min/max/step 夹一次，再回灌滑杆。
  function makeValuesEditable(body) {
    Array.prototype.forEach.call(body.querySelectorAll("input[type=range]"), function (range) {
      var id = range.id;
      if (!id) return;
      var val = document.getElementById(id + "Val"), pct = range.dataset.display === "percent";
      if (!val || val.dataset.editable === "1") return;
      val.dataset.editable = "1";
      val.setAttribute("contenteditable", "true");
      val.setAttribute("inputmode", "numeric");
      val.setAttribute("role", "spinbutton");
      val.setAttribute("spellcheck", "false");
      val.setAttribute("aria-label", "可直接输入数值");
      val.addEventListener("focus", function () {
        var sel = window.getSelection && window.getSelection();
        if (!sel) return;
        var r = document.createRange();
        r.selectNodeContents(val);
        sel.removeAllRanges();
        sel.addRange(r);
      });
      val.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter") { ev.preventDefault(); val.blur(); }
      });
      val.addEventListener("blur", function () {
        var min = Number(range.min || 0);
        var max = Number(range.max || 100);
        var step = Number(range.step || 1);
        var n = Number(String(val.textContent || "").replace(/[^\d.-]/g, ""));
        if (!isFinite(n)) n = Number(range.value) || min; if (pct) n = n * 255 / 100;
        n = Math.max(min, Math.min(max, n));
        if (step > 0) n = min + Math.round((n - min) / step) * step;
        n = Math.max(min, Math.min(max, n));
        range.value = String(n);
        range.dispatchEvent(new Event("input", {bubbles: true}));
        val.textContent = pct ? Math.round(n * 100 / 255) + "%" : String(n);
      });
    });
  }

  function makeRowsCollapsible(body) {
    var grid = body.querySelector(".m-cap-grid");
    Array.prototype.forEach.call(body.querySelectorAll(".ui-dl.row"), function (row) {
      if (row.dataset.cap === "1") return;
      var range = row.querySelector("input[type=range]");
      if (!range) {
        var plainLabel = row.querySelector("span:first-child");
        if (plainLabel) {
          var plainFull = String(plainLabel.textContent || "").trim();
          var plainShort = plainFull.replace(/[（(].*$/, "").trim() || plainFull;
          plainLabel.textContent = plainShort;
          plainLabel.dataset.full = plainFull;
          plainLabel.dataset.short = plainShort;
        }
        if (row.querySelector("select")) {
          row.classList.add("m-sel");
          var selGrid = body.querySelector(".m-sel-grid");
          if (!selGrid) {
            selGrid = document.createElement("div");
            selGrid.className = "m-sel-grid";
            row.parentNode.insertBefore(selGrid, row);
          }
          selGrid.appendChild(row);
        }
        return;
      }
      if (!grid) {
        grid = document.createElement("div");
        grid.className = "m-cap-grid";
        row.parentNode.insertBefore(grid, row);
      }
      row.dataset.cap = "1";
      row.classList.add("m-cap");
      row.setAttribute("role", "button");
      row.setAttribute("aria-expanded", "false");
      var labelEl = row.querySelector("span:first-child");
      if (labelEl) {
        var full = String(labelEl.textContent || "").trim();
        var short = full.replace(/[（(].*$/, "").trim() || full;
        labelEl.dataset.full = full;
        labelEl.dataset.short = short;
        labelEl.textContent = short;
      }
      var mark = document.createElement("span");
      mark.className = "m-cap-mark";
      mark.textContent = "▾";
      row.appendChild(mark);
      var valEl = row.querySelector(".uid-val");
      if (valEl) valEl.setAttribute("contenteditable", "false");
      row.addEventListener("click", function (ev) {
        if (ev.target.closest("input, select, button")) return;
        if (valEl && ev.target.closest(".uid-val") && row.classList.contains("m-open")) return;
        var wasOpen = row.classList.contains("m-open");
        Array.prototype.forEach.call(body.querySelectorAll(".m-cap.m-open"), function (other) {
          other.classList.remove("m-open");
          other.setAttribute("aria-expanded", "false");
          var lab = other.querySelector("span:first-child");
          if (lab && lab.dataset.short) lab.textContent = lab.dataset.short;
          var ov = other.querySelector(".uid-val");
          if (ov) ov.setAttribute("contenteditable", "false");
        });
        if (!wasOpen) {
          row.classList.add("m-open");
          row.setAttribute("aria-expanded", "true");
          if (labelEl && labelEl.dataset.short) labelEl.textContent = labelEl.dataset.short;
          if (valEl) valEl.setAttribute("contenteditable", "true");
        }
      });
      grid.appendChild(row);
    });
  }

  // 对话框的「横向/纵向偏移」原来两枚胶囊各拖一条滑杆，手机上既不知道正数往哪边，
  // 也没法一眼看出现在偏到哪。改成一个方向盘：拖圆点同时改 X/Y，旁边保留可直填的数字。
  // 只在手机二级页建；桌面仍用原来的两条滑杆。
  function buildXYPad(body) {
    var rx = document.getElementById("uidOffsetX");
    var ry = document.getElementById("uidOffsetY");
    if (!rx || !ry) return;
    var panel = rx.closest(".uid-panel");
    if (!panel) return;
    var rowX = rx.closest(".ui-dl.row"), rowY = ry.closest(".ui-dl.row");
    if (panel.dataset.xyBuilt === "1") {
      if (rowX) rowX.style.setProperty("display", "none", "important");
      if (rowY) rowY.style.setProperty("display", "none", "important");
      if (panel.__xySync) panel.__xySync();
      return;
    }

    if (rowX) rowX.style.setProperty("display", "none", "important");
    if (rowY) rowY.style.setProperty("display", "none", "important");

    var box = document.createElement("div");
    box.className = "m-xy-box";
    box.innerHTML =
      '<div class="m-xy-head"><span>对话框位置</span>' +
        '<button class="m-xy-reset" type="button">归中</button></div>' +
      '<div class="m-xy">' +
        '<div class="m-xy-pad" role="group" tabindex="0" aria-label="拖动圆点调整对话框位置">' +
          '<i class="m-xy-h"></i><i class="m-xy-v"></i><i class="m-xy-dot"></i>' +
        '</div>' +
        '<div class="m-xy-side">' +
          '<div class="m-xy-row"><span>左右</span>' +
            '<input class="m-xy-in" type="text" inputmode="text" aria-label="左右位置" spellcheck="false">' +
            '<em></em></div>' +
          '<div class="m-xy-row"><span>上下</span>' +
            '<input class="m-xy-in" type="text" inputmode="text" aria-label="上下位置" spellcheck="false">' +
            '<em></em></div>' +
        '</div>' +
      '</div>' +
      '<div class="m-xy-hint">拖圆点移动；也可直接改数字</div>';
    var grid = body.querySelector(".m-cap-grid");
    if (grid) grid.parentNode.insertBefore(box, grid);
    else body.insertBefore(box, body.firstChild);

    var pad = box.querySelector(".m-xy-pad");
    var dot = box.querySelector(".m-xy-dot");
    var xIn = box.querySelectorAll(".m-xy-in")[0];
    var yIn = box.querySelectorAll(".m-xy-in")[1];
    var xDir = box.querySelectorAll(".m-xy-row em")[0];
    var yDir = box.querySelectorAll(".m-xy-row em")[1];
    var reset = box.querySelector(".m-xy-reset");
    var lastX = 0, lastY = 0;

    function dirText(v, neg, pos) {
      if (!v) return "居中";
      return v > 0 ? pos + " " + v : neg + " " + (-v);
    }
    function clampTo(range, n) {
      var min = Number(range.min || 0), max = Number(range.max || 0), step = Number(range.step || 1);
      if (!isFinite(n)) n = 0;
      n = Math.max(min, Math.min(max, n));
      if (step > 0) n = min + Math.round((n - min) / step) * step;
      return Math.max(min, Math.min(max, n));
    }
    function sync() {
      var x = Number(rx.value) || 0, y = Number(ry.value) || 0;
      var xMax = Math.abs(Number(rx.max)) || 200, yMax = Math.abs(Number(ry.max)) || 160;
      lastX = x; lastY = y;
      dot.style.left = (50 + (x / xMax) * 40) + "%";
      dot.style.top = (50 + (y / yMax) * 40) + "%";
      xIn.value = String(x); yIn.value = String(y);
      xDir.textContent = dirText(x, "左", "右");
      yDir.textContent = dirText(y, "上", "下");
      reset.disabled = !x && !y;
    }
    function apply(nx, ny) {
      var x = clampTo(rx, nx), y = clampTo(ry, ny);
      rx.value = String(x); ry.value = String(y);
      rx.dispatchEvent(new Event("input", {bubbles: true}));
      ry.dispatchEvent(new Event("input", {bubbles: true}));
      sync();
    }
    function move(ev) {
      var r = pad.getBoundingClientRect();
      var nx = ((ev.clientX - (r.left + r.width / 2)) / (r.width * 0.5)) * 200;
      var ny = ((ev.clientY - (r.top + r.height / 2)) / (r.height * 0.5)) * 160;
      apply(nx, ny);
    }

    var dragging = false;
    pad.addEventListener("pointerdown", function (ev) {
      ev.preventDefault(); dragging = true;
      pad.classList.add("m-xy-drag");
      try { pad.setPointerCapture(ev.pointerId); } catch (e) {}
      move(ev);
    });
    pad.addEventListener("pointermove", function (ev) {
      if (!dragging) return;
      ev.preventDefault(); move(ev);
    });
    function stop() { dragging = false; pad.classList.remove("m-xy-drag"); }
    pad.addEventListener("pointerup", stop);
    pad.addEventListener("pointercancel", stop);
    pad.addEventListener("keydown", function (ev) {
      var d = 2;
      if (ev.key === "ArrowLeft") apply(lastX - d, lastY);
      else if (ev.key === "ArrowRight") apply(lastX + d, lastY);
      else if (ev.key === "ArrowUp") apply(lastX, lastY - d);
      else if (ev.key === "ArrowDown") apply(lastX, lastY + d);
      else return;
      ev.preventDefault();
    });
    xIn.addEventListener("change", function () { apply(Number(xIn.value), lastY); });
    yIn.addEventListener("change", function () { apply(lastX, Number(yIn.value)); });
    xIn.addEventListener("blur", function () { apply(Number(xIn.value), lastY); });
    yIn.addEventListener("blur", function () { apply(lastX, Number(yIn.value)); });
    reset.addEventListener("click", function () { if (!reset.disabled) apply(0, 0); });
    panel.dataset.xyBuilt = "1";
    panel.__xySync = sync;
    sync();
  }

  function closeGroup() {
    if (!subEl) return;
    var panel = subEl.querySelector(".m-subbody .uid-panel");
    var pv = subEl.querySelector(".m-subbody .ui-design-preview");
    var form = document.querySelector(".ui-design-form");
    var db = document.querySelector(".ui-design-body");
    if (pv && db) {
      if (form && form.parentNode === db) db.insertBefore(pv, form.nextSibling);
      else db.appendChild(pv);
    }
    if (panel) {
      if (form) form.appendChild(panel);
      panel.style.display = "none";
      delete panel.dataset.mHome;
      ["uidOffsetX", "uidOffsetY"].forEach(function (id) {
        var r = panel.querySelector("#" + id);
        var row = r && r.closest(".ui-dl.row");
        if (row) row.style.removeProperty("display");
      });
    }
    subEl.classList.remove("on");
    document.body.classList.remove("m-sub-open");
    refreshSummaries();
  }

  /* ============================ 素材：看大图 ============================ */

  function ensureSheet() {
    if (sheetEl) return sheetEl;
    sheetMask = document.createElement("div");
    sheetMask.className = "m-sheet-mask";
    sheetMask.addEventListener("click", closeSheet);
    document.body.appendChild(sheetMask);

    sheetEl = document.createElement("div");
    sheetEl.className = "m-sheet";
    sheetEl.innerHTML =
      '<div class="m-sheet-grip" aria-hidden="true"></div><img alt="">' +
      '<div class="m-sheet-cap"></div>' +
      '<div class="m-sheet-acts">' +
        '<button type="button" class="m-sheet-act m-sheet-insert">插入到剧本</button>' +
        '<button type="button" class="m-sheet-act m-sheet-close">关闭</button>' +
      '</div>';
    document.body.appendChild(sheetEl);
    sheetEl.querySelector(".m-sheet-close").addEventListener("click", closeSheet);
    sheetEl.querySelector(".m-sheet-insert").addEventListener("click", function () {
      if (!sheetCard) return;
      guard = true;
      sheetCard.click();   // 走原来的插入逻辑
      guard = false;
      closeSheet();
    });
    return sheetEl;
  }

  function openSheet(card) {
    var img = card.querySelector("img");
    if (!img) return;
    var sheet = ensureSheet();
    sheet.querySelector("img").src = img.getAttribute("src") || "";
    var cap = card.querySelector(".asset-name") || card.querySelector(".asset-cap") || null;
    var name = (cap && cap.textContent.trim()) || card.getAttribute("title") || img.getAttribute("alt") || "";
    // 卡片名后面挂着桌面专属提示（「拖到代码区生成指令」），手机上没那东西，别端上来
    name = name.replace(/（[^）]*拖到[^）]*）$/, "").replace(/（拖[^）]*）$/, "");
    sheet.querySelector(".m-sheet-cap").textContent = name;
    sheetCard = card;
    sheetMask.classList.add("on");
    sheet.classList.add("on");
  }

  function closeSheet() {
    if (!sheetEl) return;
    sheetEl.classList.remove("on");
    sheetMask.classList.remove("on");
    sheetCard = null;
  }

  // 卡片点击在捕获阶段拦下：手机上先看大图，插入放到 sheet 里的按钮上
  document.addEventListener("click", function (e) {
    if (guard || !narrow()) return;
    var t = e.target;
    var card = t && t.closest ? t.closest(".asset-card") : null;
    if (!card) return;
    e.preventDefault();
    e.stopPropagation();
    openSheet(card);
  }, true);

  /* ======================= 剧本页：逐句 / 源码（P110） =======================
   * 关键判断：手机上「看不见的场景编辑器」= 认知负担的根。
   * 桌面顶栏那个「场景」小字在窄屏是隐藏的，所以手机用户只能面对 @character 文本。
   * 这里在剧本正文上方放一个两格切换：默认「逐句编辑」直接开可视化场景页，
   * 「源码」才是那一坨 @ 指令。不写代码的人永远不会被丢进源码。
   */
  var modeBar = null;

  function buildScriptModes() {
    if (!narrow() || modeBar) return;
    var wrap = document.getElementById("sourceWrap");
    if (!wrap || !wrap.parentNode) return;
    modeBar = document.createElement("div");
    modeBar.className = "m-modebar";
    modeBar.innerHTML =
      '<button type="button" class="m-mode on" data-mode="sent">逐句编辑</button>' +
      '<button type="button" class="m-mode" data-mode="code">源码</button>';
    wrap.parentNode.insertBefore(modeBar, wrap);
    modeBar.addEventListener("click", function (e) {
      var b = e.target.closest ? e.target.closest(".m-mode") : null;
      if (!b) return;
      setScriptMode(b.dataset.mode);
    });
  }

  function sceneOpen() {
    var p = document.getElementById("scenePage");
    return !!(p && p.classList.contains("open"));
  }

  function markMode(m) {
    if (!modeBar) return;
    Array.prototype.forEach.call(modeBar.querySelectorAll(".m-mode"), function (b) {
      b.classList.toggle("on", b.dataset.mode === m);
    });
  }

  function setScriptMode(m) {
    markMode(m);
    if (m === "sent") {
      // P217：只有「真的从源码切过来」才回列表。原来无条件 exitDetail()，
      // 于是任何一次重入（底栏「剧本」tab 的 80ms 兜底会点一下「逐句」按钮）
      // 都把正在读的那一幕踢回场景列表 —— 用户看到的就是「打开作品弹出个陌生界面」。
      if (window.__openSceneEditor && !sceneOpen()) {
        window.__openSceneEditor();
        // 重开时回到用户上次待的那一态：正在读第一幕就还回第一幕，
        // 自己点过「‹ 场景列表」的就留在列表。wantDetail 只由人的动作改。
        if (wantDetail) setTimeout(enterDetail, 0); else exitDetail();
      }
    } else if (sceneOpen()) {
      var c = document.getElementById("sceneClose");
      if (c) c.click();
    }
  }

  /* ==================== 场景页：手机上的「列表 → 单个场景」 ==================== */
  var scnBack = null, scnMore = null, scnPop = null, scnFind = null;
  var autoEnterDone = false;   // P217：本次进作品是否已自动落到第一幕（整页 reload 会重置）
  var wantDetail = false;      // P217：用户此刻想待在「某一幕」还是「场景列表」，只由人的动作改

  function closePop() { if (scnPop) scnPop.classList.remove("on"); }

  function enterDetail() {
    var p = document.getElementById("scenePage");
    if (p) p.classList.add("m-detail");
    if (p) p.classList.remove("m-search-on");
    closePop();
  }

  function exitDetail() {
    var p = document.getElementById("scenePage");
    if (p) p.classList.remove("m-detail");
    closePop();
  }

  function buildSceneMobile() {
    if (!narrow()) return;
    var p = document.getElementById("scenePage");
    if (!p || p.dataset.mBuilt === "1") return;
    var head = p.querySelector(".cp-head");
    if (!head) return;

    // 返回：从「单个场景」退回「场景列表」，只在详情页出现
    scnBack = document.createElement("button"); scnBack.type = "button"; scnBack.className = "cp-btn scn-back";
    scnBack.innerHTML = "场景列表";   // P249：左边已经有那颗「‹」了，这里再带一个箭头就是两个箭头并排
    scnBack.addEventListener("click", function () { wantDetail = false; exitDetail(); });
    head.insertBefore(scnBack, head.firstChild);

    // ⋯：复制/删除/刷新原来挤在顶栏，窄屏上根本点不准，收进一个弹层
    if (!scnPop) {
      scnPop = document.createElement("div");
      scnPop.className = "scn-pop";
      [["sceneAdd", "＋ 新建一幕"], ["sceneSave", "保存这一幕"], ["graphOri", "竖排 / 横排切换"],
       ["sceneCopy", "复制这一幕"], ["sceneRename", "重命名这一幕"], ["sceneDel", "删除这一幕"],
       ["sceneRefresh", "重新读取剧本"], ["mlFind", "查找台词"], ["mlLog", "运行日志"]]
        .forEach(function (it) {
          var b = document.createElement("button");
          b.type = "button";
          b.textContent = it[1];
          b.addEventListener("click", function () {
            closePop();
            if (it[0] === "mlFind") { if (window.MYONLLintUI) MYONLLintUI.open(); return; } if (it[0] === "mlLog") { if (window.MYLog) MYLog.open(); return; }   // P510：手机上第一次能看见「刚才点了什么、引擎干了什么」——桌面早就有
            if (it[0] === "graphOri") {   // 顶栏那枚「竖排 ⇄」已收进这里，点它即可翻
              var ori = document.querySelector("#mGraphBar [data-o]"); if (ori) ori.click(); return;
            }
            var src = document.getElementById(it[0]); if (src) src.click();
          });
          scnPop.appendChild(b);
        });
      p.appendChild(scnPop);
    }
    scnMore = document.createElement("button");
    scnMore.type = "button";
    scnMore.className = "cp-btn scn-more";
    scnMore.textContent = "\u22EF";
    scnMore.addEventListener("click", function (e) {
      e.stopPropagation();
      if (scnPop) scnPop.classList.toggle("on");
    });
    var closeBtn = document.getElementById("sceneClose");
    scnFind = document.createElement("button");
    scnFind.type = "button"; scnFind.className = "cp-btn scn-find";
    scnFind.textContent = "搜索"; scnFind.setAttribute("aria-label", "搜索场景");
    scnFind.addEventListener("click", function () {
      var on = p.classList.toggle("m-search-on");
      if (on) { var s = document.getElementById("sceneSearch"); if (s) setTimeout(function () { s.focus(); }, 40); }
    });
    if (closeBtn) { head.insertBefore(scnMore, closeBtn); head.insertBefore(scnFind, scnMore); }
    else { head.appendChild(scnFind); head.appendChild(scnMore); }
    var KEEP = { sceneClose: 1 };
    Array.prototype.forEach.call(head.querySelectorAll(".cp-btn"), function (b) {
      if (b === scnBack || b === scnMore || b === scnFind) return;
      if (b.id && KEEP[b.id]) return;
      b.classList.add("scn-extra");
    });

    p.dataset.mBuilt = "1";
  }

  // 捕获阶段：不阻断原来的 selectScene（它在 listEl 上冒泡），只管切页
  document.addEventListener("click", function (e) {
    if (!narrow()) return;
    var t = e.target;
    if (t && t.closest && t.closest("#sceneList .scene-item")) {
      wantDetail = true;
      buildSceneMobile();
      setTimeout(enterDetail, 0);
      return;
    }
    closePop();
  }, true);

  // 关掉场景页（✕）就回到「源码」那格的高亮，不能让两格都说自己是当前
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (t && t.closest && t.closest("#sceneClose")) markMode("code");
  });

  /* ==================== 变量与条件（P219） ====================
   * 内核与播放器早就会跑 @set / @if（web/myonl-core.js 的 state.vars + execSet，
   * 导出的成品里真执行），电脑端逐句页也能把这两条指令点出来。唯独手机端一个字都没有：
   * 想加个好感度只能自己手打「@set 好感 +1」，跟「手机是主场」正好反着。
   * 这里补的是**点选**，不是代码框 —— 只做两件事：记一笔数、按数走另一条路。
   * 复杂表达式（@if 里塞好几个条件）仍然留给源码，不在手机上硬造。
   */
  var varSheet = null, varMask = null;

  function sceneNameNow() {
    var b = document.querySelector("#scenePage .sf-scene b");
    return b ? String(b.textContent || "").trim() : "";
  }
  function linesNow() {
    var E = window.__editor;
    return String(E && E.getText ? E.getText() : "").split("\n");
  }
  function collectRe(lines, re) {
    var out = [];
    lines.forEach(function (l) {
      var m = l.trim().match(re);
      if (m && out.indexOf(m[1]) < 0) out.push(m[1]);
    });
    return out;
  }
  // 插入点：本幕 @end 之前（插在 @end 后面这幕就永远走不到）；没有 @end 就插到下一条 @label 之前
  function insertAtOfScene(lines, name) {
    var at = -1, i, j, k;
    for (i = 0; i < lines.length; i++) {
      var m = lines[i].trim().match(/^@label\s+(\S+)/);
      if (m && m[1] === name) { at = i; break; }
    }
    if (at < 0) return -1;
    var end = lines.length;
    for (j = at + 1; j < lines.length; j++) {
      if (/^@label\s/.test(lines[j].trim())) { end = j; break; }
    }
    for (k = end - 1; k > at; k--) {
      if (lines[k].trim() === "@end") return k;
    }
    return end;
  }
  function writeBlock(at, block) {
    var lines = linesNow();
    var out = lines.slice(0, at).concat(block, lines.slice(at));
    var E = window.__editor, text = out.join("\n");
    if (E && E.setSourceValue) E.setSourceValue(text, 0, 0);
    else if (E && E.setText) E.setText(text);
    try { var b = document.getElementById("btnSave"); if (b) b.click(); } catch (e) {}
    try { var r = document.getElementById("sceneRefresh"); if (r) r.click(); } catch (e) {}
  }

  function ensureVarSheet() {
    if (varSheet) return varSheet;
    varMask = document.createElement("div");
    varMask.className = "m-varmask";
    varMask.addEventListener("click", closeVarSheet);
    document.body.appendChild(varMask);

    varSheet = document.createElement("div");
    varSheet.className = "m-varsheet";
    varSheet.innerHTML =
      '<div class="m-var-head"><b>变量与条件</b>' +
        '<button type="button" class="m-var-x">×</button></div>' +
      '<div class="m-var-tip">记一个数，后面就能按它走不同分支。</div>' +
      '<div class="m-var-sec">记一笔数</div>' +
      '<div class="m-var-row">' +
        '<input class="m-var-name" list="mVarNames" placeholder="变量名，如 好感">' +
        '<select class="m-var-op">' +
          '<option value="+=">加</option><option value="-=">减</option><option value="=">设为</option>' +
        '</select>' +
        '<input class="m-var-val" type="number" value="1">' +
      '</div>' +
      '<button type="button" class="m-var-do" data-act="set">写进这幕</button>' +
      '<div class="m-var-sec">按数走另一条路</div>' +
      '<div class="m-var-row">' +
        '<input class="m-var-cname" list="mVarNames" placeholder="变量名">' +
        '<select class="m-var-cmp">' +
          '<option value="&gt;=">到了</option><option value="&gt;">超过</option>' +
          '<option value="&lt;=">不到</option><option value="&lt;">低过</option>' +
          '<option value="=">正好是</option><option value="!=">不是</option>' +
        '</select>' +
        '<input class="m-var-cval" type="number" value="1">' +
      '</div>' +
      '<div class="m-var-row m-var-row-1">' +
        '<span class="m-var-lb">满足就跳到</span><select class="m-var-target"></select>' +
      '</div>' +
      '<button type="button" class="m-var-do" data-act="if">加这条分支</button>' +
      '<div class="m-var-known"></div>' +
      '<datalist id="mVarNames"></datalist>';
    document.body.appendChild(varSheet);
    varSheet.querySelector(".m-var-x").addEventListener("click", closeVarSheet);
    varSheet.querySelector('[data-act="set"]').addEventListener("click", doSet);
    varSheet.querySelector('[data-act="if"]').addEventListener("click", doIf);
    return varSheet;
  }

  function closeVarSheet() {
    if (varSheet) varSheet.classList.remove("on");
    if (varMask) varMask.classList.remove("on");
  }

  function openVarSheet() {
    if (!sceneNameNow()) { toast("先在场景列表里点开一幕"); return; }
    ensureVarSheet();
    var lines = linesNow();
    var names = collectRe(lines, /^@label\s+(\S+)/), vars = collectRe(lines, /^@set\s+(\S+)/);
    var dl = varSheet.querySelector("#mVarNames");
    if (dl) dl.innerHTML = vars.map(function (v) { return '<option value="' + v + '">'; }).join("");
    var sel = varSheet.querySelector(".m-var-target");
    sel.innerHTML = names.map(function (n) { return '<option value="' + n + '">' + n + "</option>"; }).join("");
    var known = varSheet.querySelector(".m-var-known");
    known.textContent = vars.length ? ("已经用过的变量：" + vars.join(" · ")) : "还没有任何变量，第一条随便起个名字就行。";
    varMask.classList.add("on");
    varSheet.classList.add("on");
  }

  function varName(v) { return String(v || "").trim().replace(/[\s/\\]/g, ""); }
  function varNum(v) {
    var n = Number(String(v || "").trim());
    return isNaN(n) ? null : n;
  }

  function doSet() {
    var name = varName(varSheet.querySelector(".m-var-name").value);
    var op = varSheet.querySelector(".m-var-op").value;
    var val = varNum(varSheet.querySelector(".m-var-val").value);
    if (!name) { toast("先写个变量名，比如「好感」"); return; }
    if (val === null) { toast("数值得是数字"); return; }
    var scene = sceneNameNow(), at = insertAtOfScene(linesNow(), scene);
    if (at < 0) { toast("这一幕找不到了，退回列表重进一次"); return; }
    writeBlock(at, ["@set " + name + " " + op + " " + val]);
    closeVarSheet();
    toast("已写进这幕：@set " + name + " " + op + " " + val);
  }

  function doIf() {
    var name = varName(varSheet.querySelector(".m-var-cname").value);
    var cmp = varSheet.querySelector(".m-var-cmp").value.replace(/&gt;/g, ">").replace(/&lt;/g, "<");
    var val = varNum(varSheet.querySelector(".m-var-cval").value);
    var target = varSheet.querySelector(".m-var-target").value;
    if (!name) { toast("先写个变量名"); return; }
    if (val === null) { toast("数值得是数字"); return; }
    if (!target) { toast("还没选跳去哪一幕"); return; }
    var scene = sceneNameNow();
    if (target === scene) { toast("不能跳到自己这一幕，会原地打转"); return; }
    var at = insertAtOfScene(linesNow(), scene);
    if (at < 0) { toast("这一幕找不到了，退回列表重进一次"); return; }
    writeBlock(at, ["@if " + name + " " + cmp + " " + val + ":", "    @jump " + target]);
    closeVarSheet();
    toast("已加分支：" + name + " " + cmp + " " + val + " → " + target);
  }

  // 入口挂在属性面板末尾（这一幕怎么收尾，就在那儿加条件）。
  // 不挂顶栏那颗 ⋯：它只在「场景列表」态可见 —— ui-layout.css:2961
  // `.scene-page.m-detail .scn-more{display:none}` —— 而详情态才是写这一幕的地方，
  // 挂上去等于把它藏起来（这个坑实测踩到过：探针点 ⋯ 直接超时）。
  function hookVarEntry() {
    var form = document.getElementById("sceneForm");
    if (!form || !narrow() || form.querySelector("#mVarEntry")) return;
    var box = document.createElement("div");
    box.id = "mVarEntry";
    box.className = "m-var-entry";
    box.innerHTML = '<span class="m-var-entry-t">变量与条件</span>' +
      '<button type="button" class="m-var-entry-b">加一条</button>';
    box.querySelector(".m-var-entry-b").addEventListener("click", function () { openVarSheet(); });
    form.appendChild(box);
  }

  /* ============================ 启动与重入 ============================ */

  function boot() {
    if (narrow()) {
      buildGroups();
      refreshSummaries();
      buildScriptModes();
      buildSceneMobile();
      hookVarEntry();
      // 属性面板每次换幕、每敲一个字都会整块重画（renderForm），入口得跟着补回去
      var formNode = document.getElementById("sceneForm");
      if (formNode && !formNode.dataset.mVarHook && window.MutationObserver) {
        formNode.dataset.mVarHook = "1";
        new MutationObserver(function () { hookVarEntry(); }).observe(formNode, { childList: true });
      }
      // 按钮默认就高亮「逐句」，但以前只建了按钮、没真的打开场景页，
      // 结果用户看到「逐句编辑」是选中的、界面却还是源码 + 一片空白。
      // 但点「外观」会 80ms 后再 boot 一次，那时 UI 设计区已经开了，
      // 这里再 setScriptMode("sent") 就把场景页重新盖回去，用户点外观画面还是场景表单。
      var otherPageOpen = Array.prototype.some.call(
        document.querySelectorAll(".center-page.open"),
        function (p) { return p.id !== "scenePage"; });
      // 底栏停在「外观」「导出」时不该再把场景页盖回来：导出会先关掉所有 center-page，
      // 80ms 后 boot 跑到这里，那些页还没重新出现，只看 otherPageOpen 拦不住。
      var curTab = document.querySelector(".m-tab.active");
      var onScript = !curTab || curTab.dataset.tab === "script";
      // P217：场景页已经开着就别再 setScriptMode("sent") —— 它里面有一句 exitDetail()，
      // boot 每次重入都会把人从「正在读的那一幕」踢回场景列表。只补高亮即可。
      if (onScript && !otherPageOpen && !document.body.classList.contains("m-home-open")) {
        if (sceneOpen()) markMode("sent"); else setScriptMode("sent");
      }
      // P217：进作品第一眼必须是台词，不是「场景列表」。
      // 原来只有「恰好一幕」才自动进详情，多幕（示范案例就有 start/坦白/岔开 三幕）
      // 停在列表上：顶栏「＋新场景 / 搜索场景名 / 逐句编辑|源码（高级）」，下面三行幕名 + 整屏空白。
      // 用户原话「我打开一个作品，它直接给我弹出一个莫名其妙的界面，那是肯定不可能允许的」。
      // autoEnterDone 只在本模块生命周期内生效（进作品是整页 reload），
      // 所以用户主动点「‹ 场景列表」退回列表后，后续 boot 不会把他再踢回详情。
      // 场景列表是读完剧本后才渲染的，260ms 时可能还是空的 —— 一次不中就再等一会儿，
      // 最多试 12 次（约 2.4s）。只试一次的话，慢一点的机器上永远停在列表。
      var tries = 0;
      (function autoEnter() {
        if (autoEnterDone) return;
        var p = document.getElementById("scenePage");
        if (!p || p.classList.contains("m-detail") || document.body.classList.contains("m-home-open")) return;
        var tab = document.querySelector(".m-tab.active");
        if (tab && tab.dataset.tab !== "script") return;   // 从「预览/导出」进来的，别抢人家的页
        var items = document.querySelectorAll("#sceneList .scene-item");
        if (!items.length) { if (++tries < 12) setTimeout(autoEnter, 200); return; }
        autoEnterDone = true;
        wantDetail = true;
        (Array.prototype.filter.call(items, function (el) { return el.getAttribute("data-say") === "1"; })[0] || items[0]).click();  // 跳过没台词的文件头幕；全空才退回第一张
        enterDetail();
      })();
    } else {
      // 回到桌面宽度：把面板还回去，别留在二级页里
      closeGroup();
      closeSheet();
      exitDetail();
      markMode("code");
    }
  }

  /* ======================= 源码字号（手机上字太小） ======================= */
  // 360 宽、15px 一行只能塞约 20 字，长剧本看着就是一片糊。这里给一个直接能调的：
  // 双击左边的行号栏放大一档（行号栏 user-select:none，不会跟选词打架），⋯ 菜单里也有一项。
  var SRC_PX = [15, 18, 21];
  var SRC_FONT_KEY = "myonl:srcFont";

  function applySrcFont(px) {
    var src = document.getElementById("source");
    if (!src) return;
    src.style.fontSize = px + "px";
    // 行号栏跟着放大，否则 21px 正文旁边还是 11px 的小数字，宽度也不够两位数
    var ln = document.getElementById("lineNumbers");
    if (ln) { ln.style.fontSize = Math.round(px * 0.72) + "px"; ln.style.width = Math.round(px * 2.4) + "px"; }
    Array.prototype.forEach.call(document.querySelectorAll(".hl-layer"), function (h) {
      h.style.fontSize = px + "px";
    });
    try { localStorage.setItem(SRC_FONT_KEY, String(px)); } catch (e) {}
  }

  function bumpSrcFont() {
    var src = document.getElementById("source");
    var cur = parseInt((src && src.style.fontSize) || "15", 10);
    applySrcFont(SRC_PX[(SRC_PX.indexOf(cur) + 1) % SRC_PX.length]);
  }
  window.__bumpSrcFont = bumpSrcFont;

  function bindSrcFont() {
    var ln = document.getElementById("lineNumbers");
    if (ln && !ln.__fontBound) {
      ln.__fontBound = true;
      ln.title = "双击放大源码字号";
      ln.addEventListener("dblclick", bumpSrcFont);
    }
    var saved = 0;
    try { saved = parseInt(localStorage.getItem(SRC_FONT_KEY), 10); } catch (e) {}
    if (SRC_PX.indexOf(saved) >= 0) applySrcFont(saved);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
  setTimeout(bindSrcFont, 900);

  if (mq.addEventListener) mq.addEventListener("change", boot);
  else if (mq.addListener) mq.addListener(boot);

  // 打开 UI 设计后要补建列表；分组面板的数值也会被编辑后变化
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (t && t.closest && t.closest("#btnUIDesign")) setTimeout(boot, 80);
  }, true);
  setInterval(function () {
    if (document.hidden || !narrow() || !document.querySelector(".m-grouplist")) return;
    refreshSummaries();
  }, 800);

  // 空台词卡下的「试一句」：点一下直接把那句话填进那个输入框。
  // 新手对着空框不知道第一句写什么，这就是给他一个起手式的台阶。
  document.addEventListener("click", function (e) {
    var t = e.target && e.target.closest ? e.target.closest(".sf-tip") : null;
    if (!t) return;
    var box = t.closest(".sf-tipbox");
    var ta = box && box.parentNode.querySelector(".sf-text");
    if (!ta) return;
    e.preventDefault();
    ta.value = t.textContent;
    ta.focus();
    ta.dispatchEvent(new Event("input", { bubbles: true }));
  }, true);

  // P197：手机上「检查器 / 时间线」是桌面右栏的分段，点了只切右栏内部区块 ——
  // 手机右栏在抽屉里，主界面看不到任何变化，于是这两个按钮在真机上就是"点了没反应"。
  // 手机上直接收掉：预览有底栏那一格，检查器/时间线留给电脑。
  function dropRightTabs() {
    var t = document.getElementById("rightTabs");
    if (t && narrow()) t.remove();
  }
  dropRightTabs();
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (t && t.closest && t.closest("#btnUIDesign")) setTimeout(function () { boot(); dropRightTabs(); }, 80);
  }, true);

  // P197b：手机端「导出」不该是"打开一整个界面设计弹窗、还要自己滑到底才看见导出"。
  // 点导出就把弹窗收成导出页：只留导出条（.off-export / .uid-web），参数区全部收起；
  // 切回「外观」或关弹窗时再放回来。桌面端不动。原来单独一个 export_sheet.js，
  // 但静态路由是白名单，多一个文件就要多一条路由 + 多一个打包清单项，合进来省两处。
  var attHidden = [];   // [元素, 原 display]
  var txtHidden = [];   // [元素, 原文字]
  function exportModal() { return document.getElementById("uiDesignModal") || document.querySelector(".ui-design-modal"); }
  function hideEl(el) {
    if (!el || !el.style || el.style.display === "none") return;
    attHidden.push([el, el.style.display]);
    el.style.display = "none";
  }
  function focusExport() {
    if (!(navigator.maxTouchPoints > 0 && Math.min(window.innerWidth, window.innerHeight) < 700)) return;
    var m = exportModal();
    if (!m) return;
    restoreExport();
    m.querySelectorAll(".ui-design-form, .m-subbody, .modal-body").forEach(function (f) {
      f.childNodes.forEach(function (c) {
        if (c.nodeType !== 1) return;
        if (c.classList.contains("off-export") || c.classList.contains("uid-web")) return;
        if (!c.textContent.trim() && !c.querySelector("button, input, img")) return;
        hideEl(c);
      });
    });
    m.querySelectorAll(".right-tabs, .uid-tabs, .ui-design-tabs, .uid-nav, .ui-dl").forEach(hideEl);
    m.querySelectorAll(".cp-title, .uid-title, .modal-title").forEach(function (t) {
      if (/导出/.test(t.textContent)) return;
      txtHidden.push([t, t.textContent]);
      t.textContent = "导出";
    });
    var bar = m.querySelector(".off-export, .uid-web");
    if (bar && bar.scrollIntoView) bar.scrollIntoView({ block: "start" });
  }
  function restoreExport() {
    attHidden.forEach(function (h) { if (h[0].style) h[0].style.display = h[1]; });
    txtHidden.forEach(function (h) { h[0].textContent = h[1]; });
    attHidden = [];
    txtHidden = [];
  }
  window.__mExport = { focus: focusExport, restore: restoreExport };
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (t && t.closest && t.closest("#uidClose, .uid-close")) setTimeout(restoreExport, 60);
  }, true);

  window.MYONLMobile = { boot: boot, closeGroup: closeGroup, refresh: refreshSummaries };
})();
