/* P326：手机场景页顶上的「分镜预演条」。
 *
 * 只做一件事：把 #sceneList 已经算出来的场景（名字 / 背景 / 当前项）横过来铺一条，
 * 手指一划就能看整条故事，点一下跳到那一幕。不在场景页时不建 DOM；桌面端不显示。
 * 数据只从现有行读（data-bg / data-i / .sc-name），不另算一遍剧本，避免两份真相。
 */
(function () {
  "use strict";

  var host = null, strip = null, obs = null, painting = 0;

  function mobile() {
    return document.documentElement.classList.contains("m-shell");
  }

  function scenePage() { return document.getElementById("scenePage"); }

  function chip(item, i) {
    var name = ((item.querySelector(".sc-name") || {}).textContent || "").trim();
    var bg = String(item.dataset.bg || "").trim();
    var active = item.classList.contains("active");
    var h = '<button type="button" class="m-sf-chip' + (active ? " on" : "") + '" data-i="' + i + '">';
    if (bg && !/^(无|none|off)$/i.test(bg)) {
      h += '<span class="m-sf-img"><img loading="lazy" alt="" data-bg="' + bg.replace(/"/g, "&quot;") +
        '" src="/api/asset/images/' + encodeURIComponent(bg) + '"></span>';
    } else {
      h += '<span class="m-sf-img m-sf-empty">' + (name.charAt(0) || "·") + '</span>';
    }
    h += '<span class="m-sf-name">' + name.replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    }) + '</span></button>';
    return h;
  }

  function paint() {
    if (!host || !strip || painting) return;
    painting = 1;
    var items = host.querySelectorAll(".scene-item");
    if (!items.length) { strip.innerHTML = ""; painting = 0; return; }
    var h = [];
    for (var i = 0; i < items.length; i++) h.push(chip(items[i], i));
    strip.innerHTML = h.join("");
    // 离线壳里 /api/asset/images 不走 fetch 劫持，直接回 404；有本地素材库就换成 dataURL。
    Array.prototype.forEach.call(strip.querySelectorAll("img[data-bg]"), function (im) {
      var nm = im.getAttribute("data-bg");
      if (!nm || !window.MYONLAssets || !window.MYONLAssets.get) return;
      window.MYONLAssets.get(nm).then(function (v) { if (v && v.dataUrl) im.src = v.dataUrl; }).catch(function () {});
    });
    // 当前幕滚到可见处，别让用户自己找
    var on = strip.querySelector(".m-sf-chip.on");
    if (on && on.scrollIntoView) {
      try { on.scrollIntoView({ block: "nearest", inline: "center" }); } catch (e) { on.scrollIntoView(); }
    }
    painting = 0;
  }

  function ensure() {
    var page = scenePage();
    if (!page || !mobile()) { if (strip) { strip.remove(); strip = null; } return; }
    host = document.getElementById("sceneList");
    if (!host) return;
    if (!strip) {
      strip = document.createElement("div");
      strip.className = "m-sf-strip";
      strip.setAttribute("aria-label", "分镜预演条");
      page.querySelector(".scene-body").insertBefore(strip, host);
      strip.addEventListener("click", function (e) {
        var b = e.target.closest ? e.target.closest(".m-sf-chip") : null;
        if (!b) return;
        var items = host.querySelectorAll(".scene-item");
        var it = items[Number(b.dataset.i)];
        if (it) it.click();
      });
    }
    paint();
    if (obs) obs.disconnect();
    obs = new MutationObserver(function () {
      if (painting) return;
      (window.requestAnimationFrame || setTimeout)(paint, 0);
    });
    obs.observe(host, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "data-bg"] });
  }

  function boot() {
    ensure();
    var mo = new MutationObserver(ensure);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    // 场景页由 editor_scene.js 稍后才建出来（脚本顺序在它前面），这里补一个低频兜底；
    // 只在没有 strip 时做一次，建好后就停。
    var tries = 0;
    var t = setInterval(function () {
      ensure();
      if (strip || ++tries > 20) clearInterval(t);
    }, 250);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
