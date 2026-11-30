/* P376：手机素材页只留「导入」一个主动作，其余收进一张带字的动作表。
 * 原来素材页头排了 8 个 24px 图标（导入/拍照/网址/刷新/封面×3/折叠），
 * 390 宽下互相只隔 4px，44px 命中区直接叠在一起；图标也没有文字，点错率高。
 * 桌面端一个字不动：这里只挂 html.m-shell 下才显示的快捷条，旧按钮由 CSS 隐藏。
 */
(function () {
  "use strict";

  var panel = null, mask = null;

  function byId(id) { return document.getElementById(id); }

  function closeMenu() {
    if (!panel) return;
    panel.classList.remove("on");
    mask.classList.remove("on");
  }

  function row(forId, label, sub) {
    return '<button type="button" class="m-act-row" data-for="' + forId + '">' +
      '<span class="m-act-b"><b>' + label + '</b><span>' + sub + '</span></span>' +
      '<em>›</em></button>';
  }

  function buildMenu() {
    mask = document.createElement("div");
    mask.className = "m-act-mask";
    mask.addEventListener("click", closeMenu);
    document.body.appendChild(mask);

    panel = document.createElement("div");
    panel.className = "m-act-panel";
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-modal", "true");
    panel.setAttribute("aria-label", "素材操作");
    panel.innerHTML =
      '<div class="m-act-title">素材操作</div>' +
      '<div class="m-act-group">添加素材</div>' +
      row("assetCamBtn", "拍照当素材", "用相机拍一张，直接入库") +
      row("assetUrlBtn", "从网址导入", "贴图片或音频直链") +
      '<div class="m-act-group">作品封面</div>' +
      row("assetCoverBtn", "从相册选封面", "选一张图当作品封面") +
      row("assetCoverVideoBtn", "从视频取一帧", "取视频 1/5 处画面") +
      row("assetCoverAutoBtn", "恢复自动封面", "优先用背景图") +
      '<div class="m-act-group">列表</div>' +
      row("assetRefresh", "刷新素材列表", "从磁盘重新读一遍");
    panel.addEventListener("click", function (e) {
      var b = e.target.closest ? e.target.closest(".m-act-row") : null;
      if (!b) return;
      var target = byId(b.dataset.for);
      closeMenu();
      setTimeout(function () { if (target) target.click(); }, 0);
    });
    document.body.appendChild(panel);
  }

  function openMenu() {
    if (!panel) buildMenu();
    var auto = byId("assetCoverAutoBtn");
    var autoRow = panel.querySelector('[data-for="assetCoverAutoBtn"]');
    if (autoRow) autoRow.style.display = (auto && getComputedStyle(auto).display !== "none") ? "" : "none";
    mask.classList.add("on");
    panel.classList.add("on");
  }

  function install() {
    var head = document.querySelector("#assetPane .asset-head");
    if (!head || byId("mAssetQuickImport")) return;
    var wrap = document.createElement("div");
    wrap.className = "m-asset-quick";

    var imp = document.createElement("button");
    imp.type = "button";
    imp.id = "mAssetQuickImport";
    imp.className = "m-asset-import";
    imp.textContent = "＋ 导入";
    imp.addEventListener("click", function () {
      var t = byId("assetImportBtn");
      if (t) t.click();
    });

    var more = document.createElement("button");
    more.type = "button";
    more.id = "mAssetQuickMore";
    more.className = "m-asset-more";
    more.textContent = "⋯";
    more.setAttribute("aria-label", "更多素材操作");
    more.addEventListener("click", openMenu);

    wrap.appendChild(imp);
    wrap.appendChild(more);
    head.appendChild(wrap);
  }

  function hookBack() {
    if (window.__MYONLAssetsMobileBack) return;
    var prev = window.myonlBack;
    if (typeof prev !== "function") return;
    window.myonlBack = function () {
      if (panel && panel.classList.contains("on")) { closeMenu(); return true; }
      return prev.apply(this, arguments);
    };
    window.__MYONLAssetsMobileBack = true;
  }

  function syncStatusLine() {
    var tab = document.querySelector(".m-tab.active");
    var line = byId("sbLine");
    if (!tab || !line) return;
    line.style.display = tab.dataset.tab === "script" ? "" : "none";
  }

  function boot() { install(); hookBack(); syncStatusLine(); setTimeout(syncStatusLine, 120); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeMenu();
  });
  document.addEventListener("click", function (e) {
    if (e.target.closest && e.target.closest(".m-tab")) setTimeout(syncStatusLine, 0);
  });
  window.addEventListener("resize", syncStatusLine);
  window.__MYONLAssetsMobile = { open: openMenu, close: closeMenu };
})();
