/* P345：手机素材详情底部抽屉支持向下拖动关闭。
   只接管抽屉顶部 44px 的透明抓取区；拖过卡片高度 35%（至少 72px）就关，
   没拖到阈值就弹回原位。点卡片内部不关，点上方空白由弹窗原有的遮罩逻辑关闭。
   P346：拖动期间把卡片抬到合成层，松手 260ms 后撤掉，避免整页重绘。 */
(function () {
  "use strict";
  var drag = null;

  function down(e) {
    var grip = e.target.closest && e.target.closest(".m-dlg-grip");
    if (!grip || !grip.setPointerCapture || drag) return;
    var card = grip.closest(".m-dlg-card");
    if (!card) return;
    drag = { card: card, grip: grip, id: e.pointerId, y: e.clientY, dy: 0,
      h: card.getBoundingClientRect().height };
    card.style.transition = "none";
    card.style.willChange = "transform";
    try {
      grip.setPointerCapture(e.pointerId);
    } catch (err) {
      drag = null;
      card.style.transition = "";
      card.style.willChange = "";
      return;
    }
    e.preventDefault();
  }

  function move(e) {
    if (!drag || e.pointerId !== drag.id) return;
    drag.dy = Math.max(0, e.clientY - drag.y);
    if (drag.dy > 0) e.preventDefault();
    drag.card.style.setProperty("--drag-y", drag.dy + "px");
  }

  function finish(e, cancelled) {
    if (!drag || e.pointerId !== drag.id) return;
    var d = drag; drag = null;
    try { d.grip.releasePointerCapture(e.pointerId); } catch (err) {}
    d.card.style.transition = "";
    setTimeout(function () {
      if (d.card.isConnected && !drag) d.card.style.willChange = "";
    }, 260);
    if (!cancelled && d.dy >= Math.max(72, Math.round(d.h * 0.35))) {
      var wrap = d.card.closest(".m-dlg");
      if (wrap) wrap.click();
    } else {
      d.card.style.setProperty("--drag-y", "0px");
      setTimeout(function () { if (d.card.isConnected && !drag) d.card.style.removeProperty("--drag-y"); }, 240);
    }
  }

  document.addEventListener("pointerdown", down);
  document.addEventListener("pointermove", move, { passive: false });
  document.addEventListener("pointerup", function (e) { finish(e, false); });
  document.addEventListener("pointercancel", function (e) { finish(e, true); });
})();
