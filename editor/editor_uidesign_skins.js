/* P487 成组 UI 皮肤条：挂在外观页顶上，选一套 → 套用 → 自动重读配置。
 *
 * 单独成文件的理由：editor_uidesign.js 有 1610 行预算（只许降不许涨）。
 * 这里不碰外观页内部状态，只做三件事：等外观页打开、塞一个下拉、POST 后重点一次入口，
 * 让外观页自己去重新读 config，两边不耦合。
 */
(function () {
  "use strict";

  function $(id) { return document.getElementById(id); }

  function barHtml() {
    return '<span style="opacity:.75">皮肤</span>'
      + '<select id="uidSkinSel" style="min-height:32px;border-radius:6px;max-width:320px"></select>'
      + '<button type="button" class="btn" id="uidSkinApply" style="min-height:32px">套用</button>'
      + '<span id="uidSkinMsg" style="opacity:.65"></span>';
  }

  async function fill(bar) {
    const sel = $("uidSkinSel");
    const msg = $("uidSkinMsg");
    try {
      const resp = await fetch("/api/ui-skin");
      const data = await resp.json();
      if (!data || !data.ok || !sel) return;
      const list = data.skins || [];
      sel.innerHTML = '<option value="">（不套用，用当前配置）</option>'
        + list.map(function (s) {
            return '<option value="' + s.name + '">' + s.label + "　" + (s.hint || "") + "</option>";
          }).join("");
      sel.value = data.current || "";
      const hit = list.filter(function (s) { return s.name === (data.current || ""); })[0];
      if (msg) msg.textContent = hit ? "当前：" + hit.label : "";
    } catch (e) {
      if (msg) msg.textContent = "读皮肤清单失败：" + e;
    }
    const btn = bar.querySelector("#uidSkinApply");
    if (btn && !btn.dataset.wired) {
      btn.dataset.wired = "1";
      btn.addEventListener("click", apply);
    }
  }

  async function apply() {
    const sel = $("uidSkinSel");
    const msg = $("uidSkinMsg");
    const name = sel ? sel.value : "";
    if (!name) { if (msg) msg.textContent = "先选一套"; return; }
    if (msg) msg.textContent = "套用中…";
    try {
      const resp = await fetch("/api/ui-skin", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({name: name}),
      });
      const data = await resp.json();
      if (!data || !data.ok) throw new Error((data && data.message) || ("HTTP " + resp.status));
      // 套用完重点一次入口：外观页会重新读 config，预览跟着换，不用玩家自己关开
      const entry = $("btnUIDesign");
      if (entry) entry.click();
    } catch (e) {
      if (msg) msg.textContent = "套用失败：" + e;
    }
  }

  function mount() {
    const hint = $("uidPathHint");
    if (!hint || !hint.parentNode) return;
    if ($("uidSkinBar")) return;
    const bar = document.createElement("div");
    bar.id = "uidSkinBar";
    bar.style.cssText = "display:flex;align-items:center;gap:8px;flex-wrap:wrap;"
      + "margin:0 0 8px;padding:8px 10px;border:1px solid #2a3140;border-radius:8px";
    bar.innerHTML = barHtml();
    hint.parentNode.insertBefore(bar, hint);
    fill(bar);
  }

  // 外观页是异步渲染的（要等 /api/ui-design 回来才铺 DOM），所以盯一下显示状态
  function watch() {
    const modal = $("uiDesignModal");
    if (!modal) { setTimeout(watch, 400); return; }
    const tick = function () {
      if (modal.style.display === "flex") mount();
    };
    tick();
    new MutationObserver(tick).observe(modal, {attributes: true, attributeFilter: ["style"]});
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", watch);
  } else {
    watch();
  }
})();