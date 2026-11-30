(() => {
  // P352：属性检查器 + 自动补全从 editor_main.js 拆出。
  // 只处理「源码行 ↔ 表单字段」与补全弹层；状态留在本工厂闭包内。
  window.MyonlEditorInspector = function (ctx) {
    const $ = ctx.$;
    const source = ctx.source;
    const autocomplete = ctx.autocomplete;
    const setSourceValue = ctx.setSourceValue;
    const updateLineNumbers = ctx.updateLineNumbers;
    const scheduleCheck = ctx.scheduleCheck;
    const cursorLineIndex = ctx.cursorLineIndex;
    const markCurrentLine = ctx.markCurrentLine;
    const getAssets = ctx.getAssets;
    const { lineIndent, field, selectField, row, el } = ctx.utils;

    let inspIdx = -1;
    let inspStamp = "";

  // ---- A1 检查器候选联想：input + datalist，候选取自素材库缓存（assets）----
  let _dlSeq = 0;
  function charIdList() {
    // 立绘命名约定「角色_表情」，角色 ID 即下划线前缀去重；bg_/cg_ 是背景与 CG，排除
    return [...new Set((getAssets().images || [])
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
      const name = candidateField(body, m[1], "图片名", () => getAssets().images || []);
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
        return (getAssets().images || []).filter(n => n.startsWith(pre)).map(n => n.slice(pre.length));
      });
      const anim = candidateField(body, args.anim || "", "呼吸", () => getAssets().anims || []);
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
      const nm = candidateField(body, m[1], "视频名", () => getAssets().videos || []);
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
        ? candidateField(body, m[2], "素材名", () => getAssets()[cat] || [])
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


    function resetInspector() {
      inspIdx = -1;
      inspStamp = "";
    }

    return {
      updateInspectorFromCursor: updateInspectorFromCursor,
      hideAutocomplete: hideAutocomplete,
      resetInspector: resetInspector,
    };
  };
})();
