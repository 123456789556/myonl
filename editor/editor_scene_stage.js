/* 场景视图·舞台预览段（P285 从 editor_scene.js 拆出，那里顶到 1282 行上限）：
   背景图 / 视频 / 角色贴片渲染，贴片拖动定位、双击复位。P503 起贴片直接画真立绘。
   契约：renderStage() 由 editor_scene.js 表单重画与下拉变更时调用；宿主闭包
   （模型 / 表单 / 正文 / 提示 / 编辑器句柄）经 window.__sceneHost 注入，模型是活值走 getter。 */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var host = window.__sceneHost || {};
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]; }); }
  var dragState = null;
  var realPreviewUrl = "";

  // ---------- 舞台预览：背景 + 可拖动角色 ----------
  function chipPercent(c) {
    var left, bottom = 6;
    if (c.x !== null && c.y !== null) {
      left = 50 + (c.x / 1280) * 100;
      bottom = 6 - (c.y / 720) * 100;
    } else if (c.pos === "左") { left = 22; }
    else if (c.pos === "右") { left = 78; }
    else { left = 50; }
    return { left: left, bottom: bottom };
  }
  function placeChip(chip, c) {
    var p = chipPercent(c);
    chip.style.left = p.left + "%";
    chip.style.bottom = p.bottom + "%";
  }
  function renderStage() {
    var model = host.getModel ? host.getModel() : null;
    var formEl = host.getForm ? host.getForm() : null;
    var E = host.getEditor ? host.getEditor() : {};
    var stage = $("sfStage");
    if (!stage || !model) return;
    var bgName = $("sfBg") && $("sfBg").value ? $("sfBg").value : (model.bg ? model.bg.name : "");
    var inherited = false;
    if (!bgName) {
      var allLines = host.getText().split("\n");
      for (var li = model.start - 1; li >= 0; li--) {
        var mm = allLines[li].match(/^@bg\s+(\S+)/);
        if (mm) { bgName = mm[1]; inherited = true; break; }
      }
    }
    var url = "";
    try { if (bgName && E.assetURL) url = E.assetURL("images", bgName); } catch (e) {}
    // P175：背景名有、素材却不存在时，以前照样说"选背景后显示预览"，
    // 等于告诉人"你还没选"。这种必须说清缺的是哪张，否则只会反复点下拉框。
    stage.innerHTML = url
      ? '<img class="sf-stage-bg" src="' + esc(url) + '" alt="" onerror="this.remove()">' +
        (inherited ? '<div class="sf-stage-inherit">背景：' + esc(bgName) + "</div>" : "")
      : (bgName
        ? '<div class="sf-stage-empty sf-stage-missing">' +
          '<b>背景「' + esc(bgName) + '」找不到文件</b>' +
          '<span>名字对不上，或者这张图还没导入素材库</span></div>'
        : '<div class="sf-stage-empty">还没选背景</div>');
    var realBtn = document.createElement("button");
    realBtn.type = "button"; realBtn.className = "sf-real-btn";
    realBtn.textContent = realPreviewUrl ? "还原" : "真实渲染";
    realBtn.title = "用引擎真实渲染这一帧当底图（不是 HTML 模拟）";
    realBtn.addEventListener("click", function () {
      if (realPreviewUrl) { realPreviewUrl = ""; var o = document.getElementById("sfRealShot"); if (o) o.remove(); renderStage(); return; }
      var path = "";
      try { path = E.getCurPath ? (E.getCurPath() || "") : ""; } catch (e) {}
      realBtn.textContent = "渲染中…"; realBtn.disabled = true;
      fetch("/api/preview", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: host.getText(), path: path, frames: 10 }) })
        .then(function (r) { if (!r.ok) throw new Error("预览失败 " + r.status); return r.blob(); })
        .then(function (b) {
          realPreviewUrl = URL.createObjectURL(b);
          var old = document.getElementById("sfRealShot"); if (old) old.remove();
          var shot = document.createElement("img");
          shot.id = "sfRealShot"; shot.className = "sf-real-shot";
          shot.src = realPreviewUrl; shot.alt = "引擎真实渲染预览";
          var st = document.getElementById("sfStage");
          if (st) st.appendChild(shot);
          realBtn.textContent = "还原"; realBtn.disabled = false;
        })
        .catch(function (e) { realBtn.textContent = "真实渲染失败"; realBtn.disabled = false; host.toast("真实预览失败：" + e, true); });
    });
    stage.appendChild(realBtn);
    var videoName = $("sfVideo") && $("sfVideo").value ? $("sfVideo").value : (model.video ? model.video.name : "");
    if (videoName) {
      var vwrap = document.createElement("div");
      vwrap.className = "sf-stage-video";
      var vbtn = document.createElement("button");
      vbtn.type = "button";
      vbtn.className = "sf-video-play";
      vbtn.textContent = "▶ 播放视频：" + videoName;
      vbtn.title = "这是视频场景（可以没有台词）；点一下才加载播放，避免打开就卡";
      vbtn.addEventListener("click", function () {
        var vurl = "";
        try { if (E.assetURL) vurl = E.assetURL("videos", videoName); } catch (e) {}
        vwrap.innerHTML = '<video class="sf-stage-video-el" src="' + esc(vurl) + '" controls muted loop playsinline></video>';
        var vel = vwrap.querySelector("video");
        if (vel) { var pr = vel.play(); if (pr && pr.catch) pr.catch(function () {}); }
      });
      vwrap.appendChild(vbtn);
      stage.appendChild(vwrap);
    }
    model.chars.forEach(function (c, i) {
      if (c.del || !c.name) return;
      var chip = document.createElement("div");
      chip.className = "sf-sprite";
      chip.setAttribute("data-i", i);
      chip.style.zIndex = String(10 + (c.z || 0));   // 舞台上的前后关系跟 z 一致
      chip.title = "拖动定位；双击复位";
      chip.innerHTML = '<img class="sf-sprite-pic" alt="">' + '<b>' + esc(c.name) + '</b>' + (c.expr ? '<span>' + esc(c.expr) + '</span>' : "");
      // P503：贴片直接显示真立绘（名字_表情 → 名字_默认 两级降级），认不出的才退回名字方块
      var pic = chip.querySelector("img"), tries = c.expr ? [c.name + "_" + c.expr, c.name + "_默认"] : [c.name + "_默认", c.name];
      if (pic && E.assetURL) { var pi = 0; pic.src = E.assetURL("images", tries[0]); chip.classList.add("has-img"); pic.style.height = Math.max(40, Math.round(stage.clientHeight * 0.58)) + "px";
        pic.onerror = function () { pi++; if (pi < tries.length) pic.src = E.assetURL("images", tries[pi]); else { pic.remove(); chip.classList.remove("has-img"); } }; }
      placeChip(chip, c);
      chip.addEventListener("pointerdown", function (ev) {
        ev.preventDefault();
        var rect = stage.getBoundingClientRect();
        dragState = { idx: i, startX: ev.clientX, startY: ev.clientY, rect: rect, chip: chip,
                      baseX: c.x !== null ? c.x : (c.pos === "左" ? -320 : c.pos === "右" ? 320 : 0),
                      baseY: c.y !== null ? c.y : 0 };
        chip.classList.add("dragging");
      });
      chip.addEventListener("dblclick", function () {
        c.x = null; c.y = null; c.pos = "中";
        var sel = formEl.querySelector('.sf-cast[data-i="' + i + '"] .sf-pos');
        if (sel) sel.value = "中";
        placeChip(chip, c);
      });
      stage.appendChild(chip);
    });
    // P276：空舞台整块不出场。以前靠 ui_polish 的 syncStageEmpty 过一会儿补 class，
    // 每次重画都先亮一下再消失（截图正好抓到亮的那一刻）。这里画完就定下来：
    // 有背景图、有视频、缺图提示、有角色贴片，四种之一才算「有内容」。
    var wr = stage.parentNode;
    var empty = !stage.querySelector(".sf-stage-bg, .sf-stage-video, .sf-stage-missing, .sf-sprite");
    if (wr && wr.classList && wr.classList.contains("sf-stage-wrap")) wr.classList.toggle("m-stage-empty", empty);
    var sp = document.getElementById("scenePage");
    if (sp) sp.classList.toggle("m-no-stage", empty);
  }
  document.addEventListener("pointermove", function (ev) {
    if (!dragState) return;
    var st = dragState;
    var dx = (ev.clientX - st.startX) / st.rect.width * 1280;
    var dy = (ev.clientY - st.startY) / st.rect.height * 720;
    var model = host.getModel ? host.getModel() : null;
    var c = model.chars[st.idx];
    c.x = Math.round(st.baseX + dx);
    c.y = Math.round(st.baseY + dy);
    c.pos = null;
    placeChip(st.chip, c);
  });
  document.addEventListener("pointerup", function () {
    if (!dragState) return;
    dragState.chip.classList.remove("dragging");
    dragState = null;
    var formEl = host.getForm ? host.getForm() : null;
    var sel = formEl.querySelectorAll(".sf-pos");
    for (var i = 0; i < sel.length; i++) sel[i].value = "";
  });

  window.MYONLStage = { renderStage: renderStage };
})();
