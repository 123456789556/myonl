/* MYONL 移动端播放器内核（纯逻辑，无 DOM / 无 canvas）。
 *
 * 设计：PY 端只当"编译器"——把 script.gal 解析成指令数组（IR）塞进 pack.json；
 * 这里只负责**执行**这套 IR，不重复实现剧本语法（语法永远只有一份）。
 *
 * 事件流：next() / choose(i) 返回一个事件对象，渲染层照着画：
 *   {type:"say"}        显示台词（带打字机，由渲染层做）
 *   {type:"bg"}         换背景
 *   {type:"show"}       显示立绘
 *   {type:"hide"}       隐藏立绘
 *   {type:"wait"}       停 N 秒
 *   {type:"choice"}     弹选项
 *   {type:"end"}        剧本结束
 * 变量插值 {var} 也在这里做（与桌面端 runtime._interpolate 语义一致）。
 */
(function (root) {
  "use strict";

  // P358：求值器拆到 myonl-expr.js。Node 走 require，浏览器走先行加载的 MYONLExpr。
  const evalExpr = (typeof module === "object" && module.exports)
    ? require("./myonl-expr").evalExpr
    : (root.MYONLExpr && root.MYONLExpr.evalExpr);
  if (typeof evalExpr !== "function") throw new Error("表达式求值器没加载（myonl-expr.js）");

  const OPS = new Set([
    "character", "bg", "cg", "show", "hide", "say", "choice", "jump", "label",
    "set", "if", "wait", "end", "nvl", "music", "sfx", "camera", "stop", "play",
    "fg", "anim", "video",   // P73：前景贴图 / 立绘补间 / 帧序列背景（之前只有桌面端有）
    "tint",                  // P461：全屏调色层（去饱和 / 叠色）
    "blur",                  // P473：镜头模糊（原作 vfx cam lens_blur）
    "glow",                  // P475：叠光（原作 vfx cam mix_add / glow / flare）
    "paint",                 // P479：单对象着色（原作 tint(obj) / anim:tint）
    "ui",                    // P480：UI 贴图层（原作 show/hide/move(ui_img)）
    "vfx",                   // P481：画面特效（原作 vfx noise / roll_lens_blur）
    "voice", "chapter", "transition",   // P73：语音 / 章节卡 / 转场（之前只 console.warn）
    "minigame",              // P290：小游戏入口最小运行时（停住 + 卡 + 继续 + 记录，不启沙箱）
  ]);

  // @anim 没写起始值时的缺省显示值（与桌面端 renderer 的 disp 默认一致）
  const ANIM_DEF = {x: 0, y: 0, alpha: 1, scale: 1};

  function nowMs() {
    return typeof performance !== "undefined" && performance.now
      ? performance.now() : Date.now();
  }

  function formatValue(v) {
    if (v === true) return "真";
    if (v === false) return "假";
    if (v === null || v === undefined) return "";
    return String(v);
  }

  /* 台词插值：${名字} 是规范写法，{名字} 是旧写法（与 Python runtime._interpolate 同口径）。
     未定义变量：${...} 换空串，{...} 原样保留，方便作者发现写错；富文本标记名不当变量吃。 */
  const RICH_TAG_NAMES = new Set(["b", "i", "color", "size"]);
  function interpolate(text, vars) {
    if (!text || text.indexOf("{") < 0) return text || "";
    return String(text).replace(/\$\{([^{}]+)\}|\{([^{}]+)\}/g, function (whole, dollarName, legacyName) {
      const isDollar = dollarName !== undefined;
      const key = String(isDollar ? dollarName : legacyName).trim();
      if (key === "") return "";
      if (Object.prototype.hasOwnProperty.call(vars, key)) {
        return formatValue(vars[key]);
      }
      return isDollar ? "" : whole;
    });
  }

  /* P290：@minigame 最小运行时的注册表解析（纯函数，无 DOM）。
     注册表在 pack.config.minigames，形状 {"名字": {"entry": ..., "title": ...}}。
     这里只解「注册没注册、展示名是什么、卡面文案是什么」。 */
  function resolveMinigame(name, pack) {
    const reg = (pack && pack.config && pack.config.minigames) || {};
    const key = String(name || "");
    const raw = Object.prototype.hasOwnProperty.call(reg, key) ? reg[key] : null;
    // P295：注册表允许两种写法 —— 对象 {"entry": "...", "title": "..."}，
    // 或干脆只写一个入口字符串（名字就用 @minigame 里的名字）。
    // 写一句 config 就能接外部链接，是「从外面调进来」最省事的那个办法。
    const entry = typeof raw === "string" ? {entry: raw, title: key} : (raw || null);
    const registered = !!entry;
    const title = registered && entry.title ? String(entry.title) : key;
    return {registered: registered, entry: entry || null, title: title};
  }

  function minigameCardLabel(name, pack) {
    const r = resolveMinigame(name, pack);
    return "小游戏：" + r.title + (r.registered ? "" : "（未注册）");
  }

  /* P290 最小沙箱常量（纯数据，渲染层照此挂 iframe / 监听消息）。
     sandbox 只给 allow-scripts，**不给 allow-same-origin**，其余 allow 一律不给：
     小游戏读不到作品存档 / 变量，也碰不到父页面 DOM。 */
  const MINIGAME_SANDBOX = "allow-scripts";
  const MINIGAME_DONE_TYPE = "myonl-minigame-done"; // iframe 回传的完成信号类型
  const MINIGAME_TIMEOUT_MS = 15000;                 // 15s 没回完成信号 → 回落跳过
  const MINIGAME_FAIL_TEXT = "小游戏加载失败，已跳过";
  const MINIGAME_TIMEOUT_TEXT = "等待超时，已跳过";

  /* P294：小游戏结果写回变量的白名单（纯函数，可单测）。
     规则故意收紧：**只能写剧本里已经 @set 过、且当前是数字的变量**。
     这样小游戏没法凭空造变量（作者打错 `@if 通关` 不会被悄悄补上一个），
     也没法把数字变量改成字符串；值必须有限、绝对值 ≤ 1e9；一次最多 32 个。 */
  const MINIGAME_VARS_MAX = 32;
  const MINIGAME_VAR_LIMIT = 1e9;
  const MINIGAME_STR_MAX = 64;                       // P302：字符串变量的上限（一个字两个字节也不算错，按字符数算）
  const MINIGAME_VAR_NAME = /^[^\s{}\[\].]{1,24}$/;   // 不许空、不许空白/花括号/下标/点
  const MINIGAME_BAD_NAMES = ["__proto__", "constructor", "prototype"];

  function applyVarsFromMinigame(vars, raw) {
    const applied = [], rejected = [];
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {applied, rejected};
    for (const key of Object.keys(raw)) {
      const k = String(key);
      if (!MINIGAME_VAR_NAME.test(k) || MINIGAME_BAD_NAMES.indexOf(k) >= 0) {
        rejected.push({key: k, why: "变量名不合法"}); continue;
      }
      if (!Object.prototype.hasOwnProperty.call(vars, k)) {
        rejected.push({key: k, why: "剧本里没有这个变量（先 @set " + k + " 一次）"}); continue;
      }
      // P302：数字变量只收数字、字符串变量只收字符串 —— 类型不许被小游戏改掉，
      // 不然 `@if 分数 > 3` 会因为「分数」变字符串而静默走错分支。
      const cur = vars[k];
      let v;
      if (typeof cur === "string") {
        if (typeof raw[key] !== "string") {
          rejected.push({key: k, why: "这个变量是字符串，只收字符串"}); continue;
        }
        v = raw[key];
        if (v.length > MINIGAME_STR_MAX) {
          rejected.push({key: k, why: "字符串最长 " + MINIGAME_STR_MAX + " 个字"}); continue;
        }
        if (/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(v)) {
          rejected.push({key: k, why: "字符串里有控制字符"}); continue;
        }
      } else {
        if (typeof cur !== "number") {
          rejected.push({key: k, why: "这个变量不是数字，不收字符串/布尔"}); continue;
        }
        if (typeof raw[key] === "boolean" || typeof raw[key] !== "number") {
          rejected.push({key: k, why: "这个变量是数字，只收数字"}); continue;
        }
        v = Number(raw[key]);
        if (!isFinite(v) || Math.abs(v) > MINIGAME_VAR_LIMIT) {
          rejected.push({key: k, why: "值必须是 ±" + MINIGAME_VAR_LIMIT + " 以内的数字"}); continue;
        }
      }
      if (applied.length >= MINIGAME_VARS_MAX) {
        rejected.push({key: k, why: "一次最多写 " + MINIGAME_VARS_MAX + " 个变量"}); continue;
      }
      vars[k] = v;
      applied.push({key: k, value: v});
    }
    return {applied, rejected};
  }

  /* P300：小游戏读档 —— 把当下的数字变量拍一份快照发给 iframe。
     和「写回」同一套白名单反过来用：只发剧本里真有的、当前是数字的、名字合法的，
     所以小游戏拿到的局面和剧本看到的一致，不会多出脏字段（也不会塞进函数/原型）。
     上限同样 32 个：多了就按 $set 的顺序截断，不静默改名。 */
  function minigameInitVars(vars) {
    const out = {};
    let n = 0;
    if (!vars || typeof vars !== "object") return out;
    for (const key of Object.keys(vars)) {
      if (n >= MINIGAME_VARS_MAX) break;
      const k = String(key);
      if (!MINIGAME_VAR_NAME.test(k) || MINIGAME_BAD_NAMES.indexOf(k) >= 0) continue;
      const v = vars[k];
      if (typeof v === "string") {
        if (v.length > MINIGAME_STR_MAX) continue;
        out[k] = v; n++; continue;
      }
      if (typeof v !== "number" || !isFinite(v) || Math.abs(v) > MINIGAME_VAR_LIMIT) continue;
      out[k] = v; n++;
    }
    return out;
  }

  /* 卡点会话状态机（纯对象，无 DOM / 无定时器）：
     idle → running → done（玩完，记 played）；任一阶段可 skip / fail / timeout
     （记 skipped，分流不混）。渲染层把 DOM 事件接到这几个方法上。 */
  function createMinigameSession(meta) {
    const s = {
      name: String((meta && meta.name) || ""),
      title: String((meta && meta.title) || ""),
      args: Array.isArray(meta && meta.args) ? meta.args.slice() : [],
      line: Number((meta && meta.line) || 0),
      registered: !!(meta && meta.registered),
      entry: String((meta && meta.entry) || ""),
      html: String((meta && meta.html) || ""),   // P294：单文件 / 试玩里内联的入口 html
      label: String((meta && meta.label) || ""),
      state: "idle",            // idle | running | done | skipped | failed | timeout
      reason: "",               // manual | error | timeout | ""
      note: "",                 // 回落说明文案（失败 / 超时）
      record: null,             // {kind:"played"} 或 {kind:"skipped", reason}
      resultVars: null, resultSave: null, // P335：小游戏自己的存档，原样带回，最多 64 KB
      timeoutMs: MINIGAME_TIMEOUT_MS,
    };
    s.start = function () { if (s.state === "idle") s.state = "running"; };
    s.skip = function () {
      if (s.state === "done") return;
      s.state = "skipped"; s.reason = "manual";
      s.record = {kind: "skipped", reason: "manual"};
    };
    s.fail = function () {
      if (s.state === "done") return;
      s.state = "failed"; s.reason = "error"; s.note = MINIGAME_FAIL_TEXT;
      s.record = {kind: "skipped", reason: "error"};
    };
    s.timeout = function () {
      if (s.state === "done") return;
      s.state = "timeout"; s.reason = "timeout"; s.note = MINIGAME_TIMEOUT_TEXT;
      s.record = {kind: "skipped", reason: "timeout"};
    };
    s.done = function (vars, save) {
      if (s.state !== "running" && s.state !== "idle") return;
      s.state = "done"; s.record = {kind: "played"};
      // P294：完成信号可以带 {vars:{...}}；先原样收着，白名单过滤在 VM 里做
      if (vars && typeof vars === "object" && !Array.isArray(vars)) s.resultVars = vars;
      // P335：小游戏自己的存档也只收普通对象，超过 64 KB 拒收（不悄悄截断）
      if (save && typeof save === "object" && !Array.isArray(save)) {
        try { if (JSON.stringify(save).length <= 65536) s.resultSave = save; } catch (e) {}
      }
    };
    return s;
  }

  function compare(cond, vars) {
    if (!cond || typeof cond !== "object") return false;
    if (cond.expr !== undefined) return !!evalExpr(cond.expr, vars);
    const left = Object.prototype.hasOwnProperty.call(vars, cond.var) ? vars[cond.var] : 0;
    const right = cond.value;
    switch (cond.op) {
      case "==": return left === right || String(left) === String(right);
      case "!=": return !(left === right || String(left) === String(right));
      case ">": return Number(left) > Number(right);
      case ">=": return Number(left) >= Number(right);
      case "<": return Number(left) < Number(right);
      case "<=": return Number(left) <= Number(right);
      default: return !!left;
    }
  }


  /* 指令数组 → 执行器。index 指向"当前还没执行的那条"。 */
  function createVM(pack) {
    const instrs = (pack && pack.ins) || [];
    const labels = Object.create(null);
    for (let i = 0; i < instrs.length; i++) {
      if (instrs[i] && instrs[i].op === "label" && instrs[i].name) {
        labels[instrs[i].name] = i;
      }
    }
    const chars = Object.create(null);
    for (const c of (pack && pack.characters) || []) {
      if (c && c.name) chars[c.name] = c;
    }

    const state = {
      pc: 0,
      vars: {},
      bg: "",
      cg: "",            // P63：当前全屏 CG（空 = 没在放）
      sprites: [],       // [{char, expr, anim}]
      music: "",         // P62：当前背景音乐名（存档带上，读档能续上）
      cameraZoom: 1,     // P64：@camera zoom 的持久缩放（reset 回 1.0，和桌面端 runtime 一致）
      fg: null,          // P73：@fg 前景贴图 {name,x,y,alpha}；null = 没在放
      ui: null,          // P480：@ui 贴图层 {name,x,y,scale,alpha,secs}；null = 没在放
    vfx: null,         // P481：@vfx 画面特效 {kind,strength,secs}；null = 关着
      anim: {},          // P73：@anim 补间 {char: {param: {from,to,secs,t0}}}
      video: null,       // P73：@video 帧序列背景 {name,fps}；@bg 时清空
      ended: false,
      warnings: [],      // 不支持的指令：不崩，记下来给作者看
      choice: null,      // 当前挂起的选项
      minigameSkipped: [], // P290：跳过 / 失败 / 超时回落的小游戏点（{name,title,line,registered,kind,reason}）
      minigamePlayed: [],  // P290：真正玩完（收到 done 信号）的小游戏点，不和 skipped 混
      minigameSave: {},    // P335：小游戏自己的存档（按名字存，JSON ≤64 KB）
      lastSay: null,
    };

    // 栈式执行：if 的 body 直接展开成帧，避免递归太深
    let frame = {ins: instrs, pc: 0, root: true};

    function record(message) {
      if (state.warnings.length < 64 && state.warnings.indexOf(message) < 0) {
        state.warnings.push(message);
      }
    }

    function jumpTo(name) {
      const at = labels[name];
      if (at === undefined) {
        record("跳转目标不存在：" + name);
        return false;
      }
      frame = {ins: instrs, pc: at + 1, root: true};
      return true;
    }

    function execSet(ins) {
      const name = ins.var;
      const raw = ins.expr !== undefined ? evalExpr(ins.expr, state.vars) : ins.value;
      const cur = Object.prototype.hasOwnProperty.call(state.vars, name) ? state.vars[name] : 0;
      const num = Number(raw);
      const isNum = typeof raw === "number" || (!isNaN(num) && String(raw).trim() !== "");
      switch (ins.operator || "=") {
        case "=": state.vars[name] = raw; break;
        case "+=": state.vars[name] = isNum ? Number(cur || 0) + num : String(cur) + String(raw); break;
        case "-=": state.vars[name] = Number(cur || 0) - num; break;
        case "*=": state.vars[name] = Number(cur || 0) * num; break;
        case "/=": state.vars[name] = num === 0 ? 0 : Number(cur || 0) / num; break;
        default: state.vars[name] = raw;
      }
    }

    /* 执行到下一条"需要渲染层响应"的指令为止。 */
    function next() {
      if (state.ended) return {type: "end", final: true};
      let guard = 0;
      while (guard++ < 100000) {
        if (frame.pc >= frame.ins.length) {
          if (frame.root) {
            state.ended = true;
            return {type: "end", final: true};
          }
          frame = frame.ret;          // if body 跑完 → 回父帧
          continue;
        }
        const ins = frame.ins[frame.pc++];
        if (!ins || typeof ins !== "object") continue;
        const op = ins.op;
        if (!OPS.has(op)) { record("不支持的指令：" + op); continue; }

        switch (op) {
          case "character": break;                     // 角色登记在 load 时已建表
          case "label": break;
          case "set":
            try { execSet(ins); } catch (e) { record("变量表达式执行失败：" + (e && e.message || e)); }
            break;
          case "bg":
            state.bg = ins.image || "";
            state.cg = "";                    // 切回背景：CG 退场（和桌面端语义一致）
            state.video = null;               // 同时停掉帧序列视频
            return {type: "bg", image: state.bg, fadein: Number(ins.fadein) || 0};
          case "cg":
            state.cg = ins.name || "";
            return {type: "cg", name: state.cg};
          case "show": {
            // N-1：parser IR 里 pos/scale/z/x/y/layers 本来齐全，这里只存 char/expr/anim，
            // 手机端把位置/缩放/层级全丢了，桌面端却按 _sprite_rect 正常落位 —— 两端不一致。
            // 把这几个字段一并带进 entry；存档 save/load 整对象存取，天然随之带上。
            // 本次没写的位置字段显式给缺省值，避免沿用上一条 @show 残留（桌面端 _show 口径）。
            const entry = {char: ins.char, expr: ins.expr || "", anim: ins.anim || "呼吸",
                            pos: ins.pos || null, scale: Number(ins.scale) || 0,
                            z: Number.isFinite(ins.z) ? ins.z : 0,
                            x: Number(ins.x) || 0, y: Number(ins.y) || 0,
                            fade: Number(ins.fade) || 0,
                            tint: ins.tint || null,
                            tint_a: ins.tint_a === undefined ? 1 : Number(ins.tint_a),
                            layers: ins.layers || null};
            const idx = state.sprites.findIndex((s) => s.char === entry.char);
            if (idx >= 0) state.sprites[idx] = entry; else state.sprites.push(entry);
            return {type: "show", sprite: entry, sprites: state.sprites.slice()};
          }
          case "hide": {
            if (!ins.char) state.sprites = [];
            else state.sprites = state.sprites.filter((s) => s.char !== ins.char);
            return {type: "hide", char: ins.char || "", sprites: state.sprites.slice()};
          }
          case "nvl":
          case "say": {
            const text = interpolate(ins.text || "", state.vars);
            const who = ins.char || null;
            const color = who && chars[who] ? (chars[who].color || "#ffffff") : "#ffffff";
            state.lastSay = {type: "say", char: who, text: text, color: color,
                             layout: ins.layout || ""};
            return state.lastSay;
          }
          case "choice": {
            const options = (ins.options || []).map((o) => {
              let available = true;
              if (o.cond) {
                try { available = !!compare(o.cond, state.vars); }
                catch (e) { available = false; record("选项条件执行失败：" + (e && e.message || e)); }
              }
              return {text: o.text, target: o.target || "", available: available};
            });
            state.choice = options;
            if (!options.some((o) => o.available)) {
              // 与桌面 runtime 同口径：全不可选时按第一项自动推进，不把玩家卡在选项页。
              const first = options[0]; state.choice = null;
              record("所有选项都不可选，已自动选择「" + first.text + "」");
              if (!jumpTo(first.target)) { state.ended = true; return {type: "end", final: true}; }
              return {type: "choice", options: options, forced: first.target};
            }
            return {type: "choice", options: options};
          }
          case "jump":
            state.choice = null;
            if (!jumpTo(ins.target)) { state.ended = true; return {type: "end", final: true}; }
            continue;
          case "if": {
            state.choice = null;
            const body = ins.body || [];
            // 字段名是 parser 的 else_body（不是 else）。读错过一次：条件为假时不进 else，
            // 直接顺着往下执行，落进紧随其后的 @label —— 手机端结局会整条走错。
            const elseBody = ins["else_body"] || ins["else"] || [];
            let taken;
            try { taken = compare(ins.cond, state.vars); }
            catch (e) {
              record("条件执行失败，已跳过该分支：" + (e && e.message || e));
              continue;
            }
            const branch = taken ? body : elseBody;
            if (branch && branch.length) {
              frame = {ins: branch, pc: 0, root: false, ret: frame};
            }
            continue;
          }
          case "wait":
            return {type: "wait", seconds: Number(ins.seconds) || 0};
          case "box":
            // P470：@box hide/show 对话框显隐；secs>0 到点自动放回（对应原作 box_hide_show）
            return {type: "box", hidden: !!ins.hidden, secs: Number(ins.secs) || 0};
          case "music": {
            // P496：vol = 相对音量倍率（原作 anim:volume 那种），dur = 音量补间秒数；track「~」= 不换曲
            const track = ins.track || "";
            // P497：stop / 无 / none = 淡出到停，state.music 归空（不然读档会把「stop」当曲名去加载）
            const stop = /^(stop|无|none)$/i.test(String(track).trim());
            if (stop) state.music = null;
            else if (track !== "~") state.music = track;
            return {type: "music", track,
                    fadein: ins.fadein || 0, fadeout: ins.fadeout || 0,
                    vol: ins.vol, dur: ins.dur || 0};
          }
          case "sfx":
            return {type: "sfx", sound: ins.sound || "", vol: ins.vol};
          case "voice":
            // 语音：紧跟着的那句 @[角色] 台词开播，播放器负责接住
            return {type: "voice", sound: ins.sound || ""};
          case "chapter": {
            // 章节卡（黑场 + 大标题），独立演出，播完才继续
            const secs = Number(ins.secs);
            return {type: "chapter", title: ins.title || "",
                    secs: secs > 0 ? secs : 1.2};
          }
          case "transition": {
            // 假装下一张背景怎么进来：dissolve 淡入 / wipe·slide 按方向推入
            const args = (ins.args || []).slice();
            return {type: "transition", kind: ins.kind || "dissolve", args: args};
          }
          case "paint": {
            // P479：单对象着色（原作 tint(obj) / anim:tint），对象可为角色名或 bg/fg/cg
            const target = String(ins.target || "");
            if (!state.paints) state.paints = {};
            if (ins.color === null && !(Number(ins.alpha) > 0)) {
              delete state.paints[target];
            } else {
              state.paints[target] = {color: Array.isArray(ins.color) ? ins.color.slice() : null,
                                      alpha: ins.alpha === null || ins.alpha === undefined ? 1 : Number(ins.alpha),
                                      mode: ins.mode === "add" || ins.mode === "mix" ? ins.mode : "mul",
                                      mul: Array.isArray(ins.mul) ? ins.mul.slice() : null,
                                      hold: Number(ins.hold) || 0,
                                      secs: Number(ins.secs) || 0};
            }
            return {type: "paint", target: target, color: ins.color || null,
                    alpha: Number(ins.alpha) || 0,
                    mode: ins.mode === "add" || ins.mode === "mix" ? ins.mode : "mul",
                    mul: Array.isArray(ins.mul) ? ins.mul.slice() : null,
                    hold: Number(ins.hold) || 0,
                    secs: Number(ins.secs) || 0};
          }
          case "tint": {
            // P461：全屏调色层，与桌面端 runtime 同一套字段，状态进存档
            const t = {gray: Number(ins.gray) || 0,
                       color: Array.isArray(ins.color) ? ins.color.slice() : null,
                       alpha: Number(ins.alpha) || 0,
                       secs: Number(ins.secs) || 0};
            state.tint = t;
            return {type: "tint", gray: t.gray, color: t.color, alpha: t.alpha, secs: t.secs};
          }
          case "blur": {
            // P473：镜头模糊，与桌面端 runtime 同一套字段，状态进存档
            const b = {strength: Number(ins.strength) || 0, secs: Number(ins.secs) || 0};
            state.blur = b;
            return {type: "blur", strength: b.strength, secs: b.secs};
          }
          case "glow": {
            // P475：叠光，与桌面端 runtime 同一套字段，状态进存档
            const g = {strength: Number(ins.strength) || 0,
                       color: ins.color || null, secs: Number(ins.secs) || 0};
            state.glow = g;
            return {type: "glow", strength: g.strength, color: g.color, secs: g.secs};
          }
          case "vfx": {
            // P481：画面特效（噪点 / 旋转模糊），与桌面 runtime 同字段，状态进存档
            state.vfx = ins.kind
              ? {kind: ins.kind, strength: Number(ins.strength) || 0, secs: Number(ins.secs) || 0}
              : null;
            return {type: "vfx", kind: ins.kind, strength: Number(ins.strength) || 0,
                    secs: Number(ins.secs) || 0};
          }
          case "camera": {
            // 与桌面端 runtime 同一套语义：zoom 的终值持久（进存档），pan/shake 是瞬时的
            const kind = ins.kind || "";
            const args = (ins.args || []).slice();
            if (kind === "zoom") state.cameraZoom = Number(args[1]) || 1;
            else if (kind === "reset") state.cameraZoom = 1;
            return {type: "camera", kind: kind, args: args};
          }
          case "video": {
            // 帧序列背景（images/videos/名字_001.png 起连续编号），fps 缺省 24。
            // P131：真视频文件那条路。`file` 为真 = 这段不是帧序列，播放器走 <video> 解码。
            // P357：两套解析器的 IR 键名已对齐成 movie_file；这里仍兼容旧 JS 的 file，
            // 避免旧单文件包/旧存档拿不到真视频开关。
            const fpsRaw = Number(ins.fps);
            const isFile = ins.file === true || ins.movie_file === true;
            state.video = {name: ins.name || "",
                           fps: fpsRaw > 0 ? fpsRaw : 24,
                           file: isFile,
                           loop: ins.loop !== false,
                           mute: ins.mute === true,
                           t0: nowMs()};
            return {type: "video", name: state.video.name, fps: state.video.fps,
                    file: isFile, loop: state.video.loop, mute: state.video.mute};
          }
          case "fg": {
            // 前景贴图：@fg 无 / reset 清掉；否则整条替换（和桌面端 runtime 一致）
            const fgName = String(ins.name || "");
            if (ins.reset || fgName === "无" || fgName === "none") state.fg = null;
            else {
              state.fg = {name: ins.name || "", x: Number(ins.x) || 0,
                          y: Number(ins.y) || 0,
                          alpha: ins.alpha === undefined || ins.alpha === null
                            ? 1 : Number(ins.alpha)};
            }
            return {type: "fg", fg: state.fg ? Object.assign({}, state.fg) : null};
          }
          case "ui": {
            // P480：UI 贴图层。坐标是 1920×1080 设计像素（原点左上，x/y 为图心），
            // 和桌面端 @ui 完全同口径；透明与淡入交给 @paint ui_img。
            if (ins.reset) state.ui = null;
            else {
              state.ui = {
                name: ins.name || "",
                x: Number(ins.x) || 0,
                y: Number(ins.y) || 0,
                scale: ins.scale === undefined || ins.scale === null ? 1 : Number(ins.scale),
                alpha: ins.alpha === undefined || ins.alpha === null ? 1 : Number(ins.alpha),
                secs: Number(ins.secs) || 0,
                t0: nowMs(),
              };
            }
            return {type: "ui", ui: state.ui ? Object.assign({}, state.ui) : null};
          }
          case "anim": {
            // 立绘参数补间：起点缺省时接着上一次的终点（桌面端 Timeline 也是这么接的）
            const ch = ins.char || "";
            const p = ins.param || "x";
            const toRaw = Number(ins.to);
            const to = isNaN(toRaw) ? 0 : toRaw;
            const secs = Math.max(0, Number(ins.secs) || 0);
            const rec = state.anim[ch] || (state.anim[ch] = {});
            const prev = rec[p];
            let from;
            if (ins.from === undefined || ins.from === null) {
              from = prev ? prev.to : (ANIM_DEF[p] === undefined ? 0 : ANIM_DEF[p]);
            } else {
              const f = Number(ins.from);
              from = isNaN(f) ? 0 : f;
            }
            rec[p] = {from: from, to: to, secs: secs, ease: ins.ease || "linear", t0: nowMs()};
            return {type: "anim", char: ch, param: p, from: from, to: to, secs: secs,
                    ease: ins.ease || "linear"};
          }
          case "minigame": {
            // P290 最小运行时 + 最小沙箱：演到这一行停住，吐卡事件；
            // 记录分流在会话结果出来后由 applyMinigameRecord 落盘（玩完记 played，
            // 跳过/失败/超时记 skipped）。不做变量回传 / 结果写变量 / 多参数。
            const name = String(ins.name || "");
            const line = Number(ins.line) || 0;
            const r = resolveMinigame(name, pack);
            const entry = r.entry ? String(r.entry.entry || "") : "";
            // P294：单文件成品 / 编辑器试玩里没有「旁边的 html 文件」，入口 html 已内联在
            // config.minigames[名].html 里；播放器有 html 就用 srcdoc，别去 src 相对路径找死
            const html = r.entry ? String(r.entry.html || "") : "";
            return {type: "minigame", name: name, title: r.title, line: line,
                    registered: r.registered, label: minigameCardLabel(name, pack),
                    entry: entry, html: html, sandbox: MINIGAME_SANDBOX,
                    timeoutMs: MINIGAME_TIMEOUT_MS, doneType: MINIGAME_DONE_TYPE};
          }
          case "end":
            state.ended = true;
            return {type: "end", final: true};
          default:
            record("暂不支持的指令：" + op);
            continue;
        }
      }
      record("执行步数超限，剧本可能有死循环");
      state.ended = true;
      return {type: "end", final: true, error: true};
    }

    function choose(index) {
      if (!state.choice) return null;
      const opts = state.choice;
      const opt = opts[index];
      state.choice = null;
      if (!opt) return null;
      if (opt.target) {
        if (!jumpTo(opt.target)) { state.ended = true; return {type: "end", final: true}; }
      }
      return {type: "chosen", text: opt.text, target: opt.target || ""};
    }

    /* 会话结果落盘：玩完记 minigamePlayed，跳过 / 失败 / 超时记 minigameSkipped，
       两份清单不混。按 name+line 去重，读档重放不重复记。 */
    function applyMinigameRecord(session) {
      if (!session || !session.record) return;
      const base = {name: session.name, title: session.title, line: session.line,
                    registered: session.registered};
      if (session.resultSave !== undefined) state.minigameSave[base.name] = session.resultSave;
      if (session.record.kind === "played") {
        if (!state.minigamePlayed.some((x) => x.name === base.name && x.line === base.line)) {
          state.minigamePlayed.push(Object.assign({}, base, {kind: "played"}));
        }
      } else {
        if (!state.minigameSkipped.some((x) => x.name === base.name && x.line === base.line)) {
          state.minigameSkipped.push(Object.assign({}, base, {kind: "skipped",
            reason: session.record.reason || "manual"}));
        }
      }
    }

    /* P294：把会话收到的小游戏结果写进作品变量（过白名单，见 applyVarsFromMinigame）。
       返回 {applied, rejected}，调用层打印一行日志就能看见哪些被拒了。 */
    function applyMinigameVars(raw) {
      return applyVarsFromMinigame(state.vars, raw);
    }

    function save() {
      // @anim 只存终值：补间过程不重放，读档直接落到结果画面（和桌面端一致）
      const finals = {};
      for (const c in state.anim) {
        const d = finals[c] = {};
        for (const p in state.anim[c]) d[p] = state.anim[c][p].to;
      }
      // P105：pc 之前写的是 state.pc —— 那个字段从来没更新过，永远是 undefined，
      // 于是 JSON 里没有 pc，读档一律从第 0 条指令重来，玩家读的是"开头"不是"存档点"。
      // frame.pc 在取指令时先取后自增，所以它指向**下一条**；这里存 -1 让读档重放
      // 存档当时显示的那一句，而不是悄悄跳到下一句。
      return JSON.stringify({pc: Math.max(0, frame.pc - 1), vars: state.vars, bg: state.bg,
                             cg: state.cg, music: state.music,
                             cameraZoom: state.cameraZoom, fg: state.fg, ui: state.ui,
                             vfx: state.vfx,
                             video: state.video ? {name: state.video.name,
                                                   fps: state.video.fps,
                                                   // P131：真视频的开关也要进存档，否则读档会把
                                                   // 一段 mp4 当成帧序列去找连号 PNG，画面直接黑
                                                   file: state.video.file === true,
                                                   loop: state.video.loop !== false,
                                                   mute: state.video.mute === true} : null,
                             animFinal: finals,
                             sprites: state.sprites, ended: state.ended,
                             minigameSkipped: state.minigameSkipped,
                             minigamePlayed: state.minigamePlayed, minigameSave: state.minigameSave,
                             framePc: frame.pc, frameRoot: frame.root});
    }

    function load(json) {
      try {
        const s = typeof json === "string" ? JSON.parse(json) : json;
        state.vars = s.vars || {};
        state.bg = s.bg || "";
        state.cg = s.cg || "";
        state.music = s.music || "";
        state.cameraZoom = Number(s.cameraZoom) || 1;
        state.fg = s.fg || null;
        // P480：老存档没有 ui 字段，就是没在放 UI 图层；secs 读档后不再补，直接落最终值
        state.ui = s.ui ? {name: s.ui.name || "", x: Number(s.ui.x) || 0,
                           y: Number(s.ui.y) || 0,
                           scale: s.ui.scale === undefined ? 1 : Number(s.ui.scale) || 1,
                           alpha: s.ui.alpha === undefined ? 1 : Number(s.ui.alpha),
                           secs: 0, t0: 0} : null;
        // P481：老存档没有 vfx 字段 = 没开特效；读档后不重播淡变，直接落最终强度
        state.vfx = s.vfx && s.vfx.kind
          ? {kind: s.vfx.kind, strength: Number(s.vfx.strength) || 0, secs: 0}
          : null;
        // 老存档没有这三个字段：file 缺省 false 就是帧序列，loop 缺省 true，和改之前的行为一致
        state.video = s.video ? {name: s.video.name || "",
                                 fps: Number(s.video.fps) || 24,
                                 file: s.video.file === true,
                                 loop: s.video.loop !== false,
                                 mute: s.video.mute === true,
                                 t0: nowMs()} : null;
        state.anim = {};
        const finals = s.animFinal || {};
        for (const c in finals) {
          const d = state.anim[c] = {};
          for (const p in finals[c]) {
            const v = Number(finals[c][p]) || 0;
            d[p] = {from: v, to: v, secs: 0, t0: 0};
          }
        }
        state.sprites = s.sprites || [];
        state.ended = !!s.ended;
        state.minigameSkipped = Array.isArray(s.minigameSkipped) ? s.minigameSkipped : [];
        state.minigamePlayed = Array.isArray(s.minigamePlayed) ? s.minigamePlayed : [];
        state.minigameSave = (s.minigameSave && typeof s.minigameSave === "object"
          && !Array.isArray(s.minigameSave)) ? s.minigameSave : {};
        frame = {ins: instrs, pc: Math.max(0, Number(s.pc) || 0), root: true};
        state.choice = null;
        return true;
      } catch (e) {
        record("存档读取失败：" + e.message);
        return false;
      }
    }

    function restart(atLabel) {
      state.vars = {};
      state.bg = "";
      state.cg = "";
      state.music = "";
      state.cameraZoom = 1;
      state.fg = null;
      state.ui = null;    // P480：重开/换章要清掉 UI 贴图层，否则上一幕的图标糊在画面上
    state.vfx = null;   // P481：特效同理，重开不能带着上一幕的颗粒
      state.video = null;
      state.anim = {};
      state.sprites = [];
      state.ended = false;
      state.choice = null;
      state.warnings = [];
      state.minigameSkipped = [];
      state.minigamePlayed = [];
      state.minigameSave = {};
      frame = {ins: instrs, pc: 0, root: true};
      if (atLabel) jumpTo(atLabel);
    }

    return {
      next: next,
      choose: choose,
      save: save,
      load: load,
      restart: restart,
      applyMinigameRecord: applyMinigameRecord,
      applyMinigameVars: applyMinigameVars,
      minigameInitVars: function () { return minigameInitVars(state.vars); },
      minigameSave: function (name) { return state.minigameSave[String(name || "")] || null; },
      labels: labels,
      characters: chars,
      state: state,
    };
  }

  /* P465：台词富文本。与桌面端 engine/richtext.py 同口径：
     花括号 `{b}` 与尖括号 `<b>` 两种写法等价，支持 b / i / color / size，
     `{{` `}}` 转义成字面花括号，未闭合在句尾自动闭合，不认识的标签原样保留。
     纯函数、不碰 DOM，播放器和 node 对拍都用它。 */
  const RICH_BRACE = /\{(\/?)(b|i|color|size)(=[^}]*)?\}/g;
  const RICH_ANGLE = /<(\/?)(b|i|color|size)(=[^>]*)?>/g;

  function richMatches(text) {
    const found = [];
    for (const rx of [RICH_BRACE, RICH_ANGLE]) {
      rx.lastIndex = 0;
      let m;
      while ((m = rx.exec(text)) !== null) found.push(m);
    }
    found.sort(function (a, b) { return a.index - b.index; });
    return found;
  }

  function parseRich(text) {
    const src = String(text == null ? "" : text)
      .replace(/\{\{/g, "\u0000").replace(/\}\}/g, "\u0001");
    const segs = [];
    let bold = false, italic = false, color = null, size = null;
    const stacks = {b: [], i: [], color: [], size: []};
    const restore = function (s) {
      return s.replace(/\u0000/g, "{").replace(/\u0001/g, "}");
    };
    let pos = 0;
    for (const m of richMatches(src)) {
      if (m.index > pos) {
        segs.push({text: restore(src.slice(pos, m.index)),
                   bold: bold, italic: italic, color: color, size: size});
      }
      const closing = m[1] === "/";
      const name = m[2];
      const argRaw = m[3] || "";
      const arg = argRaw ? argRaw.slice(1).trim() : "";
      let literal = false;
      if (!closing) {
        if (name === "size") {
          const n = parseInt(arg, 10);
          if (!isFinite(n) || n < 8 || n > 128) literal = true;
          else { stacks.size.push(size); size = n; }
        } else if (name === "color") {
          if (!arg) literal = true;
          else { stacks.color.push(color); color = arg; }
        } else if (name === "b") {
          stacks.b.push(bold); bold = true;
        } else {
          stacks.i.push(italic); italic = true;
        }
      } else if (arg) {
        literal = true;
      } else if (stacks[name].length) {
        const prev = stacks[name].pop();
        if (name === "b") bold = prev;
        else if (name === "i") italic = prev;
        else if (name === "color") color = prev;
        else size = prev;
      } else {
        literal = true;
      }
      if (literal) {
        segs.push({text: restore(m[0]),
                   bold: bold, italic: italic, color: color, size: size});
      }
      pos = m.index + m[0].length;
    }
    if (pos < src.length) {
      segs.push({text: restore(src.slice(pos)),
                 bold: bold, italic: italic, color: color, size: size});
    }
    return segs.filter(function (s) { return s.text; });
  }

  function stripRich(text) {
    return parseRich(text).map(function (s) { return s.text; }).join("");
  }

  /* 把「折好的纯文本行」与「带样式的片段」映射成逐行逐段，供 canvas 逐段绘制。
     返回 [[{text, style}...], ...]，行数与 lines 一致；不改变折行结果。 */
  function richLines(text, lines) {
    const chars = [];
    for (const seg of parseRich(text)) {
      for (const ch of seg.text) chars.push(seg);
    }
    const out = [];
    let idx = 0;
    for (const line of lines) {
      const row = [];
      for (const ch of line) {
        const st = chars[idx] || {bold: false, italic: false, color: null, size: null};
        idx += 1;
        const last = row[row.length - 1];
        if (last && last.bold === st.bold && last.italic === st.italic
            && last.color === st.color && last.size === st.size) {
          last.text += ch;
        } else {
          row.push({text: ch, bold: st.bold, italic: st.italic,
                    color: st.color, size: st.size});
        }
      }
      out.push(row);
    }
    return out;
  }

  const api = {createVM: createVM, interpolate: interpolate, compare: compare,
               parseRich: parseRich, stripRich: stripRich, richLines: richLines,
               resolveMinigame: resolveMinigame, minigameCardLabel: minigameCardLabel,
               createMinigameSession: createMinigameSession,
               applyVarsFromMinigame: applyVarsFromMinigame,
               minigameInitVars: minigameInitVars,
               MINIGAME_SANDBOX: MINIGAME_SANDBOX,
               MINIGAME_DONE_TYPE: MINIGAME_DONE_TYPE,
               MINIGAME_TIMEOUT_MS: MINIGAME_TIMEOUT_MS,
               MINIGAME_FAIL_TEXT: MINIGAME_FAIL_TEXT,
               MINIGAME_TIMEOUT_TEXT: MINIGAME_TIMEOUT_TEXT};
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.MyonlCore = api;
})(typeof globalThis !== "undefined" ? globalThis : this);