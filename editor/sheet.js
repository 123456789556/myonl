/* P345：手机底部抽屉支持向下拖动关闭。
   P353：同一套手势接到素材大图抽屉（.m-sheet），不再只认统一 info 弹窗。
   只接管顶部 44px 的透明抓取区；拖过抽屉高度 35%（至少 72px）就关，
   没拖到阈值就弹回原位。点卡片内部不关，点上方空白由遮罩逻辑关闭。
   P346/P353：拖动期间把抽屉抬到合成层，松手 260ms 后撤掉，避免整页重绘。 */
(function () {
  "use strict";
  var drag = null;

  function grabTarget(e) {
    var grip = e.target.closest && e.target.closest(".m-dlg-grip, .m-sheet-grip");
    if (!grip) return null;
    if (grip.classList.contains("m-dlg-grip")) {
      var dlg = grip.closest(".m-dlg-card");
      return dlg ? { card: dlg, grip: grip, kind: "dlg" } : null;
    }
    var sheet = grip.closest(".m-sheet");
    return sheet && sheet.classList.contains("on") ? { card: sheet, grip: grip, kind: "sheet" } : null;
  }

  function down(e) {
    if (drag) return;
    var t = grabTarget(e);
    if (!t || !t.grip.setPointerCapture) return;
    drag = { card: t.card, grip: t.grip, kind: t.kind, id: e.pointerId,
      y: e.clientY, dy: 0, h: t.card.getBoundingClientRect().height };
    t.card.style.transition = "none";
    t.card.style.willChange = "transform";
    try {
      t.grip.setPointerCapture(e.pointerId);
    } catch (err) {
      drag = null;
      t.card.style.transition = "";
      t.card.style.willChange = "";
      return;
    }
    e.preventDefault();
  }

  function move(e) {
    if (!drag || e.pointerId !== drag.id) return;
    drag.dy = Math.max(0, e.clientY - drag.y);
    if (drag.dy > 0) e.preventDefault();
    if (drag.kind === "dlg") {
      drag.card.style.setProperty("--drag-y", drag.dy + "px");
    } else {
      drag.card.style.transform = "translateY(" + drag.dy + "px)";
    }
  }

  function closeSheet(card) {
    card.style.transform = "";
    card.style.transition = "";
    var mask = document.querySelector(".m-sheet-mask");
    if (mask) mask.click();
  }

  function finish(e, cancelled) {
    if (!drag || e.pointerId !== drag.id) return;
    var d = drag; drag = null;
    try { d.grip.releasePointerCapture(e.pointerId); } catch (err) {}
    d.card.style.transition = "";
    setTimeout(function () {
      if (d.card.isConnected && !drag) d.card.style.willChange = "";
    }, 260);
    var over = !cancelled && d.dy >= Math.max(72, Math.round(d.h * 0.35));
    if (over && d.kind === "dlg") {
      var wrap = d.card.closest(".m-dlg");
      if (wrap) wrap.click();
    } else if (over) {
      closeSheet(d.card);
    } else if (d.kind === "dlg") {
      d.card.style.setProperty("--drag-y", "0px");
      setTimeout(function () { if (d.card.isConnected && !drag) d.card.style.removeProperty("--drag-y"); }, 240);
    } else {
      d.card.style.transform = "";
    }
  }

  document.addEventListener("pointerdown", down);
  document.addEventListener("pointermove", move, { passive: false });
  document.addEventListener("pointerup", function (e) { finish(e, false); });
  document.addEventListener("pointercancel", function (e) { finish(e, true); });
})();
