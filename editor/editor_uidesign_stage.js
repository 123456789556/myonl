/* MYONL 外观预览：按项目真实 canvas_size 画，不再把 16:9 塞进竖屏手机框。
   虚拟坐标 = 画布像素，canvas 只在显示层缩放；几何按 720p 基准 × ui_scale。 */
(function () {
  "use strict";
  const S = {cv: null, g: null, img: null, tried: false, cur: null, to: null,
             raf: 0, last: 0, vw: 1280, vh: 720, s: 1, K: 1,
             wrap: null, host: null, fields: [], scene: function () { return "dialog"; }};

  function $(id) { return document.getElementById(id); }
  function num(id, d) {
    const el = $(id);
    if (!el) return d;
    const v = Number(el.value);
    return Number.isFinite(v) ? v : d;
  }
  function str(id) { const el = $(id); return el ? String(el.value || "").trim() : ""; }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function hex(v) { return /^#[0-9a-fA-F]{6}$/.test(v) ? v : ""; }

  function canvasSize() {
    const raw = ($("uidCanvas") && $("uidCanvas").value) || "1280x720";
    const p = String(raw).split("x");
    return [parseInt(p[0], 10) || 1280, parseInt(p[1], 10) || 720];
  }

  function backW() { return S.vw >= S.vh ? 720 : 600; }

  function fit() {
    const [vw, vh] = canvasSize();
    S.vw = vw; S.vh = vh; S.s = clamp(vh / 720, 0.5, 4);
    if (!S.cv) return;
    const bw = backW();
    S.cv.width = bw;
    S.cv.height = Math.round(bw * vh / vw);
    S.K = bw / vw;
    S.g = S.cv.getContext("2d");
    S.g.setTransform(S.K, 0, 0, S.K, 0, 0);
    if (S.wrap) {
      S.wrap.style.setProperty("--uid-ar", vw + " / " + vh);
      S.wrap.classList.toggle("uid-stage-landscape", vw > vh);
      S.wrap.classList.toggle("uid-stage-portrait", vh >= vw);
      const tip = S.wrap.querySelector(".uid-preview-stage-tip");
      if (tip) tip.textContent = "画面预览 " + vw + "×" + vh +
        (vw * 9 === vh * 16 ? " · 16:9" : vh * 9 === vw * 16 ? " · 9:16" : "");
    }
    if (S.host) S.host.classList.toggle("uid-preview-landscape", vw > vh);
    document.body.classList.toggle("uid-canvas-landscape", vw > vh);
  }

  function geom() {
    const vw = S.vw, vh = S.vh, s = S.s;
    const dlgH = clamp(num("uidHeight", 180) * s, 100, vh * 0.9);
    const pwRaw = num("uidPanelWidth", 0);
    const pw = pwRaw > 0 ? clamp(pwRaw * s, 0, vw) : vw - 36 * s;
    const px = 18 * s + num("uidOffsetX", 0) * s;
    const py = vh - dlgH + num("uidOffsetY", 0) * s;
    const rawW = pwRaw > 0 ? (pwRaw * s) : vw - 36 * s;
    const bw = clamp(num("uidChoiceW", 420) * s, rawW * 0.35, vw * 0.94);
    const bh = clamp(num("uidChoiceH", 52) * s, 20, vh * 0.35);
    const cgap = clamp(num("uidChoiceGap", 40) * s, 0, vh * 0.3);
    const qbW = clamp(num("uidQbW", 64) * s, 10, vw * 0.3);
    const qbH = clamp(num("uidQbH", 26) * s, 6, vh * 0.3);
    const qbGap = clamp(num("uidQbGap", 8) * s, 0, vw * 0.1);
    const qbMx = clamp(num("uidQbMx", 24) * s, 0, vw);
    const qbMy = clamp(num("uidQbMy", 10) * s, 0, vh);
    const qbTotal = 6 * (qbW + qbGap) - qbGap;
    const align = str("uidQbAlign") || "right";
    const pos = str("uidQbPos") || "bottom";
    return {
      px: px, py: py, pw: pw, ph: dlgH - 8 * s,
      bw: bw, bh: bh, cgap: cgap,
      by: py - cgap - bh * 2,
      qbW: qbW, qbH: qbH, qbGap: qbGap,
      qbX: align === "left" ? qbMx : align === "center"
        ? (vw - qbTotal) / 2 : vw - qbTotal - qbMx,
      qbY: pos === "above_dialog" ? py - qbH - qbMy : vh - qbH - qbMy,
      panelR: num("uidRadius", 10) * s,
      panelA: num("uidPanelAlpha", 255) / 255,
      qbR: num("uidQbRadius", 15) * s,
      qbA: num("uidQbAlpha", 185) / 255,
      fs: 24 * s,
    };
  }

  function cover(g, img, W, H) {
    const ir = img.width / img.height, cr = W / H;
    let w = W, h = H, x = 0, y = 0;
    if (ir > cr) { w = H * ir; x = (W - w) / 2; } else { h = W / ir; y = (H - h) / 2; }
    g.drawImage(img, x, y, w, h);
  }

  function round(g, x, y, w, h, r) {
    const rr = Math.max(0, Math.min(r, w / 2, h / 2));
    g.beginPath();
    g.moveTo(x + rr, y);
    g.arcTo(x + w, y, x + w, y + h, rr);
    g.arcTo(x + w, y + h, x, y + h, rr);
    g.arcTo(x, y + h, x, y, rr);
    g.arcTo(x, y, x + w, y, rr);
    g.closePath();
  }

  function draw() {
    if (!S.g || !S.cur) return;
    const g = S.g, W = S.vw, H = S.vh, v = S.cur, sc = S.s;
    const c = window.UIDCopy ? UIDCopy.get() : {speaker: "旁白", text: "台词会显示在这里。", opts: []};
    g.clearRect(0, 0, W, H);
    const base = g.createRadialGradient(W / 2, H * 0.35, 10, W / 2, H * 0.5, H);
    base.addColorStop(0, "#232a44");
    base.addColorStop(1, "#0b0d12");
    g.fillStyle = base;
    g.fillRect(0, 0, W, H);
    if (S.img) cover(g, S.img, W, H);
    const vig = g.createLinearGradient(0, H * 0.55, 0, H);
    vig.addColorStop(0, "rgba(6,8,12,0)");
    vig.addColorStop(1, "rgba(6,8,12,.72)");
    g.fillStyle = vig;
    g.fillRect(0, 0, W, H);
    g.fillStyle = "rgba(18,22,32," + v.panelA.toFixed(2) + ")";
    round(g, v.px, v.py, v.pw, v.ph, v.panelR);
    g.fill();
    g.strokeStyle = "rgba(255,255,255,.10)";
    g.lineWidth = 1;
    g.stroke();
    const chipH = 26 * sc;
    g.font = "500 " + Math.round(11 * sc) + "px system-ui, sans-serif";
    const chipW = Math.max(74 * sc, g.measureText(c.speaker).width + 26 * sc);
    g.fillStyle = "rgba(14,99,156,.85)";
    round(g, v.px + 14 * sc, v.py - chipH + 6 * sc, chipW, chipH, 8 * sc);
    g.fill();
    g.fillStyle = "#fff";
    g.textAlign = "left";
    g.textBaseline = "middle";
    g.fillText(c.speaker, v.px + 26 * sc, v.py - chipH + 6 * sc + chipH / 2);
    g.font = "400 " + Math.round(num("uidFontBody", 28) * sc) + "px system-ui, sans-serif";
    g.fillStyle = "rgba(236,240,250,.92)";
    g.fillText(UIDCopy.cut(g, c.text, v.pw - 28 * sc), v.px + 14 * sc, v.py + v.ph * 0.46);
    // 选项：贴着对话框顶往上排，只画当前剧本真有的选项
    const opts = c.opts || [], hasOpts = opts.length > 0;
    const bx = (W - v.bw) / 2;
    const chBg = hex(str("uidChoiceBg")), chFg = hex(str("uidChoiceFg")) || "#f4f6ff";
    for (let i = 0; i < opts.length && i < 2; i++) {
      const y = v.by + i * v.bh;
      if (chBg) g.fillStyle = chBg;
      else {
        const grd = g.createLinearGradient(0, y, 0, y + v.bh);
        grd.addColorStop(0, i === 0 ? "rgba(40,60,92,.94)" : "rgba(32,38,54,.94)");
        grd.addColorStop(1, "rgba(20,24,36,.96)");
        g.fillStyle = grd;
      }
      round(g, bx, y, v.bw, v.bh - 6 * sc, num("uidChoiceRadius", 8) * sc);
      g.fill();
      g.strokeStyle = "rgba(255,255,255,.16)";
      g.lineWidth = 1;
      g.stroke();
      g.fillStyle = "#0e639c";
      g.fillRect(bx + 6 * sc, y + 10 * sc, 4 * sc, v.bh - 26 * sc);
      g.fillStyle = chFg;
      g.font = "500 " + Math.max(9, Math.round(v.fs * 0.92)) + "px system-ui, sans-serif";
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillText(UIDCopy.cut(g, opts[i], v.bw - 24 * sc), bx + v.bw / 2, y + (v.bh - 6 * sc) / 2);
    }

    // 快捷栏：6 枚，按 position / align 真排，不再固定右下
    const qr = Math.max(0, Math.min(v.qbR, v.qbH / 2));
    for (let i = 0; i < 6; i++) {
      const qx = v.qbX + i * (v.qbW + v.qbGap);
      g.fillStyle = "rgba(28,34,48," + v.qbA.toFixed(2) + ")";
      round(g, qx, v.qbY, v.qbW, v.qbH, qr);
      g.fill();
      g.fillStyle = "rgba(226,232,245,.55)";
      g.fillRect(qx + v.qbW / 2 - 7 * sc, v.qbY + v.qbH / 2 - 2 * sc, 14 * sc, 4 * sc);
    }

    for (let i = 0; i < 2; i++) {
      const cx = W - 22 * sc - i * 30 * sc;
      g.fillStyle = "rgba(20,24,36,.82)";
      g.beginPath();
      g.arc(cx, 22 * sc, 11 * sc, 0, Math.PI * 2);
      g.fill();
      g.fillStyle = "rgba(236,240,250,.78)";
      if (i === 0) {
        g.fillRect(cx - 5 * sc, 19 * sc, 10 * sc, 1.6 * sc);
        g.fillRect(cx - 5 * sc, 22 * sc, 10 * sc, 1.6 * sc);
        g.fillRect(cx - 5 * sc, 25 * sc, 10 * sc, 1.6 * sc);
      } else {
        g.beginPath();
        g.arc(cx, 22 * sc, 4 * sc, 0, Math.PI * 2);
        g.fill();
      }
    }

    const hot = S.scene() === "choices" ? "choice"
      : S.scene() === "dialog" ? "dialog" : S.scene() === "quickbar" ? "qb" : "";
    g.lineWidth = 1.4 * sc;
    g.strokeStyle = "rgba(14,99,156,.95)";
    if (hot === "choice" && hasOpts) {
      round(g, bx - 6 * sc, v.by - 6 * sc, v.bw + 12 * sc, v.bh * 2 + 12 * sc, 6 * sc);
      g.stroke();
    } else if (hot === "dialog") {
      round(g, v.px - 4 * sc, v.py - 4 * sc, v.pw + 8 * sc, v.ph + 8 * sc, v.panelR + 3 * sc);
      g.stroke();
    } else if (hot === "qb") {
      round(g, v.qbX - 6 * sc, v.qbY - 6 * sc,
        v.qbW * 6 + v.qbGap * 5 + 12 * sc, v.qbH + 12 * sc, v.qbH / 2 + 4 * sc);
      g.stroke();
    }
  }

  function caption() {
    const el = $("uidPreviewCaption");
    if (!el || !window.UIDCopy) return;
    const c = UIDCopy.get(), op = el.querySelector(".opts"), opts = c.opts || [];
    el.querySelector("b").textContent = c.speaker || "旁白";
    el.querySelector("span").textContent = c.text || "";
    op.textContent = opts.length ? "选项：" + opts.join(" / ") : "";
    op.style.display = opts.length ? "" : "none";
    const qb = el.querySelector(".qb");
    if (qb) {
      const on = S.scene() === "quickbar";
      qb.textContent = on ? "快捷栏：存档 / 读档 / 记录 / 自动 / 跳过 / 设置" : "";
      qb.style.display = on ? "" : "none";
    }
  }

  function aim() {
    caption();
    S.to = geom();
    if (!S.cur) { S.cur = Object.assign({}, S.to); draw(); return; }
    if (!S.raf) { S.last = performance.now(); S.raf = requestAnimationFrame(tick); }
  }

  function tick(t) {
    const step = Math.min(64, Math.max(1, t - S.last)) / 170;
    S.last = t;
    let done = true;
    Object.keys(S.to).forEach(function (k) {
      const target = S.to[k], cur = S.cur[k], d = target - cur;
      if (Math.abs(d) > 0.4) { S.cur[k] = cur + d * Math.min(1, step * 3); done = false; }
      else S.cur[k] = target;
    });
    draw();
    S.raf = done ? 0 : requestAnimationFrame(tick);
  }
  function loadBg(wait) {
    if (S.tried) return;
    S.tried = true;
    Promise.resolve(wait).then(function () {
      return fetch("/api/assets");
    }).then(function (r) { return r.json(); }).then(function (r) {
      const list = ((r || {}).assets || {}).images || [],
        want = window.UIDCopy ? UIDCopy.get().bg : "";
      const pick = list.indexOf(want) >= 0 ? want
        : list.filter(function (n) { return /^bg/i.test(n); })[0] || list[0];
      if (!pick) return;
      const im = new Image();
      im.onload = function () { S.img = im; draw(); };
      im.src = "/api/asset/images/" + encodeURIComponent(pick);
    }).catch(function () {});
  }

  function init(fields, getScene) {
    const host = document.querySelector(".ui-design-preview");
    if (!host || S.cv) return;
    host.insertAdjacentHTML("beforeend",
      '<div class="uid-preview-stage"><div class="uid-preview-stage-tip">画面预览</div>' +
      '<canvas id="uidStageCanvas"></canvas>' +
      '<div class="uid-preview-caption" id="uidPreviewCaption"><div class="uid-cap-main">' +
      '<b></b><span></span></div><div class="opts"></div><div class="qb"></div></div></div>');
    S.cv = $("uidStageCanvas");
    if (!S.cv) return;
    S.wrap = S.cv.parentElement;
    S.host = host;
    S.fields = fields || [];
    S.scene = getScene || S.scene;
    S.wrap.addEventListener("click", function (ev) {
      if (S.wrap.classList.contains("big")) {
        if (ev.target !== S.wrap) return;
        S.wrap.classList.remove("big");
        S.host.appendChild(S.wrap);
        return;
      }
      if (ev.target !== S.wrap && ev.target.tagName !== "CANVAS") return;
      ev.stopPropagation();
      S.wrap.classList.add("big");
      document.body.appendChild(S.wrap);
    });
    document.querySelectorAll(".uid-tab").forEach(function (t) {
      t.addEventListener("click", function () { setTimeout(caption, 0); });
    });
    S.fields.forEach(function (f) {
      const el = $(f.id);
      if (el) el.addEventListener("input", aim);
    });
    const cvSel = $("uidCanvas");
    if (cvSel) cvSel.addEventListener("change", function () { fit(); S.cur = null; aim(); });
    fit();
    caption();
    if (window.UIDCopy) UIDCopy.load().then(function () { loadBg(); draw(); caption(); }); else loadBg();
    aim();
  }

  window.UIDStage = {init: init, aim: aim, fit: fit};
})();
