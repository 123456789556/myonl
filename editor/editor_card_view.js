/* P352：卡片视图从 editor_main.js 拆出。
   只搬不改：卡片渲染、表单、添加/移动、模型回写仍在同一套闭包里，
   由 editor_main.js 装配依赖；这样改卡片 UI 不用再通读 3000 行主脚本。 */
(() => {
  window.MyonlEditorCardView = function (ctx) {
    const {
      cardView, postJSON, summaryOf, iconBtn, fieldRow, mkInput, mkSelect, mkTextarea,
      setSourceValue, updateLineNumbers, scheduleCheck, switchTab,
      setStatus, setPreviewBar, highlightError, setLastError,
    } = ctx;
    const ops = window.MyonlEditorCardOps ? window.MyonlEditorCardOps({ fieldRow, mkInput, mkSelect }) : null;

  let cardModel = []; let expandedPath = null; let cardErrorMsg = "";

  const BADGE = {
    say: ["对话", "say"], bg: ["背景", "bg"], music: ["音乐", "music"], sfx: ["音效", "sfx"],
    voice: ["配音", "voice"], cg: ["CG", "cg"], fg: ["前景", "fg"], camera: ["镜头", "camera"], transition: ["转场", "transition"],
    show: ["立绘", "show"], hide: ["隐藏", "hide"], character: ["角色", "character"],
    label: ["标签", "label"], jump: ["跳转", "jump"], set: ["变量", "set"],
    if: ["条件", "if"], choice: ["选项", "choice"], end: ["结束", "end"],
  };
  const ADD_TYPES = [
    ["say", "对话"], ["bg", "背景"], ["music", "音乐"], ["sfx", "音效"],
    ["voice", "配音"], ["cg", "CG"], ["fg", "前景"], ["camera", "镜头"], ["transition", "转场"],
    ["show", "立绘"], ["hide", "隐藏"], ["character", "角色"], ["label", "标签"],
    ["jump", "跳转"], ["set", "变量"], ["if", "条件"], ["choice", "选项"], ["end", "结束"],
  ];


  // 深拷贝一份指令列表（保留 line 用于卡片上显示行号；line/file 由后端 /api/render 剔除）
  function cloneInstrs(list) {
    return JSON.parse(JSON.stringify(list || []));
  }

  function collectCharacters() {
    const out = [];
    (function walk(list) {
      for (const i of list) {
        if (i.op === "character" && i.name && !out.includes(i.name)) out.push(i.name);
        if (Array.isArray(i.body)) walk(i.body);
      }
    })(cardModel);
    return out;
  }
  function collectLabels() {
    const out = [];
    (function walk(list) {
      for (const i of list) {
        if (i.op === "label" && i.name && !out.includes(i.name)) out.push(i.name);
        if (Array.isArray(i.body)) walk(i.body);
      }
    })(cardModel);
    return out;
  }

  // ---------- 渲染 ----------
  function renderCards() {
    cardView.innerHTML = "";
    if (cardErrorMsg) {
      const bar = document.createElement("div");
      bar.className = "card-error-bar";
      bar.textContent = cardErrorMsg;
      cardView.appendChild(bar);
    }
    if (!cardModel.length) {
      const empty = document.createElement("div");
      empty.className = "card-empty";
      empty.textContent = "还没有指令，点下面的「＋ 添加指令」开始写剧本。";
      cardView.appendChild(empty);
    }
    cardView.appendChild(buildList(cardModel, [], 0));
    // 顶层添加按钮
    cardView.appendChild(makeAddButton(cardModel, [], "＋ 添加指令"));
  }

  function buildList(list, parentPath, depth) {
    const wrap = document.createElement("div");
    list.forEach((ins, idx) => {
      const path = parentPath.concat([idx]);
      wrap.appendChild(buildCard(ins, list, idx, path, depth));
    });
    return wrap;
  }

  function buildCard(ins, list, index, path, depth) {
    const pathKey = JSON.stringify(path);
    const card = document.createElement("div");
    card.className = "card";
    card.dataset.path = pathKey;

    const [label, cls] = BADGE[ins.op] || ["未知", "end"];

    // ---- 头部 ----
    const head = document.createElement("div");
    head.className = "card-head";

    const badge = document.createElement("span");
    badge.className = "badge badge-" + cls;
    badge.textContent = label;
    head.appendChild(badge);

    const sum = document.createElement("span");
    sum.className = "card-summary";
    sum.textContent = summaryOf(ins);
    head.appendChild(sum);

    if (ins.line) {
      const ln = document.createElement("span");
      ln.className = "card-line";
      ln.textContent = "第 " + ins.line + " 行";
      head.appendChild(ln);
    }

    const btns = document.createElement("span");
    btns.className = "card-btns";
    btns.appendChild(iconBtn("↑", "上移", (e) => { e.stopPropagation(); moveIn(list, index, -1, card, path); }));
    btns.appendChild(iconBtn("↓", "下移", (e) => { e.stopPropagation(); moveIn(list, index, 1, card, path); }));
    btns.appendChild(iconBtn("✕", "删除", (e) => { e.stopPropagation(); list.splice(index, 1); expandedPath = null; applyModel(null); }));
    head.appendChild(btns);

    head.addEventListener("click", () => {
      expandedPath = (expandedPath === pathKey) ? null : pathKey;
      renderCards();
    });
    card.appendChild(head);

    // ---- 展开的表单 ----
    if (expandedPath === pathKey) {
      card.appendChild(buildForm(ins, list, index, path, card));
    }

    // ---- 嵌套：@if 的 body 子卡片（始终缩进显示，结构一眼可读）----
    if (ins.op === "if") {
      const kids = document.createElement("div");
      kids.className = "card-children";
      if (ins.body && ins.body.length) {
        kids.appendChild(buildList(ins.body, path.concat(["body"]), depth + 1));
      } else {
        const note = document.createElement("div");
        note.className = "card-note";
        note.textContent = "条件内暂无指令";
        kids.appendChild(note);
      }
      kids.appendChild(makeAddButton(ins.body || (ins.body = []), path.concat(["body"]), "＋ 在条件内添加指令"));
      card.appendChild(kids);
    }
    return card;
  }

  function makeAddButton(list, parentPath, text) {
    const holder = document.createElement("div");
    const btn = document.createElement("button");
    btn.className = "card-add";
    btn.type = "button";
    btn.textContent = text;
    btn.title = "Add · 添加新指令卡片";
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      showAddPicker(holder, list, parentPath);
    });
    holder.appendChild(btn);
    return holder;
  }

  function showAddPicker(holder, list, parentPath) {
    holder.innerHTML = "";
    const row = document.createElement("div");
    row.className = "option-row";
    row.style.marginTop = "8px";
    const sel = document.createElement("select");
    sel.className = "opt-text";
    ADD_TYPES.filter(([v]) => v !== "voice" || list.some((x) => x.op === "say")).forEach(([v, label]) => {
      const o = document.createElement("option");
      o.value = v; o.textContent = label;
      sel.appendChild(o);
    });
    const ok = document.createElement("button");
    ok.className = "icon-btn";
    ok.textContent = "添加";
    ok.title = "Confirm Add · 确认添加";
    ok.addEventListener("click", (e) => {
      e.stopPropagation();
      const at = ops ? ops.insertAt(list, sel.value) : list.length;
      if (at < 0) { e.stopPropagation(); return; }
      list.splice(at, 0, defaultInstr(sel.value)); expandedPath = JSON.stringify(parentPath.concat([at])); applyModel(null);
    });
    const cancel = document.createElement("button");
    cancel.className = "icon-btn";
    cancel.textContent = "取消";
    cancel.title = "Cancel · 取消添加";
    cancel.addEventListener("click", (e) => {
      e.stopPropagation();
      renderCards();
    });
    row.appendChild(sel); row.appendChild(ok); row.appendChild(cancel);
    holder.appendChild(row);
  }

  function defaultInstr(op) {
    const labels = collectLabels();
    const tgt = labels[0] || "start";
    const extra = ops && ops.defaultInstr(op);
    if (extra) return extra;
    switch (op) {
      case "say": return {op: "say", char: null, text: "新对话"};
      case "bg": return {op: "bg", image: "classroom"};
      case "music": return {op: "music", track: "bgm_main"};
      case "sfx": return {op: "sfx", sound: "click"};
      case "show": return {op: "show", char: collectCharacters()[0] || "林晚", expr: "normal"};
      case "hide": return {op: "hide", char: collectCharacters()[0] || "林晚"};
      case "character": return {op: "character", name: "新角色", color: "#aaccff"};
      case "label": return {op: "label", name: "new_label"};
      case "jump": return {op: "jump", target: tgt};
      case "set": return {op: "set", var: "好感", operator: "+=", value: 1};
      case "if": return {op: "if", cond: {var: "好感", op: ">=", value: 1}, body: []};
      case "choice": return {op: "choice", options: [{text: "选项一", target: tgt}]};
      case "end": return {op: "end"};
      default: return {op: "end"};
    }
  }

  // ---------- 表单 ----------
  function buildForm(ins, list, index, path, card) {
    const form = document.createElement("div");
    form.className = "card-form";
    form.addEventListener("click", (e) => e.stopPropagation());

    const chars = collectCharacters();
    const labels = collectLabels();

    switch (ins.op) {
      case "character":
        form.appendChild(fieldRow("名字", mkInput("name", ins.name)));
        form.appendChild(fieldRow("颜色", mkInput("color", ins.color || "#aaccff", "color")));
        break;
      case "bg":
        form.appendChild(fieldRow("图片名", mkInput("image", ins.image)));
        break;
      case "music":
        form.appendChild(fieldRow("音乐名", mkInput("track", ins.track)));
        break;
      case "sfx":
        form.appendChild(fieldRow("音效名", mkInput("sound", ins.sound)));
        break;
      case "show":
        form.appendChild(fieldRow("角色ID", mkInput("char", ins.char)));
        form.appendChild(fieldRow("表情", mkInput("expr", ins.expr)));
        break;
      case "hide":
        form.appendChild(fieldRow("角色ID", mkInput("char", ins.char)));
        break;
      case "say": {
        const opts = [["__none__", "旁白"]].concat(chars.map(c => [c, c]));
        form.appendChild(fieldRow("角色", mkSelect("char", ins.char || "__none__", opts)));
        form.appendChild(fieldRow("文本", mkTextarea("text", ins.text)));
        break;
      }
      case "label":
        form.appendChild(fieldRow("标签名", mkInput("name", ins.name)));
        break;
      case "jump": {
        if (!labels.length) {
          const note = document.createElement("div");
          note.className = "card-note";
          note.textContent = "剧本里还没有 @label，请先在别处添加一个「标签」卡片，再来选跳转目标。";
          form.appendChild(note);
          form.appendChild(fieldRow("目标标签", mkInput("target", ins.target)));
        } else {
          const opts = labels.map(l => [l, l]);
          if (ins.target && !labels.includes(ins.target)) opts.unshift([ins.target, ins.target + "（不存在）"]);
          form.appendChild(fieldRow("目标标签", mkSelect("target", ins.target, opts)));
        }
        break;
      }
      case "set":
        form.appendChild(fieldRow("变量名", mkInput("var", ins.var)));
        form.appendChild(fieldRow("运算符", mkSelect("operator", ins.operator,
          [["+=", "+="], ["-=", "-="], ["=", "="]])));
        form.appendChild(fieldRow("数值", mkInput("value", ins.value, "number")));
        break;
      case "if": {
        const c = ins.cond || {var: "好感", op: ">=", value: 1};
        form.appendChild(fieldRow("变量", mkInput("condVar", c.var)));
        form.appendChild(fieldRow("运算符", mkSelect("condOp", c.op, [[">=", ">="], ["==", "=="]])));
        form.appendChild(fieldRow("数值", mkInput("condValue", c.value, "number")));
        const note = document.createElement("div");
        note.className = "card-note";
        note.textContent = "条件成立时执行下方缩进的子卡片。";
        form.appendChild(note);
        break;
      }
      case "choice": {
        const box = document.createElement("div");
        box.dataset.f = "optionsBox";
        // 从当前输入框读回选项（增删前先同步，避免丢失未保存的输入）
        const readRows = () => {
          const out = [];
          box.querySelectorAll(".option-row").forEach(row => {
            const t = row.querySelector('[data-k="text"]');
            const c = row.querySelector('[data-k="cond"]');
            const tg = row.querySelector('[data-k="target"]');
            if (!t) return;
            const o = {text: t.value.trim(), target: tg.value};
            const cs = (c.value || "").trim();
            if (cs) {
              const m = cs.match(/^(\S+)\s*(>=|==)\s*(-?\d+(?:\.\d+)?)$/);
              if (m) o.cond = {var: m[1], op: m[2], value: Number(m[3])};
            }
            out.push(o);
          });
          return out;
        };
        form.readOptions = readRows;
        const renderOpts = () => {
          box.innerHTML = "";
          (ins.options || []).forEach((o, oi) => {
            const row = document.createElement("div"); row.className = "option-row";
            const t = document.createElement("input");
            t.className = "opt-text"; t.value = o.text || ""; t.placeholder = "选项文本";
            t.dataset.o = oi; t.dataset.k = "text";
            const cond = document.createElement("input"); cond.className = "opt-cond";
            cond.value = o.cond ? `${o.cond.var} ${o.cond.op} ${o.cond.value}` : "";
            cond.placeholder = "条件（可选）：好感 >= 2";
            cond.dataset.o = oi; cond.dataset.k = "cond";
            const tg = document.createElement("select"); tg.className = "opt-target";
            tg.dataset.o = oi; tg.dataset.k = "target";
            const tgOpts = labels.length ? labels.map(l => [l, l]) : [["", "（无标签）"]];
            if (o.target && !labels.includes(o.target)) tgOpts.unshift([o.target, o.target + "（不存在）"]);
            tgOpts.forEach(([v, label]) => {
              const op = document.createElement("option");
              op.value = v; op.textContent = label;
              tg.appendChild(op);
            });
            tg.value = o.target || "";
            const del = iconBtn("✕", "删除选项", (e) => {
              e.stopPropagation();
              ins.options = readRows();
              ins.options.splice(oi, 1);
              renderOpts();
            });
            row.appendChild(t); row.appendChild(cond); row.appendChild(tg); row.appendChild(del);
            box.appendChild(row);
          });
          const add = document.createElement("button");
          add.className = "card-add";
          add.style.marginTop = "8px";
          add.textContent = "＋ 添加选项";
          add.title = "Add Option · 添加新的分支选项";
          add.addEventListener("click", (e) => {
            e.stopPropagation();
            ins.options = readRows();
            ins.options.push({text: "新选项", target: labels[0] || "start"});
            renderOpts();
          });
          box.appendChild(add);
        };
        renderOpts();
        form.appendChild(box);
        break;
      }
      case "end": {
        const note = document.createElement("div");
        note.className = "card-note";
        note.textContent = "@end 表示剧本到此结束，不需要参数。";
        form.appendChild(note);
        break;
      }
      default:
        if (ops) ops.build(ins.op, ins, form);
        break;
    }

    // 保存按钮
    const actions = document.createElement("div");
    actions.className = "field-actions";
    const save = document.createElement("button");
    save.textContent = "保存这一项";
    save.title = "Save Changes · 保存当前卡片修改";
    save.addEventListener("click", async (e) => {
      e.stopPropagation();
      const g = (f) => form.querySelector(`[data-f="${f}"]`);
      const num = (v) => {
        const n = Number(v);
        return Number.isFinite(n) ? n : 0;
      };
      switch (ins.op) {
        case "character": ins.name = g("name").value.trim(); ins.color = g("color").value; break;
        case "bg": ins.image = g("image").value.trim(); break;
        case "music": ins.track = g("track").value.trim(); break;
        case "sfx": ins.sound = g("sound").value.trim(); break;
        case "show": ins.char = g("char").value.trim(); ins.expr = g("expr").value.trim(); break;
        case "hide": ins.char = g("char").value.trim(); break;
        case "say": {
          const v = g("char").value;
          ins.char = v === "__none__" ? null : v;
          ins.text = g("text").value.trim();
          if (!ins.char) delete ins.char;
          break;
        }
        case "label": ins.name = g("name").value.trim(); break;
        case "jump": ins.target = g("target").value.trim(); break;
        case "set":
          ins.var = g("var").value.trim();
          ins.operator = g("operator").value;
          ins.value = num(g("value").value);
          break;
        case "if": {
          const c = ins.cond || (ins.cond = {});
          c.var = g("condVar").value.trim();
          c.op = g("condOp").value;
          c.value = num(g("condValue").value);
          break;
        }
        case "choice": {
          if (form.readOptions) ins.options = form.readOptions();
          break;
        }
        default: if (ops) ops.apply(ins.op, ins, g, num); break;
      }
      await applyModel(card);
    });
    actions.appendChild(save);

    const close = document.createElement("button");
    close.className = "icon-btn";
    close.textContent = "收起";
    close.title = "Collapse · 收起卡片详情";
    close.addEventListener("click", (e) => {
      e.stopPropagation();
      expandedPath = null; renderCards();
    });
    actions.appendChild(close);
    form.appendChild(actions);
    return form;
  }

  function moveIn(list, index, delta, card, path) {
    const j = index + delta;
    if (j < 0 || j >= list.length) return;
    const tmp = list[index];
    list[index] = list[j];
    list[j] = tmp;
    // 保持展开状态跟着卡片一起移动
    if (expandedPath === JSON.stringify(path)) {
      const moved = path.slice();
      moved[moved.length - 1] = j;
      expandedPath = JSON.stringify(moved);
    }
    applyModel(null);
  }

  // ---------- 应用改动：卡片模型 → 文本 → 源码 → 预览 ----------
  async function applyModel(badCard) {
    cardErrorMsg = "";
    let resp;
    try {
      resp = await postJSON("/api/render", {instructions: cardModel});
    } catch (e) {
      cardErrorMsg = "生成剧本请求失败：" + e;
      renderCards();
      return;
    }
    if (!resp.ok) {
      cardErrorMsg = resp.message || "生成剧本失败";
      if (badCard) badCard.classList.add("bad");
      renderCards();
      if (badCard) {
        const again = cardView.querySelector(`.card[data-path='${badCard.dataset.path}']`);
        if (again) again.classList.add("bad");
      }
      return;
    }
    // 后端生成的文本写回源码区（前端不拼文本）
    setSourceValue(resp.text);
    updateLineNumbers();
    // 重新解析刷新行号，保持展开的卡片
    const chk = await postJSON("/api/check", {text: resp.text});
    if (chk.ok) {
      cardModel = cloneInstrs(chk.instructions);
    }
    renderCards();
    scheduleCheck();  // 预览联动（沿用源码视图的防抖）
  }

  async function enterCardView() {
    cardErrorMsg = "";
    expandedPath = null;
    const text = source.value;
    const hasInclude = /^\s*@include\b/m.test(text);
    let resp;
    try {
      resp = await postJSON("/api/check", {text, path: (window.__proCurPath && window.__proCurPath()) || undefined});
    } catch (e) {
      cardView.innerHTML = '<div class="card-error-bar">检查请求失败：' + e + '</div>';
      return;
    }
    if (!resp.ok) {
      // 语法错误：切回源码视图并高亮错误行
      switchTab("source");
      setLastError({line: resp.line, file: resp.file, message: resp.message});
      setStatus(false, `语法错误 · 第 ${resp.line} 行`);
      setPreviewBar(false, `解析失败：${String(resp.file || "script.gal").replace(/\\/g, "/").split("/").pop()} 第 ${resp.line} 行：${resp.message}`);
      highlightError(resp.line);
      updateLineNumbers();
      return;
    }
    if (hasInclude) {
      // 多文件剧本：卡片视图切换为跨文件只读总览（editor_pro.js 渲染）
      if (window.__proCards) {
        window.__proCards(resp.instructions || []);
      } else {
        cardView.innerHTML = '<div class="card-disabled">检测到 <b>@include</b>：多文件剧本请用「源码」视图编辑。</div>';
      }
      return;
    }
    cardModel = cloneInstrs(resp.instructions);
    renderCards();
  }

    return { renderCards, enterCardView };
  };
})();
