/* MYONL 播放器：canvas 渲染 + 触控推进，竖屏/横屏自适应。
 *
 * 和桌面端的关系：桌面引擎（pygame）仍是一等公民，作者在桌面编辑器里写剧本、
 * 调 UI；这里只负责"把它放到手机上"。视觉参数**读同一份 pack.json 的 config**
 * （主题色、对话框几何、P53 皮肤键），不是另造一套。
 *
 * 转屏：监听 resize / orientationchange，重算逻辑画布（web/myonl-layout.js），
 * 重排当前台词；正在打字的进度按比例保留，不会跳字也不会重播。
 */
(function () {
  "use strict";

  const CORE = window.MyonlCore;
  const LAYOUT = window.MyonlLayout;
  if (!CORE || !LAYOUT) {
    document.body.innerHTML = "<p style='color:#fff;font:16px sans-serif'>播放器脚本没加载全（myonl-core.js / myonl-layout.js）</p>";
    return;
  }

  const canvas = document.getElementById("game");
  const ctx = canvas.getContext("2d");
  // P325：手机端插件改成 JS 注册表 —— 桌面 Python 插件跑不了，但同一个 @plug 名字
  // 只要有人用 MYONLRegisterPlugin 注册过就能演；没注册就提示一次后继续，不再把整条剧本退回。
  window.MYONLPlugins = window.MYONLPlugins || {};
  window.MYONLRegisterPlugin = function (name, fn) {
    if (name && typeof fn === "function") window.MYONLPlugins[String(name)] = fn;
  };
  // 手机上不给浏览器留手势权：默认状态下按住拖动会触发浏览器的滚动/回弹/双击缩放，
  // 表现是"我按住想长按出菜单，结果页面自己上下抖了"。这里把画布上的默认手势全关掉，
  // 点击/长按/滑动交给下面的 pointerdown-pointerup 判定自己处理。
  canvas.style.touchAction = "none";
  canvas.style.webkitUserSelect = "none";
  const FACE = '"PingFang SC", "Source Han Sans SC", "Microsoft YaHei", system-ui, sans-serif';
  const BASE_CPS = 32;                // 打字机基准：字/秒（设置里可调）

  // 玩家设置（本机 localStorage，与游戏无关）：文字速度 / 字号 / 音量 / 自动翻页 / 画质 / 快进 /
  // 画面方向 / 对话框样式（P101：经典 · 悬浮 · 极简，见 dlgStyle()）
  const PREF = {speed: 1, text: 1, vol: 0.7, auto: 0, quality: 1, skip: 0, orient: "auto", dlg: 1, read: "dark"};
  // P255：作品自己定的画面方向（工程 config 的 orientation → 打包时写进 meta）。
  // 这是「对游戏的限制」，玩家的「画面方向」偏好只能在它允许的范围里换：
  // 作品说只竖屏，玩家选横屏就不该真的按横版布局画 —— 否则画面被压成一条，
  // 同时又被"请竖过来"的提示盖着，两套说法打架。
  const LOCK_ORIENT = (function () {
    const m = document.querySelector('meta[name="myonl-orientation"]');
    const v = m ? String(m.content || "").trim() : "";
    return (v === "portrait" || v === "landscape") ? v : "auto";
  })();
  const PREF_KEY = "myonl:v2:prefs";   // P85：带版本，旧键由 loadPrefs 迁移
  let helpSeen = false;                 // 首次引导标记：跟设置一起存（以前是裸键）
  let setupDone = false;                // 首启配置询问问过没有：问过就不再拦人
  const UI = {open: false, view: "menu", rects: [], t0: 0, logPage: 0};
  let pack = null;
  let FOCAL = {};          // 构图锚点：{背景名: [x, y]}，0 贴左/上、0.5 居中
  let vm = null;
  // P290 最小沙箱 DOM：overlay 容器 / iframe / 跳过按钮 / 超时句柄（会话状态机在 core）
  let mgOverlay = null, mgFrame = null, mgTimer = null;
  let mgTitleEl = null, mgExitBtn = null, mgBody = null;   // P295 全屏外壳的三块
  const assets = {};
  let L = LAYOUT.layoutFor(window.innerWidth, window.innerHeight);

  // P64：镜头。@camera 在桌面端早就有，手机端之前直接进 unsupported。
  // 语义对齐桌面 runtime：zoom 的终值是持久状态（进存档），pan/shake 是瞬时演出。
  const cam = {
    zoom: 1, zoomFrom: 1, zoomTo: 1, zoomT0: 0, zoomDur: 0,
    panX: 0, panY: 0, panFromX: 0, panFromY: 0, panToX: 0, panToY: 0,
    panT0: 0, panDur: 0,
    shakeUntil: 0, shakeAmp: 0, sx: 0, sy: 0,
  };
  const ZOOM_MS = 620;

  function applyCamera(kind, args) {
    const t = performance.now();
    const a0 = args && args[0];
    const a1 = args && args[1];
    if (kind === "zoom") {
      // 从"当前实际缩放"补间到目标：连续两条 zoom 不会跳变
      cam.zoomFrom = cam.zoom; cam.zoomTo = Number(a1) || 1;
      cam.zoomT0 = t; cam.zoomDur = ZOOM_MS;
    } else if (kind === "place") {   // P472 绝对机位：x/y 画幅比例，zoom 目标缩放
      const secs = Math.max(0.2, Number(args[3]) || 0.6);
      const px = Number(a0) || 0, py = Number(args[1]) || 0, cover = 1 + 2 * Math.max(Math.abs(px), Math.abs(py));
      cam.panFromX = cam.panX; cam.panFromY = cam.panY; cam.panT0 = t; cam.panDur = secs * 1000;
      cam.panToX = px * L.viewW; cam.panToY = py * L.viewH;
      cam.zoomFrom = cam.zoom; cam.zoomTo = (Number(a1) || 1) * cover; cam.zoomT0 = t; cam.zoomDur = secs * 1000;
    } else if (kind === "pan") {
      const dir = String(a0 || "");
      const secs = Math.max(0.2, Number(a1) || 1);
      const dist = Math.min(L.viewW, L.viewH) * 0.14;
      let tx = cam.panX;
      let ty = cam.panY;
      if (dir === "左") tx -= dist;
      else if (dir === "右") tx += dist;
      else if (dir === "上") ty -= dist;
      else if (dir === "下") ty += dist;
      cam.panFromX = cam.panX; cam.panFromY = cam.panY;
      cam.panToX = tx; cam.panToY = ty;
      cam.panT0 = t; cam.panDur = secs * 1000;
    } else if (kind === "shake") {
      const secs = Math.max(0.1, Number(a0) || 0.5);
      const amp = Math.abs(Number(a1) || 12);
      cam.shakeUntil = t + secs * 1000;
      cam.shakeAmp = Math.min(amp, Math.min(L.viewW, L.viewH) * 0.12);
    } else if (kind === "reset") {
      const secs = Math.max(0.2, Number(a0) || 0.6);
      cam.zoomFrom = cam.zoom; cam.zoomTo = 1; cam.zoomT0 = t; cam.zoomDur = secs * 1000;
      cam.panFromX = cam.panX; cam.panFromY = cam.panY;
      cam.panToX = 0; cam.panToY = 0; cam.panT0 = t; cam.panDur = secs * 1000;
    }
  }

  function easeInOut(p) {
    return p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
  }

  function updateCam(t) {
    if (cam.zoomDur > 0) {
      const p = Math.min(1, (t - cam.zoomT0) / cam.zoomDur);
      cam.zoom = cam.zoomFrom + (cam.zoomTo - cam.zoomFrom) * easeInOut(p);
      if (p >= 1) { cam.zoom = cam.zoomTo; cam.zoomDur = 0; }
    }
    if (cam.panDur > 0) {
      const p = Math.min(1, (t - cam.panT0) / cam.panDur);
      const e = easeInOut(p);
      cam.panX = cam.panFromX + (cam.panToX - cam.panFromX) * e;
      cam.panY = cam.panFromY + (cam.panToY - cam.panFromY) * e;
      if (p >= 1) { cam.panX = cam.panToX; cam.panY = cam.panToY; cam.panDur = 0; }
    }
    cam.sx = 0;
    cam.sy = 0;
    if (t < cam.shakeUntil) {
      const left = (cam.shakeUntil - t) / 1000;
      const decay = Math.min(1, left * 1.6);       // 尾巴渐弱，别戛然而止
      cam.sx = (Math.random() * 2 - 1) * cam.shakeAmp * decay;
      cam.sy = (Math.random() * 2 - 1) * cam.shakeAmp * decay;
    }
  }

  // 平移/抖动会把画面推到画布外，所以底图要按偏移量多铺一点，别露黑边
  function sceneMargin() {
    const offX = (Math.abs(cam.panX) + Math.abs(cam.sx)) * 2 / L.viewW;
    const offY = (Math.abs(cam.panY) + Math.abs(cam.sy)) * 2 / L.viewH;
    const out = Math.max(1 + offX, 1 + offY) * 1.02;
    const z = cam.zoom > 0 ? cam.zoom : 1;
    return out / Math.min(1, z);
  }

  const state = {
    scene: "title",        // title | game | ending
    titleT0: 0,            // P336：标题页入场动画起点（0 = 下一帧记时）
    titleRects: [],        // 标题页右上「设置 / 读档 / 退出」命中区
    say: null,
    lines: [],
    fadeFromBg: "",        // P64：背景/CCG 交叉淡入的前一张
    fadeT0: 0,
    fadeDur: 0,
    typeStart: 0,          // 本次打字开始的时间
    typedBefore: 0,        // 转屏前已显示的字数（重排后按比例续上）
    choice: null,
    choiceRects: [],
    minigame: null,        // P290：卡点会话（core createMinigameSession）；null = 没卡
    minigameRects: [],     // 卡面按钮命中区 [{id,x,y,w,h}]
    mgToast: null,         // P295：小游戏结果的一行提示 {text,t0,dur}
    bg: "",
    cg: "",                // P63：全屏 CG 名（空 = 没在放）
    sprites: [],
    fg: null,              // P73：@fg 前景贴图
    tint: null,            // P461：@tint 全屏调色层 {gray,color,alpha,secs,from,t0}
    blur: null,            // P473：@blur 镜头模糊 {strength,secs,from,t0}
    glow: null,            // P475：@glow 叠光 {strength,color,secs,from,t0}
    anim: {},              // P73：@anim 补间（逐参数插值，绘制时才取当前值）
    video: null,           // P73：@video 帧序列背景
    trans: null,           // P73：@transition 待用于下一张背景
    transMode: "dissolve", // 正在播的转场方式
    transDir: "左",
    chapter: null,         // P73：@chapter 章节卡 {title, until}
    boxHidden: false,      // P470：@box hide/show 收起的对话框
    boxUntil: 0,           // P470：带 secs 的 hide 到点自动放回
    waitUntil: 0,
    ended: false,
    continueRect: null,
    exitRect: null,        // 被编辑器内嵌试玩时的「退出试玩」，单独发布时不出现
    setup: null,           // 首启配置询问（null = 不在向导里）
    error: "",
  };

  // 底部安全区（全面屏手势条 / 刘海屏）：canvas 读不到 env()，用一个零尺寸探针量。
  // 量不到就当 0 —— 普通屏上这个值本来就该是 0，不会改变原有排版。
  let safeProbe = null;
  function safeBottomCss() {
    try {
      if (!safeProbe) {
        safeProbe = document.createElement("div");
        safeProbe.style.cssText =
          "position:fixed;left:0;bottom:0;width:0;height:0;padding-top:env(safe-area-inset-top,0px);" +
          "padding-bottom:env(safe-area-inset-bottom,0px);pointer-events:none;visibility:hidden;z-index:-1";
        document.body.appendChild(safeProbe);
      }
      const v = parseFloat(getComputedStyle(safeProbe).paddingBottom);
      return Number.isFinite(v) && v > 0 ? v : 0;
    } catch (e) { return 0; }
  }

  function safeTopCss() {
    try {
      if (!safeProbe) safeBottomCss();
      if (!safeProbe) return 0;
      const v = parseFloat(getComputedStyle(safeProbe).paddingTop);
      return Number.isFinite(v) && v > 0 ? v : 0;
    } catch (e) { return 0; }
  }

  // ---------- 画布尺寸 ----------
  function fit() {
    // P84：方向可以手选（设置里「画面方向：自动 / 竖屏 / 横屏」）。
    // 强制横屏时把窗口宽高对调再算布局 —— 布局本身是等比 letterbox（#stage flex 居中），
    // 所以画布会自己变成竖持手机里的一段横屏画面，上下是黑边，跟播放器放横视频一样。
    // P255：作品限定了方向就认作品的，玩家偏好只在没限定时生效。
    const force = LOCK_ORIENT !== "auto" ? LOCK_ORIENT : (PREF.orient || "auto");
    let lw = window.innerWidth;
    let lh = window.innerHeight;
    if (force === "landscape" && lw < lh) { const t = lw; lw = lh; lh = t; }
    else if (force === "portrait" && lw > lh) { const t = lw; lw = lh; lh = t; }
    // P130：把底部安全区交给布局 —— 原来面板贴底不留位，全面屏手势条正好压住最后一行选项。
    // 强制横屏时手势条在侧边，底部那一条仍按竖持算，所以只有竖屏才让位。
    L = LAYOUT.layoutFor(lw, lh, {safeBottom: lh >= lw ? safeBottomCss() : 0});
    applyTextScale();
    // 渲染分辨率：高 DPR 手机（2~3x）按原样画会烧 GPU，弱机直接掉帧。
    // 画质档位乘在 DPR 上，画布逻辑尺寸不变，只是重采样少一点。
    const q = PREF.quality === undefined ? 1 : PREF.quality;
    const dpr = Math.max(0.6, Math.min(3, (window.devicePixelRatio || 1) * q));
    const sw = window.innerWidth;
    const sh = window.innerHeight;
    const scale = Math.min(sw / L.viewW, sh / L.viewH);
    const cssW = Math.max(1, Math.floor(L.viewW * scale));
    const cssH = Math.max(1, Math.floor(L.viewH * scale));
    canvas.style.width = cssW + "px";
    canvas.style.height = cssH + "px";
    canvas.width = Math.floor(cssW * dpr);
    canvas.height = Math.floor(cssH * dpr);
    ctx.setTransform(canvas.width / L.viewW, 0, 0, canvas.height / L.viewH, 0, 0);
    ctx.imageSmoothingQuality = "high";
    rewrap();
  }

  function rewrap() {
    if (!state.say) return;
    const before = typedCount();
    ctx.font = `${L.fs}px ${FACE}`;
    state.lines = wrap(CORE.stripRich(state.say.text || ""), L.textW);
    const total = totalChars(state.lines);
    state.typedBefore = Math.min(before, total);
    state.typeStart = performance.now();
    // 让续显从"已显示的位置"接着走，而不是从头再来
    state.typeStart -= (state.typedBefore / cps()) * 1000;
  }

  window.addEventListener("resize", fit);
  window.addEventListener("orientationchange", () => setTimeout(fit, 120));

  // 转屏（resize / orientationchange）后重排画布。帧序列视频的进度基准是 t0，
  // 转屏只改布局、不该让画面从头跳；这里把已播帧的进度折算成新的 t0，保持帧号连续。
  // 真视频（file=）由 <video> 自己维护 currentTime，不依赖这个时钟，不动它。
  function relayoutVideoClock() {
    const v = state.video;
    if (!v || v.file || !(v.fps > 0)) return;
    const now = performance.now();
    const len = (pack && pack.videos && pack.videos[v.name]) || [];
    if (!len.length) { v.t0 = now; return; }
    const raw = Math.floor(((now - (v.t0 || 0)) / 1000) * v.fps);
    const idx = ((raw % len.length) + len.length) % len.length;
    // 新 t0：让当前帧号 idx 在新时钟下仍是当前帧，进度不跳变。
    v.t0 = now - (idx / v.fps) * 1000;
  }
  window.addEventListener("resize", relayoutVideoClock);
  window.addEventListener("orientationchange", () => setTimeout(relayoutVideoClock, 120));

  // ---------- 视觉参数（读项目 config，缺省回落） ----------
  function cfg(path, dflt) {
    let node = (pack && pack.config) || {};
    for (const key of path.split(".")) {
      if (node && typeof node === "object" && key in node) node = node[key];
      else return dflt;
    }
    return node === undefined ? dflt : node;
  }
  function rgb(arr, dflt) {
    return Array.isArray(arr) && arr.length >= 3
      ? `rgb(${arr[0]},${arr[1]},${arr[2]})`
      : dflt;
  }
  // 皮肤色值两种写法都认：默认板给 [r,g,b]，模板给 #rrggbb；都不是就回落 dflt。
  function colorOf(val, dflt) {
    if (Array.isArray(val) && val.length >= 3) return `rgb(${val[0]},${val[1]},${val[2]})`;
    if (typeof val === "string" && /^#[0-9a-f]{6}$/i.test(val.trim())) return val.trim();
    return dflt;
  }

  /* P519：界面字号的 CSS 下限。
     逻辑 fs 是按"短边恒 1080"倒推的，桌面 1440 宽时只有 22 —— 菜单项按 0.62 倍算
     只剩 11 CSS，整片糊成小字；手机上同样只有 11 CSS，手指点得中、眼睛看不清。
     所有"给人读的界面字"统一过这一道：ratio 是原来的比例，minCss 是落到屏上的下限。 */
  function uiPx(css) { return Math.round(css / Math.max(0.2, L.scale)); }
  function uiText(ratio, minCss) {
    return Math.max(Math.round(L.fs * ratio), uiPx(minCss));
  }

  // P296：系统外壳（菜单 / 设置 / 小游戏卡 / 全屏小游戏外壳）统一走中性灰阶 ——
  // 参考 VSCode 的实际用法：底色是灰阶层级，蓝只做一处强调，不用它铺满按钮。
  // 这一组只给"系统自己画的东西"；作品主题色（theme.primary）仍然只管内容层（名牌 / 选项）。
  const SYS = {bg: "#1e1e1e", panel: "#252526", raised: "#2d2d30", line: "#3c3c3c",
               ink: "#e6e6e6", sub: "#9d9d9d", dim: "#6e6e6e", accent: "#0e639c"};

  function visual() {
    const dlg = cfg("dialogue.default", {}) || {};
    const light = PREF.read === "light";
    // P485：与桌面 dialog_skin 同源 —— dialogue.default 的 panel / fg 优先；浅底要翻深色，否则白上白
    const paint = /^#[0-9a-f]{6}$/i.test(dlg.panel || "") ? dlg.panel : "";
    const ink = /^#[0-9a-f]{6}$/i.test(dlg.fg || "") ? dlg.fg : "";
    const pale = !!paint && (parseInt(paint.substr(1, 2), 16) * 299
      + parseInt(paint.substr(3, 2), 16) * 587 + parseInt(paint.substr(5, 2), 16) * 114) / 1000 > 140;
    // P495：原来手机上给不透明度硬加 +0.22，219/255 的「半透白」被拉成 1.0，
    // 模板写的 0.86 在手机端等于没写（桌面能看到背景、手机是一块死白）。
    // 改成把「离全不透明还差的那段」补 22%：0.59→0.68、0.86→0.89，既保可读又不糊掉场景。
    const _ba = Math.max(0, Math.min(1, (dlg.bg_alpha || 176) / 255));
    const acc = light ? "#2456b0" : colorOf(cfg("theme.primary", null), "#0e639c");
    const face = accentFaces(acc, pale);
    return {
      surface: light ? "#f5f0e5" : colorOf(cfg("theme.surface", null), "#14161f"),
      textColor: ink || (paint ? (pale ? "#1a1a1a" : "#f4f6ff")
        : (light ? "#211d17" : colorOf(cfg("colors.dialog_fg", null), "#f4f6ff"))),
      panelPale: !!pale,
      panelTint: paint,
      // P494：模板字段——描边色（空=不画）与名字色（空=按面板深浅）
      border: /^#[0-9a-f]{6}$/i.test(dlg.border || "") ? dlg.border : "",
      nameColor: /^#[0-9a-f]{6}$/i.test(dlg.name_color || "") ? dlg.name_color : "",
      nameChip: !!dlg.name_chip,   // P495：和桌面端同一条键，关着就只画一行字
      accent: acc,
      // P520：主色派生三支 —— 面（填充）/ 字（同色相提亮或压深）/ 淡底（选中块、芯片）
      accentFill: face.fill,
      accentInk: face.ink,
      accentSoft: hexA(face.fill, pale ? 0.18 : 0.28),
      // 菜单/浮层自身的深浅跟作品皮肤走：浅皮浅底深字，深皮深底浅字，不再写死近黑大板。
      menuPale: pale,
      menuPanel: pale ? colorOf(cfg("theme.surface", null), "#eff3f4") : "#14161f",
      menuText: pale ? "#101418" : "#f4f6ff",
      menuSub: pale ? "#5d6b6b" : "rgba(240,244,255,.72)",
      selBg: colorOf(cfg("colors.selected_bg", null), pale ? "#d6e3e3" : hexA(face.fill, 0.26)),
      selFg: colorOf(cfg("colors.selected_fg", null), pale ? "#0b1010" : "#eaf1ff"),
      selBorder: colorOf(cfg("colors.selected_border", null), face.fill),
      // 浮层内部卡片（存档格 / 分段控件 / 分隔线）的底色与字色，同样跟皮肤走。
      cardBg: pale ? "rgba(16,20,24,.055)" : "rgba(255,255,255,.085)",
      cardEdge: pale ? "rgba(16,20,24,.14)" : "rgba(255,255,255,.15)",
      inkSoft: pale ? "rgba(16,20,24,.66)" : "rgba(240,244,255,.72)",
      inkFaint: pale ? "rgba(16,20,24,.40)" : "rgba(240,244,255,.38)",
      segTrack: pale ? "rgba(16,20,24,.07)" : "rgba(255,255,255,.055)",
      divider: pale ? "rgba(16,20,24,.10)" : "rgba(255,255,255,.06)",
      bgAlpha: light ? 0.94 : Math.max(0.62, Math.min(1, _ba + 0.22 * (1 - _ba))),
      radius: Math.round(Math.max(10, (dlg.radius || 8) * 1.5)),
      panel: {
        image: dlg.panel_image || "",
        slice: dlg.panel_slice === undefined ? 0 : dlg.panel_slice,
        texture: dlg.panel_texture || "",
        texAlpha: Math.max(0, Math.min(1, (dlg.panel_texture_alpha || 0) / 255)),
        alpha: Math.max(0, Math.min(1,
          (dlg.panel_alpha === undefined ? 255 : dlg.panel_alpha) / 255)),
        padY: Math.round(Math.max(0, (dlg.pad_y || 0) * 0.7)),
        padX: Math.round(Math.max(0, (dlg.pad_x || 0) * 0.7)),
      },
    };
  }

  // ---------- 九宫格（与桌面 P53 同一套语义） ----------
  function sliceOf(v) {
    if (Array.isArray(v) && v.length === 4) {
      return v.map((n) => Math.max(0, Math.round(Number(n) || 0)));
    }
    const n = Math.max(0, Math.round(Number(v) || 0));
    return [n, n, n, n];
  }

  function drawNineSlice(img, dx, dy, dw, dh, insets, scale) {
    const sw = img.width;
    const sh = img.height;
    let [l, t, r, b] = insets.map((n) => Math.round(n * scale));
    const capLR = Math.max(0, Math.floor((sw - 1) / 2));
    const capTB = Math.max(0, Math.floor((sh - 1) / 2));
    l = Math.min(l, capLR); r = Math.min(r, capLR);
    t = Math.min(t, capTB); b = Math.min(b, capTB);
    l = Math.min(l, Math.floor((dw - 1) / 2)); r = Math.min(r, Math.floor((dw - 1) / 2));
    t = Math.min(t, Math.floor((dh - 1) / 2)); b = Math.min(b, Math.floor((dh - 1) / 2));
    const sx = [0, l, sw - r, sw];
    const sy = [0, t, sh - b, sh];
    const dxx = [dx, dx + l, dx + dw - r, dx + dw];
    const dyy = [dy, dy + t, dy + dh - b, dy + dh];
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 3; j++) {
        const scw = sx[i + 1] - sx[i];
        const sch = sy[j + 1] - sy[j];
        const dcw = dxx[i + 1] - dxx[i];
        const dch = dyy[j + 1] - dyy[j];
        if (scw <= 0 || sch <= 0 || dcw <= 0 || dch <= 0) continue;
        ctx.drawImage(img, sx[i], sy[j], scw, sch, dxx[i], dyy[j], dcw, dch);
      }
    }
  }

  // ---------- 音频（P62） ----------
  // 单文件里音频是 data URI，分目录版是 assets/xxx.ogg，同一个 Audio 构造能吃两种。
  // 浏览器自动播放策略：第一次 @music 一定发生在玩家点过「开始」之后，不会被拦。
  let bgm = null;          // 当前背景音乐（单例，切曲即停旧的）
  let audioOn = true;      // 右上角小喇叭
  let bgmVolume = 1;
  let bgmVol = 1;          // P496：@music vol= 的相对倍率，乘在 bgmVolume 上（静音档照样全哑）

  // ---------- 真视频背景（P131）----------
  // 和帧序列是两条通路：@video 带 file= 才走这里，纯名字仍走上面的帧池。
  // 整段成品只允许活一个 <video>：手机上同时解两段 1080p 会直接被系统杀掉，
  // 所以元素懒建一次后复用，切幕/读档/退出一律 releaseMovie() 释放解码句柄。
  let movieElRef = null;   // 复用的同一个 <video>，绝不 new 第二个
  let movieFallback = "";   // 兜底原因（"notfound" / "error" / "reject"）；空 = 没出问题
  let userInteracted = false;   // 玩家点过「开始」之类的手势；浏览器只允许手势后出声

  // 低端机判据：内存 ≤2 GB 或 CPU ≤4 核，强制静音并把绘制边长压到短边 ≤720。
  // 只压绘制尺寸，不碰视频本身分辨率；阈值写死在这里，验收脚本照这两个数断言。
  const LOW_MEM = (navigator.deviceMemory && navigator.deviceMemory <= 2);
  const LOW_CPU = (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 4);
  const MOVIE_LOW_END = LOW_MEM || LOW_CPU;
  const MOVIE_DRAW_SHORT = 720;   // 低端机绘制时短边上限（仅缩放，不改源分辨率）

  function audioSrc(name) {
    return (pack.audio && pack.audio[name]) || "";
  }

  function fadeTo(audio, to, seconds, done) {
    const from = audio.volume;
    const ms = Math.max(1, (Number(seconds) || 0) * 1000);
    const t0 = performance.now();
    const tick = () => {
      const k = Math.min(1, (performance.now() - t0) / ms);
      audio.volume = Math.max(0, Math.min(1, from + (to - from) * k));
      if (k < 1) requestAnimationFrame(tick);
      else if (done) done();
    };
    requestAnimationFrame(tick);
  }

  // P496：曲内音量补间（原作的 anim:volume(bgm, v, 秒)）。只改音量，不动曲目。
  function tweenBgm(to, dur) {
    const v = Math.max(0, Math.min(1, Number(to) || 0));
    bgmVol = v;
    if (!bgm) return;
    if (dur) fadeTo(bgm, bgmVolume * bgmVol, dur);
    else bgm.volume = Math.max(0, Math.min(1, bgmVolume * bgmVol));
  }

  function playMusic(track, fadein, fadeout, vol) {
    if (vol !== undefined && vol !== null) bgmVol = Math.max(0, Math.min(1, Number(vol) || 0));
    const base = Math.max(0, Math.min(1, bgmVolume * bgmVol));
    // P497：@music stop fadeout= —— 淡出到停（原作 anim:fade_out(bgm, 秒)），不过素材表
    const key = String(track === undefined || track === null ? "" : track).trim().toLowerCase();
    if (key === "stop" || key === "无" || key === "none") {
      const dead = bgm;
      bgm = null;
      if (dead) {
        if (fadeout) fadeTo(dead, 0, fadeout, () => { try { dead.pause(); } catch (e) {} });
        else { try { dead.pause(); } catch (e) {} }
      }
      return;
    }
    const src = audioSrc(track);
    if (!src) { console.warn("[MYONL] 找不到音乐：" + track); return; }
    const old = bgm;
    if (old && !old.paused) {
      if (fadeout) {
        fadeTo(old, 0, fadeout, () => { try { old.pause(); } catch (e) {} });
      } else {
        try { old.pause(); } catch (e) {}
      }
    }
    const a = new Audio(src);
    a.loop = true;
    a.volume = fadein ? 0 : base;
    if (!audioOn) a.muted = true;
    const p = a.play();
    if (p && p.catch) p.catch(() => { /* 被自动播放拦了就静默，别打断游戏 */ });
    if (fadein) fadeTo(a, base, fadein);
    bgm = a;
  }

  function playSfx(name, vol) {
    const src = audioSrc(name);
    if (!src) { console.warn("[MYONL] 找不到音效：" + name); return; }
    const a = new Audio(src);
    const rel = vol === undefined || vol === null ? 1 : Math.max(0, Math.min(1, Number(vol) || 0));
    a.volume = Math.max(0, Math.min(1, bgmVolume * rel));
    if (!audioOn) a.muted = true;
    const p = a.play();
    if (p && p.catch) p.catch(() => {});
  }

  // 语音通道（P73）：单独一条，换句时把上一条掐掉，别两句话叠着响
  let voiceAudio = null;
  function stopVoice() {
    if (voiceAudio) {
      try { voiceAudio.pause(); } catch (e) { /* 已结束就算了 */ }
      voiceAudio = null;
    }
  }
  function playVoice(name) {
    stopVoice();
    if (!name) return;
    const src = audioSrc(name);
    if (!src) { console.warn("[MYONL] 找不到语音：" + name); return; }
    const a = new Audio(src);
    a.volume = Math.min(1, bgmVolume + 0.15);   // 语音比 BGM 稍微响一点
    if (!audioOn) a.muted = true;
    const p = a.play();
    if (p && p.catch) p.catch(() => { /* 自动播放被拦就静默 */ });
    voiceAudio = a;
  }

  // 右上角喇叭：尺寸跟 ☰ 同一档（menuBtnSize），两个键才是一个层级
  function muteRect() {
    const s = menuBtnSize();
    const m = Math.round(Math.min(L.viewW, L.viewH) * 0.022);
    return { x: L.viewW - s - m, y: m, w: s, h: s };
  }

  function drawMute() {
    if (state.scene !== "game" || state.error) return;
    const r = muteRect();
    ctx.save();
    ctx.globalAlpha = audioOn ? 0.62 : 0.80;
    roundRect(r.x, r.y, r.w, r.h, r.h / 2, "rgba(12,14,20,.80)");
    ctx.globalAlpha = 1;
    ctx.strokeStyle = "rgba(223,230,245,.18)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(r.x + r.w / 2, r.y + r.h / 2, r.w / 2 - 0.5, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = audioOn ? "#dfe6f5" : "#8a91a3";
    ctx.font = `${Math.round(r.h * 0.46)}px sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("♪", r.x + r.w / 2, r.y + r.h / 2 + 1);
    if (!audioOn) {           // 静音：音符上加一道斜杠（别做成 ×，玩家会以为点了退出）
      ctx.strokeStyle = "#8a91a3";
      ctx.lineWidth = Math.max(2, Math.round(r.h * 0.06));
      ctx.beginPath();
      ctx.moveTo(r.x + r.w * 0.22, r.y + r.h * 0.76);
      ctx.lineTo(r.x + r.w * 0.78, r.y + r.h * 0.24);
      ctx.stroke();
    }
    ctx.restore();
  }

  function toggleMute() {
    audioOn = !audioOn;
    if (bgm) bgm.muted = !audioOn;
  }

  // ---------- 素材 ----------
  // 解码并发上限。
  // 打包器已经把「素材总量」压到手机扛得住的量（超了就降长边），但拦住的是总量，
  // 拦不住「同时解码」这一下：一次性 new Image() 三十张，解码峰值能把低端机的
  // 可用内存瞬间打穿 —— 图本身没超标，是一起解压的那一秒超了。
  // 分批把峰值压到 4 张，总量不变。
  const DECODE_CONCURRENCY = 4;

  // 预解到这么多就停手，剩下的第一次画到时再解（见 getAsset）。
  // 一批 50 张背景 + 立绘全摊开能吃掉几百 MB，手机上最先看到的是「玩到一半闪退」。
  // 首屏要用的排在最前面，所以停手时该有的都已经有了。
  const ASSET_WARM_BYTES = 96 * 1024 * 1024;
  // P125：预热封顶只管"一进来别一次吃光"。玩到第 40 个场景时，前面几十张背景
  // 还全在内存里 —— 长游戏在手机上照样会涨到被系统杀掉。
  // 运行期再给一道天花板：过了就按"最久没画到"淘汰。当前这一帧正在用的绝不淘汰。
  const ASSET_KEEP_BYTES = 160 * 1024 * 1024;
  const assetPending = {};
  let assetMostlyDone = false;      // 预热跑完一轮没？
  const assetAt = {};               // 上一次真正被取用的时刻，淘汰按它排序
  let assetSweepTick = 0;

  function assetBytes(img) {
    return (img && img.naturalWidth && img.naturalHeight)
      ? img.naturalWidth * img.naturalHeight * 4 : 0;
  }

  // 当前这一帧真正在看的东西：背景、立绘、CG、封面。这几张被删掉就是当场一块空。
  function assetInUse() {
    const keep = {};
    if (state.bg) { keep[state.bg] = 1; keep[state.bg + "_p"] = 1; }
    if (state.cg) keep[state.cg] = 1;
    if (pack && pack.cover) { keep[pack.cover] = 1; keep[pack.cover + "_p"] = 1; }
    const sp = state.sprites || {};
    for (const k in sp) if (sp[k]) { keep[k] = 1; if (sp[k].image) keep[sp[k].image] = 1; }
    return keep;
  }

  function sweepAssets() {
    const keep = assetInUse();
    const names = Object.keys(assets);
    let total = 0;
    for (const n of names) total += assetBytes(assets[n]);
    if (total <= ASSET_KEEP_BYTES) return;
    // 从最久没画到的开始扔，扔到不超上限为止；正在用的和没解完的一律跳过
    const order = names
      .filter((n) => !keep[n] && !assetPending[n] && assets[n] && assets[n].complete)
      .sort((a, b) => (assetAt[a] || 0) - (assetAt[b] || 0));
    for (const n of order) {
      if (total <= ASSET_KEEP_BYTES) break;
      total -= assetBytes(assets[n]);
      delete assets[n];
      delete assetAt[n];
    }
  }

  function getAsset(name) {
    if (!name) return null;
    const a = assets[name];
    if (a && a.complete && a.naturalWidth) { assetAt[name] = performance.now(); return a; }
    // 没预解到（或上次被回收了）：现在起一次，下一帧 frame() 自己会补上
    if (!a && !assetPending[name] && pack && pack.assets && pack.assets[name]) {
      assetPending[name] = true;
      const img = new Image();
      img.onload = () => { assets[name] = img; delete assetPending[name]; };
      // 坏图要连占位一起撤掉：留着它，下次判断「已经有这一项了」就再也不重试，
      // 那张图在整局里永远是空的。
      img.onerror = () => { delete assetPending[name]; delete assets[name]; };
      img.src = pack.assets[name];
      assets[name] = img;           // 先占位，重复画不会起第二个解码
    }
    return null;                    // 还没好就先不画，比画半张花屏强
  }

  function loadAssets() {
    const all = Object.keys(pack.assets || {});
    if (!all.length) return Promise.resolve();

    // 首屏要用的排前面：封面先到，才不至于点进去先看一片黑。
    const names = [];
    if (pack.cover) {
      for (const n of [pack.cover + "_p", pack.cover]) {
        if (all.includes(n) && !names.includes(n)) names.push(n);
      }
    }
    for (const n of all) if (!names.includes(n)) names.push(n);

    return new Promise((resolve) => {
      let next = 0;
      let flying = 0;          // 正在解的
      let bytes = 0;           // 已经解出来的字节
      let stopped = false;     // 到预算了，不再往下解
      const settle = () => {
        if (flying > 0) return;
        if (stopped || next >= names.length) {
          assetMostlyDone = true;
          resolve();
          return;
        }
        startOne();
      };
      const startOne = () => {
        if (next >= names.length) { settle(); return; }
        if (bytes > ASSET_WARM_BYTES) { stopped = true; settle(); return; }
        const name = names[next++];
        flying++;
        const img = new Image();
        img.onload = () => {
          bytes += img.naturalWidth * img.naturalHeight * 4;
          assets[name] = img;
          flying--; settle();      // 腾出一个槽位就补一张，别空着
        };
        img.onerror = () => { flying--; settle(); };
        img.src = pack.assets[name];
      };
      for (let i = 0; i < DECODE_CONCURRENCY && i < names.length; i++) startOne();
    });
  }

  // ---------- 折行（按字符，CJK 友好；拉丁词尽量不劈开） ----------
  // P467：与桌面同一套避头尾规则，不然同一句在两端断行位置不同。
  const NO_LINE_START = "，。、；：？！…）〕》」』】”’%‰℃";
  const NO_LINE_END = "（〔《「『【“‘";
  function wrap(text, maxW) {
    const out = [];
    for (const para of String(text || "").split("\n")) {
      if (!para) { out.push(""); continue; }
      let line = "";
      let i = 0;
      while (i < para.length) {
        const ch = para[i];
        // 英文/数字连成一个词，避免 mid-word 断行
        const isWord = /[A-Za-z0-9'’]/.test(ch);
        let token = ch;
        if (isWord) {
          let j = i;
          while (j < para.length && /[A-Za-z0-9'’]/.test(para[j])) { j++; }
          token = para.slice(i, j);
        }
        if (line && ctx.measureText(line + token).width > maxW) {
          // 避头尾：断点前先把不该留在行尾 / 落到行首的字挪到下一行
          let carry = "";
          if (NO_LINE_START.indexOf(token[0]) >= 0 && line.length > 1) {
            carry = line.slice(-1);
            line = line.slice(0, -1);
          } else if (NO_LINE_END.indexOf(line.slice(-1)) >= 0 && line.length > 1) {
            carry = line.slice(-1);
            line = line.slice(0, -1);
          }
          out.push(line);
          line = carry;
        }
        if (!line && ctx.measureText(token).width > maxW) {
          for (const c of token) {
            if (ctx.measureText(line + c).width > maxW && line) { out.push(line); line = ""; }
            line += c;
          }
        } else {
          line += token;
        }
        i += token.length;
      }
      if (line) out.push(line);
    }
    return out;
  }

  function totalChars(lines) {
    return lines.reduce((n, l) => n + l.length, 0);
  }

  function typedCount() {
    if (!state.say) return 0;
    const total = totalChars(state.lines);
    if (!total) return 0;
    const elapsed = (performance.now() - state.typeStart) / 1000;
    return Math.min(total, Math.max(0, Math.floor(elapsed * cps())));
  }

  // ---------- 事件 ----------
  function applyEvent(ev) {
    if (!ev) return;
    switch (ev.type) {
      case "bg":
        if (state.bg && state.bg !== (ev.image || "")) {
          state.fadeFromBg = state.bg;          // 记下旧背景做交叉淡入
          state.fadeT0 = performance.now();
          const tr = state.trans && performance.now() - (state.trans.t0 || 0) <= 3000 ? state.trans : null;  // P471：3 秒作废
          state.trans = null;                  // 只对紧接着这一张生效
          if (tr && tr.kind === "dissolve") {
            state.fadeDur = Math.max(120, (Number(tr.args[0]) || 0.3) * 1000);
            state.transMode = "dissolve";
          } else if (tr && (tr.kind === "wipe" || tr.kind === "slide")) {
            state.fadeDur = Math.max(120, (Number(tr.args[1]) || 0.3) * 1000);
            state.transMode = tr.kind;
            state.transDir = tr.args[0] || "左";
          } else {
            state.fadeDur = 280;               // 没写 @transition：默认短淡入
            state.transMode = "dissolve";
          }
        }
        state.bg = ev.image || "";
        state.cg = "";          // 切回背景：CG 退场
        state.video = null;     // 视频背景也停（和桌面端 @bg 清 video 一致）
        dropVideoCache();       // 帧图不跟着留：一段 10 秒 24fps 的序列能吃掉上百 MB
        releaseMovie();         // 真视频解码句柄一并释放，不挂在后台白解
        break;
      case "cg":
        state.cg = ev.name || "";
        releaseMovie();         // CG 盖住整屏：背景视频先停，别在 CG 底下空耗解码
        break;
      case "fg":
        state.fg = ev.fg || null;
        break;
      case "anim":
        state.anim = Object.assign({}, vm.state.anim);
        break;
      case "video":
        // file= 出现 = 真视频文件，走 <video> 解码；缺省仍是帧序列，旧行为一行不动。
        state.video = {name: ev.name || "", fps: ev.fps || 24,
                       file: !!ev.file, loop: ev.loop !== false, mute: !!ev.mute,
                       t0: performance.now()};
        if (state.video.file) warmMovie();
        else warmVideo();
        break;
      case "camera":
        applyCamera(ev.kind || "", ev.args || []);
        break;
      case "tint": {
        const prev = state.tint || {gray: 0, alpha: 0};
        const p = prev.secs > 0
          ? Math.min(1, Math.max(0, (performance.now() - prev.t0) / (prev.secs * 1000)))
          : 1;
        const fg0 = prev.from || {gray: 0, alpha: 0};
        state.tint = {
          gray: ev.gray || 0,
          color: ev.color || null,
          alpha: ev.alpha || 0,
          secs: ev.secs || 0,
          from: {
            gray: fg0.gray + ((prev.gray || 0) - fg0.gray) * p,
            alpha: fg0.alpha + ((prev.alpha || 0) - fg0.alpha) * p,
          },
          t0: performance.now(),
        };
        break;
      }
      case "blur": {
        // P473：镜头模糊。from 记「上一帧实际糊到多少」，secs>0 时线性过渡
        const prev = state.blur || {strength: 0, secs: 0};
        const p = prev.secs > 0
          ? Math.min(1, Math.max(0, (performance.now() - prev.t0) / (prev.secs * 1000)))
          : 1;
        const from0 = prev.from || 0;
        state.blur = {
          strength: ev.strength || 0,
          secs: ev.secs || 0,
          from: from0 + ((prev.strength || 0) - from0) * p,
          t0: performance.now(),
        };
        break;
      }
      case "glow": {
        // P475：叠光。from 记「上一帧实际叠到多少」，secs>0 时线性过渡
        const prevG = state.glow || {strength: 0, secs: 0};
        const pg = prevG.secs > 0
          ? Math.min(1, Math.max(0, (performance.now() - prevG.t0) / (prevG.secs * 1000)))
          : 1;
        const fromG = prevG.from || 0;
        state.glow = {
          strength: ev.strength || 0,
          color: ev.color || null,
          secs: ev.secs || 0,
          from: fromG + ((prevG.strength || 0) - fromG) * pg,
          t0: performance.now(),
        };
        break;
      }
      case "show":
      case "hide": {
        state.sprites = (ev.sprites || []).slice();
        // 进场淡入：角色从 0 透明走到 1，260ms。硬切进场像贴纸啪一下砸上屏幕；
        // 按 char 记时间而不是按「char_表情」——表情差分要立刻换，重新淡入反而闪。
        const at = state.spriteAt || {};
        const seen = {};
        const nowS = performance.now() / 1000;
        state.sprites.forEach((sp) => {
          seen[sp.char] = 1;
          if (!(sp.char in at)) at[sp.char] = nowS;
        });
        for (const c of Object.keys(at)) if (!seen[c]) delete at[c];
        state.spriteAt = at;
        break;
      }
      case "say":
        stopVoice();                                  // 换句就掐掉上一句语音
        state.boxHidden = false;                      // P470：有台词要出，对话框必须在
        state.boxUntil = 0;
        state.say = ev;
        // 回顾用的历史：手机上手指一快就点过去了，漏掉的台词必须能翻回来。
        // 只留最近 80 句，够回溯一章，也不让内存跟着剧情线性涨。
        state.history = state.history || [];
        state.history.push({char: ev.char || "", text: ev.text || ""});
        if (state.history.length > 80) state.history.shift();
        ctx.font = `${L.fs}px ${FACE}`;
        state.lines = wrap(CORE.stripRich(ev.text), L.textW);
        state.typeStart = performance.now();
        state.typedBefore = 0;
        break;
      case "voice":
        // @voice 写在台词后面（parser 只允许紧跟台词），执行顺序也是 say → voice
        playVoice(ev.sound || "");
        break;
      case "chapter":
        state.chapter = {title: ev.title || "", t0: performance.now(),
                         dur: Math.max(400, (Number(ev.secs) || 2) * 1000)};
        state.waitUntil = state.chapter.t0 + state.chapter.dur;
        break;
      case "box":
        // P470：@box hide/show 对话框显隐；secs>0 时到点自己放回。
        // 不占 waitUntil：原作 box_hide_show 的那几秒玩家仍可推进，卡住就成了"点了没反应"。
        state.boxHidden = !!ev.hidden;
        state.boxUntil = (ev.hidden && Number(ev.secs) > 0)
          ? performance.now() + Number(ev.secs) * 1000 : 0;
        break;
      case "transition":
        // 记下"下一张背景怎么进场"，@bg 时才用得上
        state.trans = {kind: ev.kind || "dissolve", t0: performance.now(),  // P471 3 秒作废
                       args: (ev.args || []).slice()};
        break;
      case "choice":
        state.choice = ev.forced ? null
          : (ev.options || []).filter((o) => o.available !== false);
        break;
      case "minigame": {
        // P290：最小运行时 + 最小沙箱。会话状态机在 core，DOM 挂载在本层。
        state.minigame = CORE.createMinigameSession(ev);
        state.minigameRects = [];
        console.log("[MYONL] @minigame：" + state.minigame.label
                    + "（第 " + state.minigame.line + " 行）");
        break;
      }
      case "wait":
        state.waitUntil = performance.now() + (Number(ev.seconds) || 0) * 1000;
        break;
      case "end":
        state.ended = true;
        state.scene = "ending";
        releaseMovie();         // 跑到结局：背景视频停掉，别在「完」字底下继续解
        autoSave();
        break;
      case "music":
        // P496：track「~」或只给了 dur = 不换曲、只把音量滑到 vol（原作 anim:volume）
        if (ev.track === "~" || ((!ev.track || ev.track === "") && ev.dur)) tweenBgm(ev.vol, ev.dur);
        else playMusic(ev.track, ev.fadein, ev.fadeout, ev.vol);
        break;
      case "sfx":
        playSfx(ev.sound, ev.vol);
        break;
      case "plug":
        // P325：@plug 走 JS 注册表。注册过就调用；没注册只提示一次并继续往下演，
        // 不再说「手机上演不了」然后整段剧本看起来卡住。
        (function () {
          const pname = String(ev.plugin || "");
          const fn = pname && window.MYONLPlugins && window.MYONLPlugins[pname];
          if (fn) {
            try {
              fn({ args: Array.isArray(ev.args) ? ev.args : [], line: ev.line,
                   notice: notice, vars: vm, canvas: canvas });
            } catch (e) {
              notice("插件「" + pname + "」执行出错，已跳过", false);
            }
            return;
          }
          if (!state.plugNoticed) {
            state.plugNoticed = 1;
            notice("插件「" + (pname || "未命名") + "」手机上没有实现，已跳过"
              + (ev.line ? "（第 " + ev.line + " 行）" : ""), false);
          }
        })();
        break;
      default:
        break;
    }
  }

  /* 推进：内核会先吐 bg/show/hide 这类"立即可落"的事件，
   * 播放器必须一路吃到"需要玩家响应"的事件（say/choice/wait/end）才停。 */
  function next() {
    if (!vm) return;
    for (let guard = 0; guard < 200; guard++) {
      const ev = vm.next();
      applyEvent(ev);
      if (!ev) break;
      if (ev.type === "say" || (ev.type === "choice" && !ev.forced) ||
          ev.type === "wait" || ev.type === "end" ||
          ev.type === "chapter" || ev.type === "minigame") break;   // 章节卡/小游戏卡是独立演出，别让台词抢在它前面出来
    }
  }

  /* ---------- 本机存储层（P85）----------
     旧实现：每个存档一个 key，而且 key 里拼了**完整剧本文本**（几 KB）——浏览器里一眼看过去
     全是垃圾键；"设置"和"看过引导"又是另外的裸键；没有版本号、没有迁移、
     写失败还被 catch 吞掉：玩家以为存上了，其实没有。
     现在：一个作品一份记录，读在内存里做，落盘只有 storeFlush 一个出口。 */
  let SAVE = null;                       // 当前作品的存档记录（内存缓存，只读一次盘）

  function hash36(str) {                 // FNV-1a：给 key 用，短且稳定
    let h = 0x811c9dc5;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = (h * 0x01000193) >>> 0;
    }
    return h.toString(36);
  }

  // 作品指纹：标题区分作品，剧本 + 指令数区分"同名换了剧本"。都走短哈希，key 长度恒定
  function storeGid() {
    const t = (pack && pack.title) || "untitled";
    const sc = (pack && pack.script) || "";
    const n = (pack && pack.ins && pack.ins.length) || 0;
    return hash36(t) + "-" + hash36(sc + "|" + n);
  }

  function storeKey() { return "myonl:v2:save:" + storeGid(); }

  let MIGRATED = false;      // 迁移只做一次，别每帧扫 localStorage

  /* 升级不丢档（指纹维度）。
     作品指纹里带了剧本内容（改一句剧本、删一条指令，指纹就变），于是作者发新版后，
     玩家的旧档在新指纹下"看不见"了 —— 存档还在盘上，人却找不到，体验上就是丢档。
     这里扫一遍 localStorage：同作品（标题哈希相同）的旧记录里挑最近的一份搬进当前指纹。
     旧键一律不删，包更新出问题时还能退回旧版本的档。 */
  function storeMigrateGid() {
    try {
      const cur = storeKey();
      const pre = "myonl:v2:save:" + hash36((pack && pack.title) || "untitled") + "-";
      let bestRaw = null, bestT = -1, bestKey = "";
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (!k || k === cur || k.indexOf(pre) !== 0) continue;
        const raw = localStorage.getItem(k);
        if (!raw) continue;
        let d = null;
        try { d = JSON.parse(raw); } catch (e) { continue; }
        if (!d || typeof d !== "object") continue;
        if (!d.auto && !Object.keys(d.slots || {}).length) continue;   // 空记录不搬
        let t = Number(d.auto && d.auto.t) || 0;
        const sl = d.slots || {};
        for (const s in sl) t = Math.max(t, Number(sl[s] && sl[s].t) || 0);
        if (t > bestT) { bestT = t; bestRaw = raw; bestKey = k; }
      }
      if (!bestRaw) return 0;
      const d2 = JSON.parse(bestRaw);
      SAVE = {v: 2, auto: d2.auto || null,
              slots: (d2.slots && typeof d2.slots === "object") ? d2.slots : {}};
      try { localStorage.setItem("myonl:v2:migrated", cur + " <- " + bestKey + " @" + bestT); } catch (e) {}
      storeFlush();
      return 1;
    } catch (e) { return 0; }
  }

  function storeRead() {
    if (SAVE) return SAVE;
    SAVE = {v: 2, auto: null, slots: {}};
    try {
      const raw = localStorage.getItem(storeKey());
      if (raw) {
        const d = JSON.parse(raw);
        if (d && typeof d === "object") {
          SAVE = {v: 2, auto: d.auto || null,
                  slots: (d.slots && typeof d.slots === "object") ? d.slots : {}};
        }
      }
    } catch (e) { SAVE = {v: 2, auto: null, slots: {}}; }   // 坏档按空档处理，别让整页崩
    // 只在首次读档时处理一次迁移：先搬旧版散装键（storeMigrate 内部会做），
    // 当前指纹下仍然没有档，再看同作品的旧指纹还留着什么（作者发新版后玩家才不会"丢档"）。
    if (!MIGRATED) {
      MIGRATED = true;
      storeMigrate();
      if (!SAVE.auto && !Object.keys(SAVE.slots || {}).length) storeMigrateGid();
    }
    return SAVE;
  }

  function storeFlush() {
    try {
      localStorage.setItem(storeKey(), JSON.stringify(storeRead()));
      UI.storeErr = 0;
      return true;
    } catch (e) {
      UI.storeErr = 1;                   // 满了 / 隐私模式：界面要明说，不能假装存上了
      return false;
    }
  }

  function storeAuto() { const a = storeRead().auto; return (a && a.s) ? a : null; }

  function storeSetAuto(str) {
    const d = storeRead();
    d.auto = str ? {s: str, t: Date.now(), say: previewLine(), bg: state.bg || ""} : null;
    storeFlush();
  }

  function storeSlot(i) {
    const d = storeRead().slots[i];
    return (d && d.s) ? d : null;
  }

  function storeSetSlot(i, data) {
    const d = storeRead();
    if (data) d.slots[i] = data; else delete d.slots[i];
    storeFlush();
  }

  function storeWipe() {
    const d = storeRead();
    d.auto = null;
    d.slots = {};
    storeFlush();
    UI.wipeConfirm = 0;
    UI.wipeDone = performance.now();
  }

  /* ---- 存档带走 / 带回 -------------------------------------------------------
     手机端存档在 localStorage，而 localStorage **按 origin 隔离**：把 HTML 换个文件名、
     换个目录、或者从浏览器打开改成用文件管理器打开，就是另一个 origin —— 旧存档看不见了。
     这堵墙拆不了（浏览器安全模型），能做的是给玩家一条稳的后备路：
     导出成一个文件，换到新位置后再从文件导回来。桌面端不用这套（那边数据在 AppData）。*/

  function b64encode(str) {
    const bytes = new TextEncoder().encode(str);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin);
  }

  function b64decode(str) {
    const bin = atob(String(str).replace(/\s+/g, ""));
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder().decode(bytes);
  }

  /* 把本机所有 MYONL 键（各作品的档 + 设置）打包成一段码：换设备/换路径后一条不落 */
  function storeExportCode() {
    const data = {};
    let n = 0;
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (!k || k.indexOf("myonl:") !== 0) continue;
        const v = localStorage.getItem(k);
        if (v === null) continue;
        data[k] = v;
        n++;
      }
    } catch (e) { return ""; }
    if (!n) return "";
    return "MYONL1:" + b64encode(JSON.stringify({app: "MYONL", v: 1, at: Date.now(), data: data}));
  }

  function storeImportCode(raw) {
    let code = String(raw || "").trim();
    if (!code) return {ok: false, msg: "文件是空的"};
    if (code.indexOf("MYONL1:") >= 0) code = code.slice(code.indexOf("MYONL1:") + 7);
    let obj = null;
    try { obj = JSON.parse(b64decode(code)); } catch (e) { return {ok: false, msg: "内容不完整或不是存档文件"}; }
    if (!obj || obj.v !== 1 || !obj.data || typeof obj.data !== "object") {
      return {ok: false, msg: "不是 MYONL 的存档文件"};
    }
    const keys = Object.keys(obj.data);
    if (!keys.length) return {ok: false, msg: "这份存档是空的"};
    let n = 0, bad = 0;
    keys.forEach((k) => {
      if (k.indexOf("myonl:") !== 0) return;       // 只认自家键，别的什么都不碰
      // P125：原来 catch 是空的 —— localStorage 写满时（手机 5MB 上限很容易撞），
      // 一部分键写不进去，函数照样返回 ok，界面报「已导入 N 项」。
      // 玩家以为备份恢复了，换机后才发现少了存档。写不进去的必须计数报出来。
      try { localStorage.setItem(k, String(obj.data[k])); n++; } catch (e) { bad++; }
    });
    return {ok: true, n: n, bad: bad};
  }

  /* 导出存档。
     安卓壳里必须走保存桥：WebView 对 createObjectURL + <a download> 什么都不做，
     不接这条就会「提示已导出、手机上啥也没有」—— 玩家的跨设备保命手段直接失效。
     返回值：\"bridge\"=系统「保存到」存好了 / \"download\"=走浏览器下载 / false=没成功。 */
  function storeExportFile(code) {
    const d = new Date();
    const p2 = (x) => (x < 10 ? "0" : "") + x;
    const name = "MYONL存档-" + d.getFullYear() + p2(d.getMonth() + 1) + p2(d.getDate())
               + "-" + p2(d.getHours()) + p2(d.getMinutes()) + ".txt";
    const br = window.__MYONLSave;
    if (br && typeof br.save === "function") {
      try { br.save(name, "text/plain", b64encode(code)); return "bridge"; } catch (e) { /* 桥坏了再往下退 */ }
    }
    try {
      const blob = new Blob([code], {type: "text/plain;charset=utf-8"});
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 1000);
      return "download";
    } catch (e) { return false; }
  }

  /* 导入：走系统文件选择器（手机上下载目录里选那个 .txt），比让人手打一串码现实 */
  function storeImportFile() {
    const inp = document.createElement("input");
    inp.type = "file";
    inp.accept = ".txt,text/plain,.json,application/json";
    inp.style.position = "fixed";
    inp.style.left = "-9999px";
    document.body.appendChild(inp);
    inp.addEventListener("change", () => {
      const f = inp.files && inp.files[0];
      if (!f) { inp.remove(); return; }
      const fr = new FileReader();
      fr.onload = () => { inp.remove(); applyImport(String(fr.result || "")); };
      fr.onerror = () => { inp.remove(); notice("这个文件读不出来", false); };
      fr.readAsText(f);
    });
    inp.click();
  }

  function applyImport(raw) {
    const r = storeImportCode(raw);
    if (!r.ok) { notice("导入失败：" + r.msg, false); return; }
    if (r.bad) {
      // 写不进去就别刷新：一刷新，刚写进去的那几项也看不出是哪几项了。
      notice("只导入 " + r.n + " 项，" + r.bad + " 项写不进去（本机存储已满）。"
             + "先删掉一些旧存档再试。", false);
      return;
    }
    if (!confirm("导入会覆盖本机已有的 MYONL 进度（共 " + r.n + " 项）。继续？")) return;
    notice("已导入 " + r.n + " 项，正在刷新…", true);
    setTimeout(() => { location.reload(); }, 500);
  }

  /* 面板里的一行结果：绿=成、红=败，4 秒后自己消失（不弹窗打断） */
  function notice(text, ok) {
    UI.notice = text;
    UI.noticeOk = !!ok;
    UI.noticeAt = performance.now();
    UI.t0 = performance.now();
  }

  // P325 内置三条最常用的插件效果：没有插件文件的手机也能演。
  // 作者要更多效果，就在成品里加一段 <script>MYONLRegisterPlugin("名字", fn)</script>。
  window.MYONLRegisterPlugin("toast", function (c) { notice(c.args.join(" "), true); });
  window.MYONLRegisterPlugin("shake", function () {
    if (canvas.animate) canvas.animate(
      [{ transform: "translateX(0)" }, { transform: "translateX(-6px)" },
       { transform: "translateX(6px)" }, { transform: "translateX(0)" }],
      { duration: 260, easing: "ease-out" });
  });
  window.MYONLRegisterPlugin("flash", function () {
    const el = document.createElement("div");
    el.style.cssText = "position:fixed;inset:0;background:#fff;opacity:.85;pointer-events:none;z-index:9999";
    document.body.appendChild(el);
    if (el.animate) el.animate([{ opacity: .85 }, { opacity: 0 }], { duration: 380, easing: "ease-out" });
    setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 420);
  });

  /* 迁移：旧版散装键搬进来再删掉。只搬本作品 —— 别的作品下次打开时自己搬，
     不去扫全库，免得把别人的档拽进当前作品。 */
  function storeMigrate() {
    const t = (pack && pack.title) || "untitled";
    const sc = (pack && pack.script) || "";
    const n = (pack && pack.ins && pack.ins.length) || 0;
    const d = storeRead();
    let moved = 0;
    try {
      const oldAuto = "myonl:auto:" + t + ":" + sc + ":" + n;
      const rawAuto = localStorage.getItem(oldAuto);
      if (rawAuto) {
        if (!d.auto) { d.auto = {s: rawAuto, t: Date.now(), say: "", bg: ""}; moved++; }
        localStorage.removeItem(oldAuto);
      }
      const base = "myonl:slot:" + t + ":" + sc + ":";
      for (let i = 0; i < slotCount(); i++) {
        const raw = localStorage.getItem(base + i);
        if (!raw) continue;
        if (!d.slots[i]) {
          try {
            const v = JSON.parse(raw);
            if (v && v.s) { d.slots[i] = v; moved++; }
          } catch (e) { /* 单个坏档跳过，别的照搬 */ }
        }
        localStorage.removeItem(base + i);
      }
      if (moved) storeFlush();
    } catch (e) { /* 迁移失败不挡游戏：最坏也就是从零开始 */ }
    return moved;
  }

  function autoSave() { storeSetAuto(vm ? vm.save() : null); }

  function startGame(fromSave) {
    state.panelHc = 0;      // 重开/读档：面板高度重新算，别带着上一局的高度
    state.scene = "game";
    state.ended = false;
    state.choice = null;
    state.choiceRects = [];
    mgCleanup();
    state.minigame = null;
    state.minigameRects = [];
    state.waitUntil = 0;
    state.bg = "";
    state.cg = "";
    state.sprites = [];
    state.history = [];
    // 首次进游戏的一次性说明（本机记一次，之后不再弹）
    state.guide = !helpSeen;
    state.guideT0 = performance.now();
    cam.zoom = 1; cam.zoomDur = 0; cam.zoomTo = 1; cam.zoomFrom = 1;
    cam.panX = 0; cam.panY = 0; cam.panDur = 0;
    cam.shakeUntil = 0;
    if (fromSave) {
      // 自动档没了（比如玩家清空后导入的档里没有 auto）就退到最近一格手动档，
      // 都没有才重开 —— 否则「继续游戏」看起来按了，实际从第一句重来。
      const a = storeAuto() || latestSlot();
      if (a) vm.load(a.s);
      else vm.restart();
    } else {
      vm.restart();
      storeSetAuto(null);        // 新开局清掉自动档，免得"继续游戏"跳回上一局
    }
    // 读档后补一次"当前画面"：让 bg/立绘/CG/镜头/前景先对上，再继续推进
    state.bg = vm.state.bg || "";
    state.cg = vm.state.cg || "";
    state.sprites = (vm.state.sprites || []).slice();
    state.fg = vm.state.fg || null;
    state.anim = vm.state.anim || {};
    state.video = vm.state.video ? Object.assign({}, vm.state.video) : null;
    releaseMovie();          // 读档先清旧片，再按档里的视频类型重新接
    if (state.video) {
      state.video.t0 = performance.now();
      if (state.video.file) warmMovie(); else warmVideo();
    }
    const zoom = Number(vm.state.cameraZoom) || 1;
    if (zoom !== cam.zoom && zoom !== 1) {
      cam.zoomFrom = cam.zoom; cam.zoomTo = zoom;
      cam.zoomT0 = performance.now(); cam.zoomDur = ZOOM_MS;
    }
    // P62：音乐也要续上（存档只记名字，不记播放进度——重头放，玩家基本感知不到）
    if (fromSave && vm.state.music) playMusic(vm.state.music, 0, 0);
    next();
    settleAfterLoad();
  }

  /* 读档/继续之后不能停在 @wait 的静默里 —— 那里没有台词，玩家一进来是一片空画面，
     会以为档坏了。把剩余等待抹平，继续走到下一句台词 / 选项 / 结局为止。
     只在"这一帧没有台词"时推进，并用 pc 是否前进来防死循环。 */
  function settleAfterLoad() {
    let lastPc = vm.state.pc;
    for (let k = 0; k < 80 && vm && !state.say && !state.choice && !state.minigame && !state.ended; k++) {
      if (state.waitUntil > performance.now()) state.waitUntil = 0;
      next();
      if (!vm || vm.state.pc === lastPc) break;
      lastPc = vm.state.pc;
    }
  }

  /* 最近一格手动档：自动档缺失时拿它顶上「继续游戏」 */
  function latestSlot() {
    const d = storeRead();
    const sl = (d && d.slots) || {};
    let best = null;
    for (const k in sl) {
      const v = sl[k];
      if (v && v.s && (!best || (Number(v.t) || 0) > (Number(best.t) || 0))) best = v;
    }
    return best;
  }

  // ---------- 输入 ----------
  function point(e) {
    const box = canvas.getBoundingClientRect();
    return {
      x: ((e.clientX - box.left) / box.width) * L.viewW,
      y: ((e.clientY - box.top) / box.height) * L.viewH,
    };
  }

  function inRect(p, r) {
    return r && p.x >= r.x && p.x <= r.x + r.w && p.y >= r.y && p.y <= r.y + r.h;
  }

  function onTap(e) {
    e.preventDefault();
    if (state.error) return;
    const p = point(e);
    // 内嵌试玩的「退出试玩」排在最前面：下面每一层（首启向导、引导页、
    // 标题页"点哪都开始"）都会把这一下吃掉，放后面就永远点不到。
    if (state.exitRect && inRect(p, state.exitRect)) return exitDemo();
    // 首启配置询问：这一层盖在标题页上，连"开始新故事"都不该被点到
    if (state.setup) return onSetupTap(p);
    // 引导页：这一下只关引导，不推进剧情（否则第一次点就直接跳过一句话）
    if (state.guide) {
      state.guide = false;
      markHelpSeen();
      return;
    }

    if (UI.open) return onMenuTap(p);
    // 菜单键 / 喇叭 / 右侧竖列是「界面入口」，@wait 与章节卡期间也必须能用 ——
    // 否则玩家在长段落等得不耐烦想存个档，点了没反应，会以为程序卡死。
    // 拦的是"翻页"，不是"开面板"。
    const ctl = gameCtrlHit(p);
    if (ctl === "menu") return openMenu();
    if (ctl === "mute") return toggleMute();
    if (ctl === "auto") return toggleAuto();
    if (ctl === "skip") return toggleSkip();
    if (ctl === "fs") return toggleFullscreen();
    if (ctl) return openPanel(ctl);
    // 章节卡 / @wait 期间不响应翻页（这是演出节奏，不是玩家该跳过的）
    if (state.waitUntil > performance.now()) return;

    if (state.scene === "title") {
      // 标题页右上角三个入口先吃点击；否则整屏「点哪都开始」会把它们盖掉。
      for (const r of state.titleRects) {
        if (!inRect(p, r)) continue;
        if (r.id === "titleSet") return openPanel("settings");
        if (r.id === "titleLoad") {
          if (state.hasSave) return openPanel("load");
          notice("还没有存档，先开始一局", false);
          return;
        }
        if (r.id === "titleExit") return exitPlayer();
      }
      // 退出键必须排在"点哪都开始"前面：标题页其余整屏都是 startGame，
      // 放在后面永远点不到。
      if (state.exitRect && inRect(p, state.exitRect)) return exitDemo();
      if (state.continueRect && inRect(p, state.continueRect)) return startGame(true);
      // 有档的人点偏了不能重开：startGame(false) 会 restart + 清掉自动档，
      // 等于把进度抹了。没档时整屏可点是有意留的 —— 标题页只有一个动作，不怕点错。
      if (state.hasSave) return;
      return startGame(false);
    }
    if (state.scene === "ending") { state.scene = "title"; return; }
    if (state.ended) { state.scene = "ending"; return; }

    if (state.minigame) {
      // 小游戏卡点：只有卡面上的「开始 / 跳过」能往下走，点别处不推进。
      for (const r of state.minigameRects) {
        if (!inRect(p, r)) continue;
        if (r.id === "start") mgStart();
        else if (r.id === "skip") mgSkip();
        break;
      }
      return;
    }

    if (state.choice) {
      for (const r of state.choiceRects) {
        if (inRect(p, r)) {
          const chosen = vm.choose(r.idx);
          state.choice = null;
          state.choiceRects = [];
          if (chosen && chosen.type === "chosen") next();
          break;
        }
      }
      return;
    }

    // 打字机未完 → 一次全显（玩家不想等）
    if (typedCount() < totalChars(state.lines)) {
      state.typeStart = performance.now() - (totalChars(state.lines) / cps()) * 1000;
      return;
    }
    if (state.waitUntil && performance.now() < state.waitUntil) return;
    autoSave();
    next();
  }

  // P58：点击/触摸改成「按下 → 抬起时判断」。
  // 原来 pointerdown 就推进，手指一滑（想拖动画面或误触）也会翻页；
  // 现在位移 >12px 或按住 >1.2s 不算点击，判定为滑动/长按。
  let tapStart = null;
  canvas.addEventListener("pointerdown", (e) => {
    tapStart = {x: e.clientX, y: e.clientY, t: performance.now(), id: e.pointerId};
    userInteracted = true;   // 之后 @video 才被允许出声（自动播放策略）
  });
  canvas.addEventListener("pointerup", (e) => {
    if (!tapStart || tapStart.id !== e.pointerId) return;
    const moved = Math.hypot(e.clientX - tapStart.x, e.clientY - tapStart.y);
    const dur = performance.now() - tapStart.t;
    tapStart = null;
    if (moved > 12) return;
    // 长按（600ms~1.6s）打开菜单：手机上没有右键，长按是最自然的"叫出菜单"
    if (dur >= 600 && dur <= 1600 && state.scene === "game" && !UI.open && !state.guide) {
      openMenu();
      return;
    }
    if (dur > 1600) return;
    onTap(e);
  });
  canvas.addEventListener("pointercancel", () => { tapStart = null; });
  document.addEventListener("keydown", (e) => {
    if (e.key === " " || e.key === "Enter" || e.key === "ArrowRight") onTap(e);
  });

  // ---------- 绘制 ----------
  // 竖屏优先用竖版构图（images/{名}_p.png），没有就回退主图
  function pickBgName(name) {
    if (!name) return "";
    // 这里问的是「这张竖版图在工程里存不存在」，不是「解出来没有」：
    // 用 getAsset 会把还没解码的那张判成不存在，竖屏永远回退到横版。
    if (!L.landscape && pack && pack.assets && pack.assets[name + "_p"]) return name + "_p";
    return name;
  }

  // 带锚点的 cover。锚点 = 裁切窗口在「可移动范围」里的位置：
  // 0 贴左/上，0.5 居中，1 贴右/下。16:9 的图铺到 9:16 的屏上，
  // 居中裁掉的是两边各三成，人脸常常被切 —— 给一个锚点就不用改图。
  function blitNamed(name, alpha) {
    const key = pickBgName(name);
    let img = getAsset(key) || getAsset(name);
    if (!img) return false;
    // P479：背景层单对象着色（@paint bg …）
    const paint = paintValue("bg");
    if (paint) {
      const ap = applyPaint(img, paint);
      img = ap.img;
      alpha = (alpha === undefined ? 1 : alpha) * ap.a;
    }
    const f = FOCAL[name] || FOCAL[key];
    const m = sceneMargin();
    const scale = Math.max(L.viewW / img.width, L.viewH / img.height) * m;
    const dw = img.width * scale;
    const dh = img.height * scale;
    const fx = f ? f[0] : 0.5;
    const fy = f ? f[1] : 0.5;
    const dx = (L.viewW - dw) * fx;
    const dy = (L.viewH - dh) * fy;
    if (alpha !== undefined && alpha < 1) {
      ctx.save();
      ctx.globalAlpha = Math.max(0, alpha);
      ctx.drawImage(img, dx, dy, dw, dh);
      ctx.restore();
    } else {
      ctx.drawImage(img, dx, dy, dw, dh);
    }
    return true;
  }

  function blitCover(img, alpha) {
    const m = sceneMargin();
    const scale = Math.max(L.viewW / img.width, L.viewH / img.height) * m;
    const dw = img.width * scale;
    const dh = img.height * scale;
    if (alpha !== undefined && alpha < 1) {
      ctx.save();
      ctx.globalAlpha = Math.max(0, alpha);
      ctx.drawImage(img, (L.viewW - dw) / 2, (L.viewH - dh) / 2, dw, dh);
      ctx.restore();
    } else {
      ctx.drawImage(img, (L.viewW - dw) / 2, (L.viewH - dh) / 2, dw, dh);
    }
  }

  // cover 裁切的纯几何：给宽高和目标视口，返回居中铺满后的 dw/dh/dx/dy。
  // 视频帧走和 blitCover 同一套比例，不另发明一种裁法。
  function coverBox(iw, ih, vw, vh) {
    const m = sceneMargin();
    const scale = Math.max(vw / iw, vh / ih) * m;
    const dw = iw * scale;
    const dh = ih * scale;
    return {dw: dw, dh: dh, dx: (vw - dw) / 2, dy: (vh - dh) / 2};
  }

  // ---------- 帧序列背景（P73）----------
  // @video 名 fps= → images/videos/名_001.png 起连续编号，按 fps 循环播。
  //
  // P100（手机/平板）：帧图不能全留。一帧手机分辨率（1080×1920）解码后 8 MB 出头，
  // 10 秒 24fps 就是 240 帧 —— 循环走完第一轮就吃掉 2 GB，手机上直接白屏。
  // 所以只留「最近用过的 N 帧」（N 覆盖约半秒，够回头兜底），超出就丢掉引用交给 GC。
  const VIDEO_KEEP = LOW_MEM ? 4 : 14;  // 2 GB 及以下只留 4 帧
  // 帧数不等于内存。1080×1920 一帧解码后约 8 MB，14 帧就是 110 MB ——
  // 手机上再来一张满屏背景就直接被系统杀掉。所以帧数之外再压一道字节上限：
  // 超了就丢最旧的，反正循环播是往前走的，丢的那些下一次绕回来会重新解。
  // 64 MB 是「一张满屏背景 + 几帧视频 + 几张立绘」还能喘气的量级。
  const VIDEO_KEEP_BYTES = (LOW_MEM ? 24 : 64) * 1024 * 1024;
  const videoCache = {};        // key → Image
  const videoKeys = [];         // 最近使用的 key，越靠后越新
  let videoCachedFor = "";      // 当前缓的是哪个视频（换视频就清空）

  function dropVideoCache() {
    for (const k of Object.keys(videoCache)) delete videoCache[k];
    videoKeys.length = 0;
    videoCachedFor = "";
  }

  function videoBytes(img) {
    // 还没解出来的算 0：多半正等着解码，这时候赶它走等于白读一遍
    return (img && img.naturalWidth) ? img.naturalWidth * img.naturalHeight * 4 : 0;
  }

  function touchVideo(key, img) {
    videoCache[key] = img;
    const i = videoKeys.indexOf(key);
    if (i >= 0) videoKeys.splice(i, 1);
    videoKeys.push(key);
    while (videoKeys.length > VIDEO_KEEP) delete videoCache[videoKeys.shift()];
    // 字节上限。至少留 2 帧：正在播的这一帧和下一帧，砍到 0 会黑屏
    let bytes = 0;
    for (const k of videoKeys) bytes += videoBytes(videoCache[k]);
    while (bytes > VIDEO_KEEP_BYTES && videoKeys.length > 2) {
      const k = videoKeys.shift();
      bytes -= videoBytes(videoCache[k]);
      delete videoCache[k];
    }
  }

  function videoSeq() {
    const v = state.video;
    if (!v || !v.name) return null;
    const seq = (pack && pack.videos && pack.videos[v.name]) || null;
    return (seq && seq.length) ? seq : null;
  }

  function videoLoad(name, i) {
    const seq = videoSeq();
    if (!seq) return;
    const key = name + "#" + i;
    if (videoCache[key]) return;
    const img = new Image();
    img.src = seq[i];
    touchVideo(key, img);
  }

  // 进 @video 先把头几帧叫醒：不然第一帧还在读，画面黑一下才出来。
  function warmVideo() {
    const seq = videoSeq();
    if (!seq) { dropVideoCache(); return; }
    if (videoCachedFor !== state.video.name) {
      dropVideoCache();
      videoCachedFor = state.video.name;
    }
    const n = Math.min(3, seq.length);
    for (let i = 0; i < n; i++) videoLoad(state.video.name, i);
  }

  // ---------- 真视频（P131）----------
  // 取复用的那个 <video>：懒建一次，后续换片只换 src，绝不 new 第二个。
  function movieEl() {
    if (movieElRef) return movieElRef;
    const el = document.createElement("video");
    el.setAttribute("playsinline", "");
    el.setAttribute("preload", "metadata");
    el.muted = true;                 // 默认静音：自动播放策略下有声会被拦，出声见 warmMovie
    el.loop = false;
    el.playsInline = true;
    el.style.display = "none";        // 不进文档流：画面由 canvas drawImage 贴上去
    // 解码报错只兜底一次：error 事件后不再重试，避免反复 reload 卡帧。
    el.addEventListener("error", () => {
      if (!movieFallback) { movieFallback = "error"; releaseMovie(); }
    });
    document.body.appendChild(el);
    movieElRef = el;
    return el;
  }

  // 取 pack.movies 里这段视频的 dataURI；没打进成品就回 null（走兜底，不崩）。
  function movieSrc(name) {
    const mv = pack && pack.movies && pack.movies[name];
    return (mv && mv.src) || "";
  }

  // 进 @video（file=）：绑素材、按参数设属性，尝试起播。失败/缺失都落兜底，不抛异常。
  function warmMovie() {
    const v = state.video;
    if (!v || !v.file) return;
    releaseMovie();                  // 先清掉上一段：单实例，不允许两段同时在解
    const src = movieSrc(v.name);
    if (!src) { movieFallback = "notfound"; return; }
    movieFallback = "";
    const el = movieEl();
    el.src = src;
    el.loop = v.loop !== false;
    // 声音：写了 mute 强制静音；低端机也强制静音；否则要等玩家手势过才允许出声。
    const wantSound = !v.mute && !MOVIE_LOW_END && userInteracted && audioOn;
    el.muted = !wantSound;
    el.currentTime = 0;
    el.load();
    const p = el.play();
    if (p && p.catch) {
      p.catch(() => {
        // 被自动播放策略拦下或解码起不来：不重试，静音兜底继续走剧情。
        if (!movieFallback) { movieFallback = "reject"; releaseMovie(); }
      });
    }
  }

  // 释放解码句柄：pause → 去 src → load → 引用/状态置空。切幕、读档、退出都走这里。
  function releaseMovie() {
    if (movieElRef) {
      try { movieElRef.pause(); } catch (e) { /* 元素已坏也别拦着切幕 */ }
      movieElRef.removeAttribute("src");
      try { movieElRef.load(); } catch (e) { /* 同上 */ }
    }
    movieElRef = null;
    if (!movieFallback) movieFallback = "";
  }

  // 兜底：当前背景先画出来，再压一行中性灰蓝小字。深色底，不用橙黄/黄、不用 emoji。
  function drawMovieFallback(reason) {
    drawBackgroundStatic();
    ctx.save();
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#8fa3c0";
    ctx.font = `400 ${Math.round(Math.min(L.viewW, L.viewH) * 0.034)}px ${FACE}`;
    ctx.fillText("本机解不了这段视频", L.viewW / 2, L.viewH / 2);
    ctx.restore();
  }

  // 真视频帧上屏：cover 裁切（同 blitCover 比例）。readyState < 2 先画现有背景，不许黑屏；
  // 低端机把绘制边长压到短边 ≤720（只缩放，不改源分辨率）。
  function drawMovie() {
    const v = state.video;
    if (!v || !v.file) return false;
    if (movieFallback) { drawMovieFallback(movieFallback); return true; }
    const el = movieElRef;
    if (!el || !el.videoWidth || !el.videoHeight) { drawBackgroundStatic(); return true; }
    if (el.readyState < 2) { drawBackgroundStatic(); return true; }
    let iw = el.videoWidth;
    let ih = el.videoHeight;
    if (MOVIE_LOW_END) {
      const short = Math.min(iw, ih);
      if (short > MOVIE_DRAW_SHORT) {
        const k = MOVIE_DRAW_SHORT / short;
        iw = Math.round(iw * k);
        ih = Math.round(ih * k);
      }
    }
    const box = coverBox(iw, ih, L.viewW, L.viewH);
    ctx.drawImage(el, box.dx, box.dy, box.dw, box.dh);
    return true;
  }

  function videoFrameImg() {
    const seq = videoSeq();
    if (!seq) return null;
    const v = state.video;
    const fps = v.fps > 0 ? v.fps : 24;
    const len = seq.length;
    const raw = Math.floor(((performance.now() - (v.t0 || 0)) / 1000) * fps);
    const idx = ((raw % len) + len) % len;
    videoLoad(v.name, idx);
    videoLoad(v.name, (idx + 1) % len);      // 顺手叫下一帧，帧率才跟得上
    const img = videoCache[v.name + "#" + idx];
    if (img && img.complete && img.naturalWidth) return img;
    // 还没读出来就把能用的最近一帧贴上，别黑
    for (let d = 1; d < Math.min(len, VIDEO_KEEP); d++) {
      const prev = videoCache[v.name + "#" + ((idx - d + len) % len)];
      if (prev && prev.complete && prev.naturalWidth) return prev;
    }
    return null;
  }

  function drawBackground() {
    // @video 在的话，它先顶上背景位置（静态 bg 被它盖住，和桌面端一致）
    if (state.video && state.video.file) {
      drawMovie();
      return;
    }
    if (state.video) {
      const frameImg = videoFrameImg();
      if (frameImg) { blitCover(frameImg, 1); return; }
    }
    drawBackgroundStatic();
  }

  // 静态背景那条路（不含视频）：真视频还没解出来 / 兜底时由 drawMovie 调它，先把底铺上。
  function drawBackgroundStatic() {
    // 交叉淡入：旧背景先铺满，新背景按进度盖上去 —— 硬切太生硬
    let t = 1;
    if (state.fadeDur > 0) {
      t = Math.min(1, (performance.now() - state.fadeT0) / state.fadeDur);
      if (t >= 1) { state.fadeDur = 0; state.fadeFromBg = ""; }
    }
    const prevName = state.fadeFromBg;
    const bgName = state.bg;
    const hasBg = !!(bgName && pack.assets && (pack.assets[bgName] || pack.assets[bgName + "_p"]));
    if (prevName && t < 1) blitNamed(prevName, 1);
    if (hasBg) {
      // @transition wipe / slide：新图按方向推进来；dissolve 就是普通淡入
      const mode = state.transMode || "dissolve";
      if (prevName && t < 1 && mode !== "dissolve") {
        ctx.save();
        ctx.beginPath();
        const dir = state.transDir || "左";
        if (dir === "左" || dir === "右") {
          const w = L.viewW * t;
          ctx.rect(dir === "左" ? 0 : L.viewW - w, 0, w, L.viewH);
        } else {
          const h = L.viewH * t;
          ctx.rect(0, dir === "上" ? 0 : L.viewH - h, L.viewW, h);
        }
        ctx.clip();
        blitNamed(bgName, 1);
        ctx.restore();
      } else {
        blitNamed(bgName, prevName && t < 1 ? t : 1);
      }
      return;
    }
    const g = ctx.createLinearGradient(0, 0, 0, L.viewH);
    g.addColorStop(0, "#1a1d2b");
    g.addColorStop(1, "#0b0d14");
    ctx.save();
    ctx.globalAlpha = prevName ? t : 1;
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, L.viewW, L.viewH);
    ctx.restore();
  }

  // P274：@anim 的缓动曲线。电脑端有 22 条（engine/timeline.py），手机端以前一律线性，
  // 同一行 @anim 两边观感不同。这里照 timeline.py 的公式抄一遍，名字与解析器白名单一一对应。
  var EASE = (function () {
    function qi(t) { return t * t; }
    function qo(t) { return 1 - (1 - t) * (1 - t); }
    function qio(t) { return t < 0.5 ? 2 * t * t : 1 - 2 * (1 - t) * (1 - t); }
    function ci(t) { return t * t * t; }
    function co(t) { return 1 - Math.pow(1 - t, 3); }
    function cio(t) { return t < 0.5 ? 4 * t * t * t : 1 - 4 * Math.pow(1 - t, 3); }
    function qti(t) { return t * t * t * t; }
    function qto(t) { return 1 - Math.pow(1 - t, 4); }
    function qtio(t) { return t < 0.5 ? 8 * t * t * t * t : 1 - 8 * Math.pow(1 - t, 4); }
    function si(t) { return 1 - Math.cos(t * Math.PI * 0.5); }
    function so(t) { return Math.sin(t * Math.PI * 0.5); }
    function sio(t) { return 0.5 - 0.5 * Math.cos(Math.PI * t); }
    function ei(t) { return t === 0 ? 0 : Math.pow(2, 10 * t - 10); }
    function eo(t) { return t === 1 ? 1 : 1 - Math.pow(2, -10 * t); }
    function eio(t) {
      if (t === 0) return 0;
      if (t === 1) return 1;
      return 0.5 * (t < 0.5 ? Math.pow(2, 20 * t - 10) : 2 - Math.pow(2, -20 * t + 10));
    }
    var C1 = 1.70158, C3 = C1 + 1, C2 = C1 * 1.525;
    function bi(t) { return C3 * t * t * t - C1 * t * t; }
    function bo(t) { var u = t - 1; return 1 + C3 * u * u * u + C1 * u * u; }
    function bio(t) {
      if (t < 0.5) { var a = 2 * t; return a * a * ((C2 + 1) * a - C2) / 2; }
      var b = 2 * t - 2;
      return (b * b * ((C2 + 1) * b + C2) + 2) / 2;
    }
    return {
      linear: function (t) { return t; },
      none: function () { return 1; },
      ease_in: qi, ease_out: qo, ease_in_quad: qi, ease_out_quad: qo, ease_in_out_quad: qio,
      ease_in_cubic: ci, ease_out_cubic: co, ease_in_out_cubic: cio,
      ease_in_quart: qti, ease_out_quart: qto, ease_in_out_quart: qtio,
      ease_in_sine: si, ease_out_sine: so, ease_in_out_sine: sio,
      ease_in_expo: ei, ease_out_expo: eo, ease_in_out_expo: eio,
      ease_in_back: bi, ease_out_back: bo, ease_in_out_back: bio
    };
  })();

  // @anim 的当前显示值：逐参数补间取进度。@anim 的 x/y 是「1280 宽基准的像素」，
  // 和桌面端同一套数字，所以这里除缩放系数后面统一换算。
  function animDisp(char) {
    const out = {x: 0, y: 0, alpha: 1, scale: 1, rotate: 0, bright: 1};
    const rec = state.anim && state.anim[char];
    if (!rec) return out;
    const now = performance.now();
    for (const p in rec) {
      if (!(p in out)) continue;
      const a = rec[p];
      const k = a.secs > 0 ? Math.max(0, Math.min(1, (now - a.t0) / (a.secs * 1000))) : 1;
      const ease = EASE[a.ease] || EASE.linear;
      out[p] = a.from + (a.to - a.from) * ease(k);
    }
    return out;
  }

  // P74：立绘的常驻微动（呼吸 + 微摆）。
  // 静态 PNG 贴在屏幕上就是「一张画」；真正让角色像活着的是几处几百分点的小动作：
  // 纵向轻轻一起一伏（呼吸）、以脚底为轴极小幅度地晃（重心）。这两个都在 ±1% 量级，
  // 不抢演出——@anim 的位移/缩放叠在它上面，不受影响。
  // 相位按槽位错开，两个角色不会像机器人一样同步。
  function idleMotion(i, t) {
    const ph = i * 1.9;
    const breath = Math.sin(t * 1.05 + ph) * 0.011;   // ±1.1% 纵向
    const sway = Math.sin(t * 0.58 + ph) * 0.009;     // ±0.9%（0.15° 级）
    return { breath, sway };
  }

  // P98：谁在说话，谁亮。
  // 两个人同屏时两张立绘一样亮，玩家得先读对话框上那两个字才知道谁在开口 ——
  // 这是 galgame 最基本的一条表达，之前完全没有。非发言方退到 0.72，
  // 人自然"退后一步"，明暗就替名字把话说完了。
  // 单人场景不动（场上只有一个人时他永远该是亮的）；切换用 120ms 指数补间，
  // 不是"啪"一下跳档。数值放模块级而不是 state：state 会进存档，不该混进表现层。
  const DIMV = {};
  const DIMT = {};
  function spriteDim(char, target, now) {
    if (!char) return 1;
    const cur = DIMV[char] === undefined ? target : DIMV[char];
    const dt = DIMT[char] ? Math.min(0.3, now - DIMT[char]) : 0;
    DIMT[char] = now;
    const v = cur + (target - cur) * (1 - Math.exp(-dt / 0.12));
    DIMV[char] = Math.abs(target - v) < 0.008 ? target : v;
    return DIMV[char];
  }

  const _tintCache = new WeakMap();

  // P478：把一张立绘按 #rrggbb 乘色，返回缓存好的离屏 canvas。
  // 做法和桌面端 BLEND_RGB_MULT 等价：整张 RGB 乘色，alpha 通道原样保留。
  function tintedSprite(img, tint) {
    let bucket = _tintCache.get(img);
    if (!bucket) { bucket = Object.create(null); _tintCache.set(img, bucket); }
    if (bucket[tint]) return bucket[tint];
    const cv = document.createElement("canvas");
    cv.width = img.width;
    cv.height = img.height;
    const c2 = cv.getContext("2d");
    c2.drawImage(img, 0, 0);
    c2.globalCompositeOperation = "multiply";
    c2.fillStyle = tint;
    c2.fillRect(0, 0, cv.width, cv.height);
    // 只保留原图 alpha：再用 destination-in 贴一遍原图
    c2.globalCompositeOperation = "destination-in";
    c2.drawImage(img, 0, 0);
    bucket[tint] = cv;
    return cv;
  }

  // ---------- P479：单对象着色（原作 tint(obj) / anim:tint）----------
  // state.paints[对象] = {color:[r,g,b]|null, alpha, secs}；对象可以是角色名，也可以是 bg / fg / cg。
  // 与桌面端 SceneMixin._paint_value 同一套语义：secs>0 时从上一档线性过渡到新一档，
  // 回到「白 + 不透明」时返回 null，调用方走零成本快路径。
  const _paintTrack = Object.create(null);
  function rgbToHex(rgb) {
    return "#" + rgb.map(function (v) {
      const c = Math.max(0, Math.min(255, Math.round(v))).toString(16);
      return c.length < 2 ? "0" + c : c;
    }).join("");
  }
  function paintValue(target) {
    const paints = state.paints || {};
    const spec = paints[target];
    const key = spec
      ? (spec.color ? spec.color.join(",") : "w") + "|" + spec.alpha + "|" + spec.secs
        + "|" + (spec.mode || "mul") + "|" + (spec.mul ? spec.mul.join(",") : "w")
        + "|" + (spec.hold || 0)
      : "none";
    let tr = _paintTrack[target];
    if (!tr) tr = _paintTrack[target] = {key: null, cur: {rgb: [255, 255, 255], a: 1}};
    const nowP = performance.now();
    if (tr.key !== key) {
      tr.key = key;
      tr.from = {rgb: tr.cur.rgb.slice(), a: tr.cur.a};
      if (!spec) {
        tr.to = {rgb: [255, 255, 255], a: 1, mode: "mul"};
        tr.secs = 0;
      } else {
        tr.to = {rgb: spec.color ? spec.color.slice() : [255, 255, 255],
                 a: (spec.alpha === null || spec.alpha === undefined) ? 1 : Number(spec.alpha),
                 mode: spec.mode || "mul",
                 mul: Array.isArray(spec.mul) ? spec.mul.slice() : null};
        tr.hold = Number(spec.hold) || 0;
        tr.secs = Number(spec.secs) || 0;
      }
      tr.t0 = nowP;
    }
    if (!tr.to) return null;
    // P482：hold>0 = 只挂这么久，到点当作没着色（与桌面端 _paint_value 同口径）
    if (tr.hold > 0 && (nowP - tr.t0) >= tr.hold * 1000) return null;
    const p = tr.secs <= 0 ? 1
      : Math.min(1, Math.max(0, (nowP - tr.t0) / (tr.secs * 1000)));
    const rgb = tr.from.rgb.map(function (v, i) { return v + (tr.to.rgb[i] - v) * p; });
    const a = tr.from.a + (tr.to.a - tr.from.a) * p;
    tr.cur = {rgb: rgb, a: a};
    const white = rgb[0] >= 254.5 && rgb[1] >= 254.5 && rgb[2] >= 254.5;
    const mode = tr.to.mode || "mul";
    // P482：add / mix 档 a 到 0 就是不着色，不能拿「白」当空值
    if (mode === "add" || mode === "mix") {
      if (a <= 0.004) return null;
      return {hex: rgbToHex(rgb), rgb: rgb.slice(), a: a, mode: mode,
              mul: tr.to.mul || null};
    }
    if (white && a >= 0.999) return null;
    return {hex: white ? null : rgbToHex(rgb), rgb: rgb.slice(), a: a, mode: "mul",
            mul: tr.to.mul || null};
  }

  // P482：把 @paint 落到一张图上。返回 {img, a}——乘法档改颜色并乘透明度，
  // 加法档给整张图加一层光（globalCompositeOperation=lighter，只加不减），
  // 人物不会因为 a 变小而变半透明。桌面端 SceneMixin._painted 同口径。
  function additiveSprite(img, rgb, k, mul) {
    // 必须缓存：这几个调用点每帧都会进来一次，不缓存等于每帧新建 canvas，
    // 手机端直接掉帧。键按「图 + 色 + 光强（保留两位）」分桶，和 tintedSprite 一个路数。
    const key = rgbToHex(rgb) + "|" + Math.max(0, Math.min(1, k)).toFixed(2)
      + "|" + (mul ? rgbToHex(mul) : "w");
    let bucket = _tintCache.get(img);
    if (!bucket) { bucket = Object.create(null); _tintCache.set(img, bucket); }
    if (bucket[key]) return bucket[key];
    const cv = document.createElement("canvas");
    cv.width = img.width;
    cv.height = img.height;
    const c2 = cv.getContext("2d");
    c2.drawImage(img, 0, 0);
    if (mul) {
      // mix 档：原作 _ColorMul 那一步，先乘后加
      c2.globalCompositeOperation = "multiply";
      c2.fillStyle = rgbToHex(mul);
      c2.fillRect(0, 0, cv.width, cv.height);
      c2.globalCompositeOperation = "destination-in";
      c2.drawImage(img, 0, 0);
    }
    c2.globalCompositeOperation = "lighter";
    c2.fillStyle = "rgba(" + Math.round(rgb[0]) + "," + Math.round(rgb[1]) + ","
      + Math.round(rgb[2]) + "," + Math.max(0, Math.min(1, k)).toFixed(3) + ")";
    c2.fillRect(0, 0, cv.width, cv.height);
    // 只保留原图 alpha：加法层不能把透明区域也点亮成一块方片
    c2.globalCompositeOperation = "destination-in";
    c2.drawImage(img, 0, 0);
    c2.globalCompositeOperation = "source-over";
    bucket[key] = cv;
    return cv;
  }

  function applyPaint(img, paint) {
    if (!paint || !img) return {img: img, a: 1};
    if (paint.mode === "add" || paint.mode === "mix") {
      return {img: additiveSprite(img, paint.rgb || [255, 255, 255], paint.a,
                                  paint.mode === "mix" ? paint.mul : null), a: 1};
    }
    return {img: paint.hex ? tintedSprite(img, paint.hex) : img, a: paint.a};
  }

  // P480：UI 贴图层（原作 ui_img）。画在场景之上、对话框之下，不跟镜头、不吃调色/模糊。
  // 坐标口径与桌面端 @ui 一致：1920×1080 设计像素、原点左上、x/y 是图心，按画面宽度等比缩放。
  const _uiTrack = {key: null, cur: null};

  function drawUi() {
    const ui = state.ui;
    if (!ui || !ui.name) return;
    let img = getAsset(ui.name);
    if (!img) return;
    // 位移/缩放补间：secs>0 时从上一档线性过来（桌面端 renderer._ui_sync 同口径）
    const key = ui.name + "|" + ui.x + "|" + ui.y + "|" + ui.scale + "|" + (ui.secs || 0) + "|" + (ui.t0 || 0);
    if (_uiTrack.key !== key) {
      const prev = _uiTrack.cur && _uiTrack.cur.name === ui.name ? _uiTrack.cur : null;
      _uiTrack.key = key;
      _uiTrack.cur = {
        name: ui.name,
        from: prev ? {x: prev.x, y: prev.y, s: prev.scale} : null,
        to: {x: Number(ui.x) || 0, y: Number(ui.y) || 0, s: Number(ui.scale) || 1},
        secs: Number(ui.secs) || 0,
        t0: performance.now(),
        x: Number(ui.x) || 0, y: Number(ui.y) || 0, scale: Number(ui.scale) || 1,
      };
    }
    const tr = _uiTrack.cur;
    let x = tr.to.x, y = tr.to.y, s = tr.to.s;
    if (tr.secs > 0 && tr.from) {
      const p = Math.min(1, Math.max(0, (performance.now() - tr.t0) / (tr.secs * 1000)));
      x = tr.from.x + (tr.to.x - tr.from.x) * p;
      y = tr.from.y + (tr.to.y - tr.from.y) * p;
      s = tr.from.s + (tr.to.s - tr.from.s) * p;
      if (p >= 1) tr.from = null;
    }
    tr.x = x; tr.y = y; tr.scale = s;

    let a = Math.max(0, Math.min(1, ui.alpha === undefined ? 1 : Number(ui.alpha)));
    const paint = paintValue("ui_img");   // @paint ui_img 的着色与透明
    if (paint) {
      const ap = applyPaint(img, paint);
      img = ap.img;
      a *= Math.max(0, Math.min(1, ap.a));
    }
    if (a <= 0) return;
    const k = (L.viewW / 1920) * s;       // 设计像素 → 画布像素
    const w = Math.max(1, img.width * k);
    const h = Math.max(1, img.height * k);
    if (a < 1) ctx.globalAlpha = a;
    ctx.drawImage(img, (x * L.viewW) / 1920 - w / 2, (y * L.viewW) / 1920 - h / 2, w, h);
    if (a < 1) ctx.globalAlpha = 1;
  }

  function drawSprites() {
    const list = state.sprites || [];
    if (!list.length) return;
    const n = list.length;
    const baseH = L.spriteH;
    // 竖屏的人要"从头顶到鞋"全露在面板之上：可用高度按「当前」面板现算。
    // 面板是按台词行数收放的（并做了补间），所以一句短台词时人会自动站大一点，
    // 长句把面板顶高又自动收回去 —— 全程连续，不会跳。
    const liveH = L.landscape ? baseH : Math.min(baseH, panelTopY() - 6);
    const k = L.viewW / 1280;   // 剧本里的像素值以桌面 1280 为基准
    const nowT = performance.now() / 1000;
    // 宽屏双栏：立绘槽位限制在右侧立绘栏；窄屏（手机/平板竖屏）占整幅底景。
    const colX = L.wide ? L.spriteColX : 0;
    const colW = L.wide ? L.spriteColW : L.viewW;
    // 按 z 升序绘制（大者在上）；z 相同保持原顺序，旧剧本（无 z）行为不变。
    const order = list.map((sp, i) => ({sp, i}))
      .sort((a, b) => ((a.sp.z || 0) - (b.sp.z || 0)) || (a.i - b.i));
    order.forEach(({sp, i}) => {
      const key = sp.expr ? `${sp.char}_${sp.expr}` : sp.char;
      const rawImg = getAsset(key) || getAsset(sp.char);
      if (!rawImg) return;
      // P478：立绘着色（@show ... tint=#rrggbb）。对应原作 show 的第四个颜色参数，
      // 只乘这一张立绘，和全屏调色层无关。纯色图层最多几张图，按「图+色」缓存。
      let img = sp.tint ? tintedSprite(rawImg, sp.tint) : rawImg;
      // P479：单对象着色叠在 @show 的 tint 之上（剧本中途改色/淡入淡出）
      const paint = paintValue(sp.char);
      if (paint) {
        const ap = applyPaint(img, paint);
        img = ap.img;
      }
      const disp = animDisp(sp.char);
      // N-1：写了 pos/scale 的立绘按桌面端 _sprite_rect 落位：原图 × scale，超屏等比收进，
      // 左/右贴边留 margin；没写 pos/scale 的走旧的槽位均分逻辑，行为不变。
      const hasPos = sp.pos || (Number(sp.scale) > 0);
      // 竖长全身立绘在横屏只画上 62%（头顶到膝），块内外共用，提到外层避免 2137 外泄引用。
      const tall = L.landscape && img.height > img.width * 1.5;
      let h, w, cx, bottom;
      if (hasPos) {
        const sc = (Number(sp.scale) > 0 ? Number(sp.scale) : 1) * (disp.scale > 0 ? disp.scale : 1);
        const availH = L.landscape ? liveH : Math.min(baseH, panelTopY() - 6);
        const availW = colW - Math.round(L.viewW * 0.02);
        const fit = Math.min(availH / img.height, availW / img.width, 1);
        h = Math.max(1, Math.round(img.height * sc * fit));
        w = Math.max(1, Math.round(img.width * sc * fit));
        const margin = Math.round(L.viewW * 0.035); // P493：与桌面端 3.5% 同口径，原来 2% 太贴边
        if (sp.pos === "左") cx = colX + margin + w / 2;
        else if (sp.pos === "右") cx = colX + colW - margin - w / 2;
        else cx = colX + colW / 2;
        cx += (Number(sp.x) || 0) * k + disp.x * k;
        bottom = (L.landscape ? L.viewH : panelTopY() + Math.round(panelHNow() * 0.09))
          + (Number(sp.y) || 0) * k + disp.y * k;
      } else {
        h = liveH * (disp.scale > 0 ? disp.scale : 1) * (L.landscape ? 1 : 0.95);
        // 竖长的全身立绘整张塞进横屏，只剩中间细长一条，人小得像贴纸。
        // 横屏就按 galgame 的常态构图：只画上 62%（头顶到膝），按屏高放大，膝盖以下让对话框压住。
        // 阈值原来写 2.2，是按 368×1400（比例 3.8）那种细长图定的；苏晴这张 872×1915
        // 比例 2.198，刚好卡在边界外 → 不走半身裁切，整人塞进 92% 屏高，看着像站远处。
        // 1.5 覆盖所有竖构图立绘（正常立绘宽高比都 > 1.5）。
        const srcH = tall ? Math.round(img.height * 0.62) : img.height;
        w = img.width * (h / srcH);
        const slotW = colW / n;
        // 横屏单人时人物偏右三分之二处：左边留白给画面，对话框在底部压住腰——
        // 完整居中的话，两侧空得对称又无聊，人贴在正中像证件照。
        // 竖屏两人同屏收到 0.30 / 0.70（三人 0.30/0.50/0.70）：
        // 0.25/0.75 是等分画布，碰到宽一点的立绘（苏晴 872×1915 那种）左边缘顶出屏幕，
        // 半个手肘和头发被裁掉，看着像图放歪了。横屏仍按槽位等分。
        cx = (L.landscape && n === 1)
          ? colX + colW * 0.63 + disp.x * k
          : (L.landscape
              ? colX + slotW * (i + 0.5) + disp.x * k
              : colX + colW * (n >= 2 ? 0.30 + 0.40 * (i / Math.max(1, n - 1)) : 0.5) + disp.x * k);
        // 脚底锚点：竖屏让脚沉进去小半截（panelH 的 9%）——脚贴在面板上沿时，
        // 下面还有一大片地板，看着像浮在半空；让面板压住鞋尖，人才像站在前景。
        // 脚底锚在「当前」面板上沿（面板高度是补间的，不能用布局里那个定值）
        bottom = (L.landscape
          ? L.viewH
          : panelTopY() + Math.round(panelHNow() * 0.09)) + disp.y * k;
      }
      const t0 = (state.spriteAt && state.spriteAt[sp.char]) || 0;
      // P478：进场淡入时长按剧本 fade= 秒；没写 fade 的老剧本仍是 0.26 s，行为不变。
      const fadeDur = Number(sp.fade) > 0 ? Number(sp.fade) : 0.26;
      const fadeIn = t0 ? Math.min(1, (nowT - t0) / fadeDur) : 1;
      if (fadeIn <= 0) return;
      const speaker = state.say && state.say.char;
      // 只有"说话的人自己也在场上"才压别人。旁白、或主角（没有立绘）说话时，
      // 场上所有立绘都保持原亮度 —— 否则每句内心独白都让两个人一起变暗，画面在闪。
      const speakerOnStage = !!(speaker && list.some((x) => x.char === speaker));
      const dimTo = (speakerOnStage && n >= 2 && sp.char && sp.char !== speaker) ? 0.72 : 1;
      const dimV = spriteDim(sp.char, dimTo, nowT);
      const alpha = Math.max(0, Math.min(1, disp.alpha)) * fadeIn
        * Math.max(0, Math.min(1, sp.tint_a === undefined ? 1 : Number(sp.tint_a)))
        * (paint && paint.mode === "mul" ? Math.max(0, Math.min(1, paint.a)) : 1);
      if (alpha <= 0) return;
      const idle = idleMotion(i, nowT);
      ctx.save();
      if (alpha < 1) ctx.globalAlpha = alpha;
      // 压暗用亮度而不是透明度：半透明的苏晴会透出背后的栏杆，成了"幽灵"。
      // brightness 只降她的亮度、仍不透明，才读得出"退后一步"。老设备不支持 filter 时退回 alpha。
      // @anim 的 bright 与压暗共用同一条 filter：分两次赋值后一次会盖掉前一次，只剩半个效果。
      const brightV = dimV * (disp.bright > 0 ? disp.bright : 1);
      const dimOn = dimV < 0.999;
      if (brightV !== 1 || dimOn) {
        if (typeof ctx.filter === "string") ctx.filter = "brightness(" + brightV.toFixed(3)
          + ") saturate(" + (dimOn ? 0.80 + 0.20 * dimV : 1).toFixed(3) + ")";
        else if (dimOn) ctx.globalAlpha = alpha * dimV;
      }
      // 以脚底中心为锚：先落点，再微摆，再呼吸缩放——顺序决定缩放不会把脚抬离地面
      ctx.translate(cx, bottom);
      ctx.rotate(idle.sway + (disp.rotate || 0) * Math.PI / 180);   // 旋转为正即顺时针
      ctx.scale(1 - idle.breath * 0.55, 1 + idle.breath);
      const srcH = hasPos ? img.height : tall ? Math.round(img.height * 0.62) : img.height;
      ctx.drawImage(img, 0, 0, img.width, srcH, -w / 2, -h, w, h);
      ctx.restore();
    });
  }

  // ---------- 前景贴图（P73）----------
  // @fg 是压在场景最上的一层（桌面端在立绘/CG 之上、UI 之下），常用于雨雪、光效、
  // 蒙版这类整屏 PNG。x/y 同样是 1280 基准像素；alpha 是整层透明度。
  // 竖屏下不能像桌面 720p 那样原样贴（1280×720 按宽缩到手机宽只剩顶上一小条），
  // 所以这里 cover 铺满再居中裁，x/y 仍按 1280 基准当偏移用。
  function drawFg() {
    const fg = state.fg;
    if (!fg || !fg.name) return;
    let img = getAsset(fg.name);
    if (!img) return;
    const k = L.viewW / 1280;
    let a = Math.max(0, Math.min(1, fg.alpha === undefined ? 1 : fg.alpha));
    const paint = paintValue("fg");   // P479：前景层单对象着色（@paint fg …）
    if (paint) {
      const ap = applyPaint(img, paint);
      img = ap.img;
      a *= Math.max(0, Math.min(1, ap.a));
    }
    if (a <= 0) return;
    const s = Math.max(L.viewW / img.width, L.viewH / img.height);
    const w = img.width * s;
    const h = img.height * s;
    if (a < 1) ctx.globalAlpha = a;
    ctx.drawImage(img, (L.viewW - w) / 2 + (fg.x || 0) * k,
                  (L.viewH - h) / 2 + (fg.y || 0) * k, w, h);
    if (a < 1) ctx.globalAlpha = 1;
  }

  // ---------- CG（P63）----------
  // @cg 是"全屏一张大图"的演出，桌面端一直有，手机端之前是空白。
  // 语义与桌面端一致：@cg 上图 → 一直盖着（盖住背景和立绘）→ 直到下一条 @bg 才退场。
  function drawCg() {
    if (!state.cg) return;
    let img = getAsset(state.cg);
    if (!img) {
      ctx.fillStyle = "#191c26";
      ctx.fillRect(0, 0, L.viewW, L.viewH);
      ctx.fillStyle = "#7f8798";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.font = `400 ${Math.round(Math.min(L.viewW, L.viewH) * 0.036)}px ${FACE}`;
      ctx.fillText("CG 素材缺失：" + state.cg, L.viewW / 2, L.viewH / 2);
      return;
    }
    // P479：CG 单对象着色（@paint cg …）
    const paint = paintValue("cg");
    if (paint) {
      const ap = applyPaint(img, paint);
      blitCover(ap.img, Math.max(0, Math.min(1, ap.a)));
      return;
    }
    blitCover(img, 1);
  }

  function pathRound(x, y, w, h, r) {
    const rr = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  }

  function roundRect(x, y, w, h, r, fill, alpha) {
    ctx.save();
    if (alpha !== undefined) ctx.globalAlpha = alpha;
    pathRound(x, y, w, h, r);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    ctx.restore();
  }

  // 按当前 ctx.font 把一行字收进 avail 宽：放得下原样返回，放不下就砍到能放并补「…」。
  // 存档格、选项这类"宽度跟着列数变"的文字都该走它，别再 hard slice 字数。
  function ellipsisTo(s, avail) {
    if (avail <= 0) return "";
    if (ctx.measureText(s).width <= avail) return s;
    let n = s.length;
    while (n > 1 && ctx.measureText(s.slice(0, n) + "…").width > avail) n--;
    return s.slice(0, n) + "…";
  }

  /* 面板高度：跟这一句的实际行数走，逐帧补间过渡。
     以前竖屏钉死 1/3 屏：一句两行的话，面板下半截就是一整块空黑，像没填完的表格；
     横屏更难看 —— 一行字顶着一块 280 高的板子。
     P97 又把兜底压了一档：原来不管几句都留 3.5 行（849 高屏上就是 19% 屏高），
     一句话的面板上下各空一大块 —— 那句"再矮会显得话被截断"其实是眼感，不是度量：
     留 1.9 行已经够呼吸。 */
  function panelTargetH() {
    const rows = Math.max(1, Math.min(L.maxTextRows, (state.lines || []).length || 1));
    const nameH = state.say && state.say.char ? Math.round(L.nameSize * 0.9) : 0;
    const contentH = L.padY * 2 + rows * L.lineH + nameH + Math.round(L.fs * 0.6);
    // P101：原来竖屏硬性留 rows + 0.9 行 —— 一句单行台词也撑出将近三行高的面板，
    // 底下那一整块是空的，等于白占了画面。行数是本句已经折好的行数，不会在打字过程中变，
    // 所以高度按实际行数给，只在"至少几行"上留一点呼吸。
    const minRows = L.landscape ? Math.max(1, rows) : Math.max(1.4, rows);
    const minH = L.padY * 2 + L.lineH * minRows + nameH + L.fs * (L.landscape ? 0.45 : 0.6);
    const maxH = L.viewH * (L.landscape ? 0.52 : 0.46);
    return Math.round(Math.max(minH, Math.min(maxH, contentH)));
  }

  function updatePanelH(now) {
    const target = panelTargetH();
    if (!state.panelHc) { state.panelHc = target; state.panelT = now; return; }
    const dt = Math.min(80, Math.max(1, now - (state.panelT || now)));
    state.panelT = now;
    state.panelHc += (target - state.panelHc) * (1 - Math.exp(-dt / 90));
    if (Math.abs(target - state.panelHc) < 1) state.panelHc = target;
  }

  function panelHNow() {
    return Math.round(state.panelHc || L.panelH);
  }

  function panelTopY() {
    return L.viewH - panelHNow() - L.bottom;
  }

  // P101：对话框不再是"贴满左右、压到全黑的一张纸"。
  //
  // 原来面板顶到屏幕左右边、最底 0.97 不透明度 —— 画面最下面那一条被彻底盖掉，
  // 立绘的鞋和地板全部消失，看着像"图被切了一块再贴张黑纸"。
  // 现在三档可切（设置里「对话框」）：
  //   0 经典   贴边、底厚 —— 想读得稳的人用
  //   1 悬浮   左右内缩、上缘全透、底 0.80 —— 画面从面板里透出来（默认）
  //   2 极简   只留文字和一层很薄的压暗，不铺底 —— 想看图的人用
  function dlgStyle() {
    // P485：作品给了面板底色就走矩形档 —— 幕式渐变不画矩形，白底无处可画，只剩白字悬着
    const d0 = cfg("dialogue.default", {}) || {};
    if (/^#[0-9a-f]{6}$/i.test(d0.panel || "")) return 0;
    const s = Number(PREF.dlg);
    return Number.isFinite(s) ? Math.max(0, Math.min(2, Math.trunc(s))) : 1;
  }

  function panelRect() {
    const rows = Math.max(1, Math.min(L.maxTextRows, (state.lines || []).length || 1));
    const h = panelHNow();
    const st = dlgStyle();
    // 宽屏双栏：对话栏左缘/宽度取 layout 给的 dialogCol；非宽屏沿用现有居中几何。
    const panelX = L.wide ? L.dialogColX : L.panelX;
    const panelW = L.wide ? L.dialogColW : L.panelW;
    // 内缩按屏幕宽算（不是按字号），手机上约 9 CSS px，平板约 19 CSS px
    const inset = st === 0 ? 0 : Math.round(L.viewW * (L.landscape ? 0.013 : 0.024));
    // 宽屏用覆盖后的 panelX/panelW；L.panelX / L.panelW 字面是既有非宽屏回退口径。
    const base = {x: L.panelX + inset, y: L.viewH - h - L.bottom,
                  w: L.panelW - inset * 2, h: h, rows: rows, style: st};
    if (L.wide) { base.x = panelX + inset; base.w = panelW - inset * 2; }
    return base;
  }

  /* 「颜色 + 透明度」：角色色要能当半透明底/描边用。
     P519：colorOf() 把皮肤色统一成 rgb(...) 之后，这里要是只认 #rrggbb，
     浅皮面板就会一路掉进默认蓝兜底（rgba(14,99,156)）—— 四页浮层整块变蓝就是这么来的。
     现在 #rrggbb / rgb() / rgba() 三种写法都认，alpha 取调用方给的值。 */
  function hexA(hex, alpha) {
    const s = String(hex || "").trim();
    const m = /^#?([0-9a-f]{6})$/i.exec(s);
    if (m) {
      const v = parseInt(m[1], 16);
      return "rgba(" + ((v >> 16) & 255) + "," + ((v >> 8) & 255) + "," + (v & 255) + "," + alpha + ")";
    }
    const rgb = /^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/i.exec(s);
    if (rgb) return "rgba(" + rgb[1] + "," + rgb[2] + "," + rgb[3] + "," + alpha + ")";
    return "rgba(14,99,156," + alpha + ")";
  }

  /* P520：把作品主色调成"能铺面"的那一支。
     模板给的主色多半是饱和原色（示例工程是一支亮蓝，青瓷是一支纯青），直接当大色块就是一块
     塑料色：深皮上压不住、浅皮上又太跳，标题页那颗亮蓝按钮尤其出戏。这里只做两件事 ——
     降饱和、夹亮度：面用压过的一支，字/线用同色相提亮（深皮）或压深（浅皮）的一支。 */
  function _rgbOf(c) {
    if (Array.isArray(c) && c.length >= 3) return [+c[0], +c[1], +c[2]];
    const s = String(c || "").trim();
    const h = /^#?([0-9a-f]{6})$/i.exec(s);
    if (h) { const v = parseInt(h[1], 16); return [(v >> 16) & 255, (v >> 8) & 255, v & 255]; }
    const m = /^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/i.exec(s);
    return m ? [+m[1], +m[2], +m[3]] : [14, 99, 156];
  }
  function _hslOf(c) {
    const v = _rgbOf(c).map(function (n) { return n / 255; });
    const mx = Math.max(v[0], v[1], v[2]);
    const mn = Math.min(v[0], v[1], v[2]);
    const l = (mx + mn) / 2;
    if (mx === mn) return [0, 0, l];
    const d = mx - mn;
    const s = l > 0.5 ? d / (2 - mx - mn) : d / (mx + mn);
    const h = mx === v[0] ? (v[1] - v[2]) / d + (v[1] < v[2] ? 6 : 0)
      : mx === v[1] ? (v[2] - v[0]) / d + 2 : (v[0] - v[1]) / d + 4;
    return [h * 60, s, l];
  }
  function _hslCss(h, s, l) {
    const c = (1 - Math.abs(2 * l - 1)) * s;
    const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
    const m = l - c / 2;
    const seg = h < 60 ? [c, x, 0] : h < 120 ? [x, c, 0] : h < 180 ? [0, c, x]
      : h < 240 ? [0, x, c] : h < 300 ? [x, 0, c] : [c, 0, x];
    const f = function (n) { return Math.round((n + m) * 255); };
    return "rgb(" + f(seg[0]) + "," + f(seg[1]) + "," + f(seg[2]) + ")";
  }
  function accentFaces(base, pale) {
    const hsl = _hslOf(base);
    const s = Math.min(hsl[1], pale ? 0.50 : 0.46);
    return {
      fill: _hslCss(hsl[0], s, pale ? 0.36 : 0.46),
      ink: _hslCss(hsl[0], Math.min(0.88, s + 0.18), pale ? 0.30 : 0.76),
    };
  }

  /* 面板底色（只给经典档用）：原来是一块死黑（rgba(10,12,18,.90)）压在背景上，边缘像贴了张黑纸。
     P97：上缘化开、往下才压实 —— 顶上不会留一条亮带。
     P101：1/2 两档根本不走矩形（drawPanel 里铺全宽渐变），底只有经典档需要，所以这里不再分档。 */
  function panelFill(x, y, w, h, tint, alpha) {
    // P485：作品写了 panel=#rrggbb 就照它画（原作 @box style=light 是白底）；P499 原来钉死 0.97，3% 透出身后暗立绘，白底上是一块灰渍，透明度改由 skin 的 panel_alpha 给
    if (tint) return hexA(tint, typeof alpha === "number" ? Math.max(0, Math.min(1, alpha)) : 0.97);
    const g = ctx.createLinearGradient(0, y, 0, y + h);
    if (PREF.read === "light") {
      g.addColorStop(0, "rgba(245,240,229,.95)");
      g.addColorStop(1, "rgba(245,240,229,.99)");
      return g;
    }
    g.addColorStop(0, "rgba(14,17,26,0)");
    g.addColorStop(0.08, "rgba(12,15,23,.86)");
    g.addColorStop(1, "rgba(7,9,14,.90)");
    return g;
  }

  /* 上缘那道线不许等亮度：等亮度就是一条白描边，看着像网页卡片。
     中间亮、两头收进去，才像光落在边上。 */
  function panelHairline(x, y, w, r, alpha) {
    const a1 = typeof alpha === "number" ? alpha : 0.13;
    ctx.save();
    const g = ctx.createLinearGradient(x + r, 0, x + w - r, 0);
    g.addColorStop(0, "rgba(255,255,255,0)");
    g.addColorStop(0.5, "rgba(255,255,255," + a1 + ")");
    g.addColorStop(1, "rgba(255,255,255,0)");
    ctx.strokeStyle = g;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x + r, y + 0.5);
    ctx.lineTo(x + w - r, y + 0.5);
    ctx.stroke();
    ctx.restore();
  }

  function drawPanel(vis) {
    const rect = panelRect();
    const x = rect.x;
    const y = rect.y;
    const w = rect.w;
    const h = rect.h;
    const radius = Math.max(vis.radius, 16);
    const skin = vis.panel.image && getAsset(vis.panel.image);
    const classic = rect.style === 0;
    // P101：1 幕 / 2 字幕 —— 两档都不画矩形（半透明矩形会随背景亮暗露边，全宽渐变不会），
    // 幕压到 0.86 / 字幕只到 0.55，白字落在亮地板上也读得清。
    if (rect.style >= 1) {
      const top = L.viewH * (rect.style === 1 ? 0.46 : 0.52);
      const light = PREF.read === "light";
      const g = ctx.createLinearGradient(0, top, 0, L.viewH);
      if (light) {
        // 浅色阅读不能只换文字：幕/字幕本来就是深色渐变，深字落上去等于没写。
        const c = "245,240,229";
        g.addColorStop(0, "rgba(" + c + ",0)");
        g.addColorStop(0.40, "rgba(" + c + "," + (rect.style === 1 ? 0.58 : 0.44) + ")");
        g.addColorStop(0.72, "rgba(" + c + "," + (rect.style === 1 ? 0.90 : 0.74) + ")");
        g.addColorStop(1, "rgba(" + c + "," + (rect.style === 1 ? 0.97 : 0.84) + ")");
      } else if (rect.style === 1) {
        g.addColorStop(0, "rgba(5,7,12,0)");
        g.addColorStop(0.40, "rgba(5,7,12,.32)");
        g.addColorStop(0.72, "rgba(5,7,12,.64)");
        g.addColorStop(1, "rgba(5,7,12,.86)");
      } else {
        g.addColorStop(0, "rgba(5,7,12,0)");
        g.addColorStop(0.50, "rgba(5,7,12,.20)");
        g.addColorStop(1, "rgba(5,7,12,.55)");
      }
      ctx.save();
      ctx.fillStyle = g;
      const ty0 = Math.round(top);
      ctx.fillRect(0, ty0, L.viewW, L.viewH - ty0);
      ctx.restore();
      return rect;
    }
    // 先垫一层不透明底：贴图皮肤本体常是半透明 PNG，不垫的话背景/立绘会透上来，
    // 台词就不好读了（桌面端皮肤是在底板上叠的，这里保持同样的观感）。
    // P97：不再挂大投影 —— 幕式面板靠渐变和画面接续，再加一圈阴影又变回"纸片"。
    roundRect(x, y, w, h, radius, panelFill(x, y, w, h, vis.panelTint, vis.panel.alpha));
    if (skin) {
      ctx.save();
      ctx.globalAlpha = vis.panel.alpha;
      drawNineSlice(skin, x, y, w, h, sliceOf(vis.panel.slice),
                    Math.max(0.8, L.fs / 42));
      ctx.restore();
      const tex = vis.panel.texture && getAsset(vis.panel.texture);
      if (tex && vis.panel.texAlpha > 0) {
        ctx.save();
        ctx.globalAlpha = vis.panel.texAlpha * vis.panel.alpha;
        ctx.beginPath();
        ctx.rect(x, y, w, h);
        ctx.clip();
        ctx.fillStyle = ctx.createPattern(tex, "repeat");
        ctx.fillRect(x, y, w, h);
        ctx.restore();
      }
    } else if (!vis.panelTint) {   // P485：作品给了底色时这层不盖，否则等于把白框涂黑
      roundRect(x, y, w, h, radius, vis.surface, vis.bgAlpha);
    }
    if (vis.border && ctx.roundRect) {   // P494 模板描边（老浏览器没有 roundRect 就跳过，不画成直角框）
      ctx.save(); ctx.strokeStyle = vis.border; ctx.lineWidth = Math.max(1, Math.round(L.fs * 0.05));
      ctx.beginPath(); ctx.roundRect(x, y, w, h, radius); ctx.stroke(); ctx.restore();
    }
    if (!L.landscape) panelHairline(x, y, w, radius);
    return rect;
  }

  // 正文左缘：换行是按 L.textW 折的（宽度契约在 layout 里），面板内缩之后
  // 不能再拿 rect.x + padX 当起点 —— 那样左右留白一宽一窄。按面板居中放正文带。
  function textLeft(rect) {
    return rect.x + Math.round((rect.w - L.textW) / 2);
  }

  // P495：名字牌只画两处——对话框里、引号台词面板里；以前网页端无条件画牌，
  // 桌面端只画一行字，同一个工程两端名字长得不一样。现在都看 nameChip 这条键。
  function drawNamePlate(ctx, vis, say, x, y, h, bg) {
    const fs = Math.round(L.nameSize * 0.86);
    const tint = say.color || vis.accentInk;
    ctx.save();
    ctx.font = `600 ${fs}px ${FACE}`;
    const tw = ctx.measureText(say.char).width;
    if (vis.nameChip) {
      const pw = tw + Math.round(h * 0.66) * 2 + Math.round(h * 0.34);
      roundRect(x, y, pw, h, Math.round(h * 0.30), bg);
      roundRect(x + Math.round(h * 0.28), y + Math.round(h * 0.20), Math.max(2, Math.round(h * 0.105)),
                h - Math.round(h * 0.40), 2, hexA(tint, 0.92));
    }
    ctx.fillStyle = vis.nameColor || (vis.panelPale ? "#1a1a1a" : "rgba(242,246,255,.96)");
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(say.char, x + (vis.nameChip ? Math.round(h * 0.28) + Math.round(h * 0.34) : 0), y + h / 2 + 1);
    ctx.restore();
  }

  function drawDialogue(vis) {
    if (!state.say || !state.lines) return;
    // 选项出现时不画对话框：否则上一句面板会压住选项（横屏 390 高时尤其明显）
    if (state.choice) return;
    const rect = drawPanel(vis);
    const say = state.say;
    // 宽屏双栏（L.wide）时对话栏只有 dialogColW 宽，而折行是按整幅 L.textW 折的：
    // 800 宽的栏里塞 1224 宽的行，正文会从左边跑出屏幕（900×600 实测 x=-126，
    // 整句看不见，只剩右边那颗「继续」圆点）。这里按栏内实际宽度重折一次；P499 作者没写 pad_x 时 padX 是 0，宽屏分支下正文贴左缘压圆角，补 0.9 字高下限（作者写更大值以作者为准）。
    const padX = Math.max(vis.panel.padX, Math.round(L.fs * 0.9));
    const innerW = Math.max(L.fs * 6, rect.w - padX * 2);
    let lines = state.lines;
    const narrowed = innerW < L.textW - 1;
    if (narrowed) {
      lines = wrap(CORE.stripRich(say.text || ""), innerW);
      state.lines = lines;      // 同一句下一帧还要用，别每帧重算
    }
    // 左缘：非双栏时直接用 textLeft(rect)，它已经把正文带在面板里居中好了。
    // 这里原来又额外缩进了一次 padX，左边留白 112、右边 0，
    // 手机 390×844 实测右缘正好压在面板边上——读者看到的是「字挤在右边没处放」。
    const tx0 = narrowed ? rect.x + padX : textLeft(rect);
    // 名字占用的高度必须与 panelTargetH() 预留的一致，否则多出的空白会把面板撑松
    const nameH = say.char ? Math.round(L.nameSize * 0.9) : 0;

    if (nameH) drawNamePlate(ctx, vis, say, tx0, rect.y + L.padY + vis.panel.padY, nameH,
                             vis.panelPale ? "rgba(0,0,0,.055)" : "rgba(255,255,255,.075)");

    const shown = typedCount();
    let left = shown;
    ctx.globalAlpha = 1;   // 面板/皮肤绘制可能留下半透明状态，台词必须不透明
    ctx.font = `${L.fs}px ${FACE}`;
    ctx.textBaseline = "top";
    // P465：逐段绘制。state.lines 是按去标签后的纯文本折的，这里把样式按可视字符
    // 映射回每一行（rich），逐段设字体/颜色再画；打字机仍按可视字符截断。
    const rich = CORE.richLines(say.text || "", lines);
    const tx = tx0;
    const maxRows = Math.min(rect.rows, L.maxTextRows);
    // 垂直居中：面板高度是按行数补间的（短句的面板本来就矮），
    // 再顶着上沿排，底下那块永远多出一截。居中后短句上下留白相等，
    // 行数接近上限时自动退化成顶对齐。
    const innerTop = rect.y + L.padY + vis.panel.padY + nameH;
    const innerH = rect.h - (L.padY + vis.panel.padY) * 2 - nameH;
    const textH = Math.min(maxRows, lines.length) * L.lineH;
    const ty = innerTop + Math.max(0, Math.round((innerH - textH) / 2));
    for (let i = 0; i < lines.length && i < maxRows; i++) {
      const line = lines[i];
      let remain = Math.max(0, Math.min(line.length, left));
      left -= line.length;
      if (!remain) continue;
      const row = rich[i] || [];
      ctx.save();
      ctx.shadowColor = "rgba(0,0,0,.55)";
      ctx.shadowBlur = 8;
      ctx.shadowOffsetY = 2;
      ctx.fillStyle = vis.textColor;
      let x = tx;
      for (let k = 0; k < row.length && remain > 0; k++) {
        const chunk = row[k];
        let part = chunk.text;
        if (part.length > remain) part = part.slice(0, remain);
        remain -= part.length;
        if (!part) continue;
        const style = (chunk.italic ? "italic " : "") + (chunk.bold ? "600 " : "");
        ctx.font = `${style}${L.fs}px ${FACE}`;
        ctx.fillStyle = chunk.color || vis.textColor;
        ctx.fillText(part, x, ty + i * L.lineH);
        x += ctx.measureText(part).width;
      }
      ctx.restore();
    }

    // 继续提示：打字完成 / 没有选项时
    if (!state.choice && shown >= totalChars(state.lines)) {
      // 位置跟内容走：一行字的面板变矮了，圆点要贴着字下面，否则会落在面板底部那块空白里
      const ax = rect.x + rect.w - Math.round(L.fs * 1.05);
      const ay = Math.min(rect.y + rect.h - Math.round(L.fs * 0.72),
                          ty + textH + Math.round(L.fs * 0.5));
      // 一个会呼吸的小圆点，比原来的实心三角安静；半径和亮度都再收一档，
      // 它只是"这一句读完了"，不是按钮
      const pulse = 0.35 + 0.35 * (0.5 + 0.5 * Math.sin(performance.now() / 420));
      ctx.save();
      ctx.globalAlpha = pulse;
      ctx.fillStyle = vis.accentInk;
      ctx.beginPath();
      ctx.arc(ax, ay, Math.max(3, Math.round(L.fs * 0.20)), 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  }

  /* 选项时的压暗层：要在对话框之前画，否则连台词一起压暗（原来就压在台词上，字看不清）*/
  function drawChoiceVeil() {
    if (!state.choice) return;
    ctx.save();
    ctx.globalAlpha = 1;
    // P129：竖屏有底部整块板兜着，压暗可以轻一档 —— 0.56 是给"选项浮在画面中间"
    // 那套用的，板上之后再压这么重，人物的脸就沉进黑里了。
    ctx.fillStyle = L.landscape ? "rgba(6,8,12,.56)" : "rgba(6,8,12,.42)";
    ctx.fillRect(0, 0, L.viewW, L.viewH);
    ctx.restore();
  }

  /* 选项几何：编辑器「选项按钮」组里的 4 个数值 + 2 个颜色。
     数值按 1280 设计稿写，这里换算到当前画布；没写 / 等于默认时和以前完全一样。 */
  function clampN(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

  function choiceGeom() {
    const c = cfg("ui.choices", {}) || {};
    const dw = Number(c.width) || 0;
    const dh = Number(c.row_height) || 0;
    const dg = c.dialog_gap !== undefined ? Number(c.dialog_gap)
      : (c.gap !== undefined ? Number(c.gap) : 40);
    const dr = Number(c.radius) || 0;
    // 宽屏双栏：选项宽度取 choiceColW；非宽屏沿用 choiceW。
    const bwRef = L.wide ? L.choiceColW : L.choiceW;
    const bw = dw ? Math.round(clampN(bwRef * (dw / 420), L.viewW * 0.5, L.viewW * 0.94)) : bwRef;
    const bh = dh ? Math.round(clampN(L.choiceH * (dh / 52), L.fs * 2.2, L.fs * 4.2)) : L.choiceH;
    const dgr = Number.isFinite(dg) ? dg / 40 : 1;   // dialog_gap = 选项组离对话区多远
    // P89：0.66 -> 0.71。竖屏选项块以下原来空掉近四分之一屏（立绘脚与地板都在下面），
    // 往下挪一点让「在答什么 + 按钮」更像一整个重心，而不是浮在半空。
    const centerY = Math.round(clampN(L.viewH * (0.71 - (dgr - 1) * 0.12),
                                      L.viewH * 0.44, L.viewH * 0.88));
    const sg = c.gap === undefined ? 34 : Number(c.gap);   // gap = 选项之间的缝
    const gap = Number.isFinite(sg) ? Math.max(0, Math.round(L.choiceGap * (sg / 34))) : L.choiceGap;
    const radius = dr ? Math.min(Math.round(dr * 1.6), Math.round(bh / 2)) : 14;
    return {
      bw: bw, bh: bh, gap: gap, radius: radius, centerY: centerY,
      bg: String(c.bg || "").trim(),
      fg: String(c.fg || "").trim(),
    };
  }

  /* 竖屏选项板（P129）。

     原来竖屏是「名字牌一块 + 问句一团暗晕 + 两张卡片」三样东西各自浮在角色身上：
     名字牌压在裙子上、问句横在地板上、卡片又压在腿上，视线被切成三段，
     而且卡片本身没有和「刚才那句问话」连在一起 —— 玩家看到的是两个孤立的条。

     现在合成一块：底部起一张板和对话框同宽同质感，板上沿依次是
     名字牌 → 问句（一行）→ 分隔线 → 选项列表行。
     一句话就能读完「谁问的 · 问什么 · 能选什么」，重心落在底部一个整块上。 */
  function drawChoicesBoard(vis) {
    const say = state.say || {};
    const opts = state.choice || [];
    const n = opts.length;
    if (!n) return;
    const light = PREF.read === "light";
    // P497：竖屏选项板以前用的是 panelFill（读模式那套深/浅底），不认皮肤；
    // 青瓷这种浅底皮肤下文字是深色，落在深底板上等于看不见（390×844 实测整排选项消失）。
    // 现在跟对话框同一个底：皮肤给了 surface 就用皮肤底色，没给才退回 panelFill。
    const ink = (vis.panelPale || (light && !vis.panelTint)) ? "33,29,23" : "255,255,255";

    const qfs = Math.round(L.fs * 0.95);
    const padX = Math.round(L.fs * 1.1);
    const padTop = Math.round(L.fs * 1.05);
    const padBot = Math.round(L.fs * 0.85);
    // P506：手机横屏（844×390 这种矮屏）整板横跨时占掉七成高度，立绘只剩上半身。
    // 收到 0.62 屏宽、贴左，右边留出人物。
    // 判据用物理 CSS 高（L.viewH 是逻辑值，短边恒 1080，直接比 520 永远不成立）。
    const cssH = L.viewH * (L.scale || 1);
    const narrow = L.landscape && cssH < 520;
    const w = narrow ? Math.round(L.viewW * 0.62) : L.panelW;
    const x = L.panelX;
    // 注意：这个文件里的范围收口叫 clampN（不是 clamp，那个是 layout 里的）
    const rowH = Math.round(clampN(L.fs * 3.1, narrow ? 86 : 118, 200));

    // 问句：整句重折，最多两行。以前只取折好的最后一行（state.lines 尾段），
    // 句子在对话框里被折成两截时，板上就只剩后半句 —— 竖屏实测只剩
    // 「话，几行字就写清了。」孤零零一行，看着像板子吃字。
    const innerW = w - padX * 2;
    ctx.save();
    ctx.font = `${qfs}px ${FACE}`;
    const qRaw = CORE.stripRich(say.text || "");
    const qAll = qRaw ? wrap(qRaw, innerW) : [];
    const qWrap = qAll.length > 2
      ? [qAll[0], qAll[1].replace(/[，。！？、]?$/, "…")]
      : qAll;
    ctx.restore();
    const qH = qWrap.length ? Math.round(qfs * 1.30) * qWrap.length : 0;

    const nameH = say.char ? Math.round(L.nameSize * 0.95) : 0;
    const nameGap = say.char ? Math.round(L.fs * 0.50) : 0;
    const qGap = qWrap.length ? Math.round(L.fs * 0.70) : 0;
    const rowsH = n * rowH;

    const h = padTop + nameH + nameGap + qH + qGap + rowsH + padBot;
    // 矮屏把高度上限放到 0.78：行高已经收到 86，内容不再溢出板外，不用再靠截断兜底
    const y = L.viewH - Math.min(h, Math.round(L.viewH * (narrow ? 0.78 : 0.62))) - L.bottom;
    const radius = Math.max(vis.radius, 18);

    // 板：和对话框同一套底（皮肤给了 panel 色就用它 + 同一支不透明度，没给才退回 panelFill）
    if (vis.panelTint) roundRect(x, y, w, h, radius, vis.panelTint, vis.bgAlpha);
    else roundRect(x, y, w, h, radius, panelFill(x, y, w, h));
    if (vis.border && ctx.roundRect) {   // P497：模板描边要跟对话框同口径，别只描正文那块
      ctx.save(); ctx.strokeStyle = vis.border; ctx.lineWidth = Math.max(1, Math.round(L.fs * 0.05));
      ctx.beginPath(); ctx.roundRect(x, y, w, h, radius); ctx.stroke(); ctx.restore();
    }
    panelHairline(x, y, w, radius);

    let cy = y + padTop;

    // 名字：和对话框共用同一套画法（名字牌开/关都看 nameChip）
    if (say.char) {
      drawNamePlate(ctx, vis, say, x + padX, cy, nameH, "rgba(" + ink + ",.075)");
      cy += nameH + nameGap;
    }

    // 问句：左对齐贴着板的正文左缘
    if (qWrap.length) {
      ctx.save();
      ctx.font = `${qfs}px ${FACE}`;
      ctx.fillStyle = vis.panelPale ? "rgba(33,29,23,.86)" : "rgba(226,233,246,.86)";
      ctx.textAlign = "left";
      ctx.textBaseline = "top";
      qWrap.forEach((ln, i) => ctx.fillText(ln, x + padX, cy + i * Math.round(qfs * 1.30)));
      ctx.restore();
      cy += qH + qGap;
    }

    // 选项列表：通栏一行一条，行间一条发丝线；不是「按钮」而是「可以选的那几行」
    const rowsTop = cy;
    for (let i = 0; i < n; i++) {
      const ry = rowsTop + i * rowH;
      const rr = L.landscape ? 12 : 10;
      // 行底：极淡的一层，只用来区分"这一行可点"
      roundRect(x + padX * 0.5, ry + 4, w - padX, rowH - 8, rr,
                i === 0 ? "rgba(" + ink + ",.055)" : "rgba(" + ink + ",.038)");
      // 行间发丝线（手账里"一行一行"的感觉，比给每行描边框安静）
      if (i > 0) {
        ctx.save();
        ctx.strokeStyle = "rgba(" + ink + ",.09)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x + padX, ry);
        ctx.lineTo(x + w - padX, ry);
        ctx.stroke();
        ctx.restore();
      }
      // 左侧 accent 竖条（和对话框名牌同一个色，眼睛知道"这两块是一家的"）
      ctx.fillStyle = vis.accentInk;
      ctx.fillRect(x + padX, ry + Math.round(rowH * 0.26),
                   Math.round(L.fs * 0.11), Math.round(rowH * 0.48));

      // 文字：左对齐，超宽自动缩字号，不换行（一行一条才读得快）
      const tx = x + padX + Math.round(L.fs * 0.42);
      const twMax = w - padX * 2 - Math.round(L.fs * 0.42);
      const tfs = fitFont(String(opts[i].text || ""), twMax, Math.round(L.fs * 1.02), "500");
      ctx.save();
      ctx.font = `500 ${tfs}px ${FACE}`;
      ctx.fillStyle = vis.textColor;
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillText(String(opts[i].text || ""), tx, ry + rowH / 2);
      ctx.restore();

      state.choiceRects.push({x: x, y: ry, w: w, h: rowH, idx: i,
                              text: opts[i].text, target: opts[i].target});
    }
  }

  function drawChoices(vis) {
    state.choiceRects = [];
    if (!state.choice) return;
    // P505：横屏也走底部整块板。原来横屏是「一团径向暗晕当问句底 + 浮在画面中部的按钮」，
    // 问句居中折断、暗晕在青瓷这种浅底皮肤上就是一块黑斑，实拍比对话框糙一档。
    // 整板跟对话框同底同宽，名字牌 → 问句 → 行列表一路下来，横竖屏读法一致。
    drawChoicesBoard(vis);
  }

  /* 标题页封面：优先用打包时挑好的那张（按文件体积算出的最大背景图），
     没有就退回"名字里带 bg 的" —— 但不再从 assets 里抓第一张，
     那常常是程序画的占位图，标题页会变成一堵空墙。 */
  function titleCover() {
    if (pack && pack.cover) {
      // 竖屏优先用封面的竖版构图，没有就主图（配合锚点裁）
      if (!L.landscape && getAsset(pack.cover + "_p")) return getAsset(pack.cover + "_p");
      if (getAsset(pack.cover)) return getAsset(pack.cover);
    }
    const names = Object.keys(assets).filter(n => /bg|cover/i.test(n) && !/_p$/.test(n));
    return names.length ? getAsset(names[0]) : null;
  }

  /* P255：标题页的封面柔化只做一次。
     原来是每帧 ctx.filter = "blur(3px)" 再铺全屏 —— 那是一次全屏高斯，手机 GPU 上
     很贵，而标题页恰恰是"最静止"的一屏（人停在那儿看标题，画面却在每帧糊一遍）。
     现在先糊到一张离屏画布，之后每帧只 drawImage；画布尺寸变了（转屏 / 画质档位）才重做。 */
  let _titleBlur = null;
  function titleCoverBlur(img) {
    if (_titleBlur && _titleBlur.img === img &&
        _titleBlur.w === canvas.width && _titleBlur.h === canvas.height) {
      return _titleBlur.cv;
    }
    const cv = document.createElement("canvas");
    cv.width = canvas.width;
    cv.height = canvas.height;
    const c2 = cv.getContext("2d");
    if (!c2) return null;
    const k = cv.width / L.viewW;                    // 逻辑坐标 → 像素
    const m = sceneMargin();
    const scale = Math.max(L.viewW / img.width, L.viewH / img.height) * m;
    const dw = img.width * scale * k;
    const dh = img.height * scale * k;
    // blur 半径跟像素走：低画质档 k 小，就少糊一点，视觉和以前等价
    if (typeof c2.filter === "string") c2.filter = "blur(" + Math.max(1, 3 * k).toFixed(1) + "px)";
    c2.drawImage(img, (cv.width - dw) / 2, (cv.height - dh) / 2, dw, dh);
    _titleBlur = { img: img, w: canvas.width, h: canvas.height, cv: cv };
    return cv;
  }

  /* 字号自适应：长标题缩字号比换行更稳（换行会把底部卡片撑高） */
  function fitFont(text, maxW, fs, weight) {
    let f = fs;
    ctx.font = `${weight} ${f}px ${FACE}`;
    while (f > 12 && ctx.measureText(text).width > maxW) {
      f -= 1;
      ctx.font = `${weight} ${f}px ${FACE}`;
    }
    return f;
  }

  function drawTitle() {
    const W = L.viewW, H = L.viewH, u = Math.min(W, H);
    const land = W > H;
    // P336：开场不硬切一整屏。标题、按钮、背景一起从暗处浮上来 650ms；
    // 只在刚进标题页时播一次，回标题/重开都重新起。
    if (!state.titleT0) state.titleT0 = performance.now();
    const ta = Math.min(1, (performance.now() - state.titleT0) / 650);
    ctx.save();
    ctx.globalAlpha = 0.18 + 0.82 * ta;
    ctx.translate(0, Math.round((1 - ta) * u * 0.018));
    const vis = visual();

    const cover = titleCover();
    if (cover) {
      // 不糊死：只轻微柔化，否则抽象背景整屏糊成一堵灰墙，什么也看不出来
      // P255：糊在离屏画布上做一次（见 titleCoverBlur），这里只贴；
      // 拿不到离屏上下文时退回老路，宁可多花一次也不空一屏。
      const blurred = titleCoverBlur(cover);
      if (blurred) {
        ctx.drawImage(blurred, 0, 0, L.viewW, L.viewH);
      } else {
        ctx.save();
        ctx.filter = "blur(3px)";
        blitCover(cover, 1);
        ctx.restore();
        ctx.filter = "none";
      }
      const rv = ctx.createRadialGradient(W / 2, H * 0.26, 0, W / 2, H * 0.26, Math.max(W, H) * 0.78);
      rv.addColorStop(0, "rgba(9,11,17,.12)");
      rv.addColorStop(.60, "rgba(9,11,17,.38)");
      rv.addColorStop(1, "rgba(9,11,17,.86)");
      ctx.fillStyle = rv;
      ctx.fillRect(0, 0, W, H);
      const gb = ctx.createLinearGradient(0, H * 0.42, 0, H);
      gb.addColorStop(0, "rgba(9,11,17,0)");
      gb.addColorStop(1, "rgba(9,11,17,.78)");
      ctx.fillStyle = gb;
      ctx.fillRect(0, H * 0.42, W, H * 0.58);
    } else {
      const g0 = ctx.createLinearGradient(0, 0, 0, H);
      g0.addColorStop(0, "#1a1f2e");
      g0.addColorStop(1, "#07080d");
      ctx.fillStyle = g0;
      ctx.fillRect(0, 0, W, H);
      const rg = ctx.createRadialGradient(W / 2, H * 0.22, 0, W / 2, H * 0.22, Math.max(W, H) * 0.62);
      rg.addColorStop(0, hexA(vis.accentFill, 0.20));
      rg.addColorStop(1, hexA(vis.accentFill, 0));
      ctx.fillStyle = rg;
      ctx.fillRect(0, 0, W, H);
    }

    // 横屏标题页：光有一张卡片 + 一片（被压暗的）背景，看着像启动屏不像作品页。
    // 把工程里的全身立绘右侧立一个当主视觉，左边卡片就是标题，右边是人 —— 一眼是 galgame。
    if (land) {
      // 立绘的判据不能用名字：打包后键就是「角色_表情」（林晚_微笑），
      // 剧本里的「全身」前缀不会出现在键里。按构图比例认 —— 竖长图 + 不是背景/CG。
      const heroName = Object.keys(assets).find(n => {
        const im = getAsset(n);
        if (!im || !im.width || !im.height) return false;
        if (/^(bg|cover|cg|title)/i.test(n)) return false;
        return im.height > im.width * 1.4;
      });
      const hero = heroName && getAsset(heroName);
      if (hero && hero.width && hero.height) {
        const tallSrc = hero.height > hero.width * 2.2;
        const srcH = tallSrc ? Math.round(hero.height * 0.66) : hero.height;
        const hh = H * 0.97;
        const hw = hero.width * (hh / srcH);
        ctx.save();
        ctx.globalAlpha = 0.97;
        ctx.drawImage(hero, 0, 0, hero.width, srcH, W * 0.72 - hw / 2, H - hh, hw, hh);
        ctx.restore();
      }
    }

    // P85 之后存档搬到了 myonl:v2:save:<作品指纹>（一份记录装 6 格 + 自动档），
    // 这里却还在看旧版的单键，于是"继续游戏"永远不出现 —— 玩家只能从头开始。
    // 现在按新结构判断：有自动档或任意一格手动档，标题页就给「继续游戏」。
    let hasSave = false;
    try {
      const d = storeRead();
      hasSave = !!(d && (d.auto || Object.keys(d.slots || {}).length));
    } catch (e) { hasSave = false; }

    // P97：竖屏不要卡片。
    // 一张圆角板贴在底边，无论怎么调圆角和透明度，它都是"网页落地页"的样子 ——
    // 因为它把画面切成了"上半张图 + 下半块板"。改成整宽渐隐：画面完整留到最后一行，
    // 字站在暗处。横屏保留卡片，因为右边站着立绘，左边需要一块压得住的板。
    const k = W / (window.innerWidth || W);
    const cardX = land ? W * 0.05 : 0;
    const cardW = land ? Math.min(W * 0.42, 380 * k) : W;
    const cardH = land ? H * 0.44 : H * 0.50;
    const cardY = land ? (H - cardH) / 2 : H - cardH;

    if (land) {
      const cg = ctx.createLinearGradient(0, cardY, 0, cardY + cardH);
      cg.addColorStop(0, "rgba(20,24,33,.66)");
      cg.addColorStop(0.18, "rgba(17,20,28,.90)");
      cg.addColorStop(1, "rgba(9,11,16,.97)");
      roundRect(cardX, cardY, cardW, cardH, 24 * k, cg);
      const hg = ctx.createLinearGradient(cardX + 40 * k, 0, cardX + cardW - 40 * k, 0);
      hg.addColorStop(0, "rgba(255,255,255,0)");
      hg.addColorStop(0.5, "rgba(255,255,255,.14)");
      hg.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = hg;
      ctx.fillRect(cardX + 40 * k, cardY, cardW - 80 * k, Math.max(1, k));
    } else {
      const vg = ctx.createLinearGradient(0, cardY, 0, H);
      vg.addColorStop(0, "rgba(6,8,12,0)");
      vg.addColorStop(0.30, "rgba(6,8,12,.42)");
      vg.addColorStop(0.62, "rgba(6,8,12,.84)");
      vg.addColorStop(1, "rgba(5,7,11,.96)");
      ctx.fillStyle = vg;
      ctx.fillRect(0, cardY, W, H - cardY);
    }

    const pad = 20 * k;
    const innerX = land ? cardX + pad : W * 0.075;
    const innerW = land ? cardW - pad * 2 : W * 0.85;
    const bh = H * (land ? 0.135 : 0.062);
    const gap = 10 * k;
    const btnY = land ? cardY + cardH - Math.round(pad * 0.8) - bh : H - bh - H * 0.052;
    const btnW = land ? innerW : Math.min(innerW, W * 0.60);
    const subW = hasSave ? Math.min(innerW * 0.36, 128 * k) : 0;
    state.startRect = {x: innerX, y: btnY, w: btnW - (hasSave ? subW + gap : 0), h: bh};
    // 标题页"点哪都开始"要用它：有档的人点偏一点，不该被当成"重新开始"
    state.hasSave = hasSave;
    state.continueRect = hasSave
      ? {x: innerX + btnW - subW, y: btnY, w: subW, h: bh}
      : null;

    const fs = fitFont(pack.title || "MYONL", innerW, Math.round(u * (land ? 0.112 : 0.132)), 800);
    // 品牌标记：原来那行「视觉小说 · MYONL」是给开发者看的说明，玩家只认作品名。
    const markY = land ? cardY + pad + Math.round(u * 0.026)
                       : btnY - bh * 0.55 - fs * 1.30;
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    ctx.fillStyle = vis.accentFill;
    ctx.fillRect(innerX, markY - Math.round(u * 0.020), Math.round(u * 0.052), Math.max(2, k));
    ctx.fillStyle = "rgba(240,244,255,.42)";
    ctx.font = `500 ${Math.round(u * 0.024)}px ${FACE}`;
    ctx.fillText("MYONL", innerX + Math.round(u * 0.066), markY);

    ctx.font = `800 ${fs}px ${FACE}`;
    ctx.fillStyle = "#f7f9ff";
    ctx.fillText(pack.title || "MYONL", innerX, btnY - bh * 0.55);

    const r1 = state.startRect;
    roundRect(r1.x, r1.y, r1.w, r1.h, 13 * k, vis.accentFill);
    // 按钮内高光：纯色块是"网页表单"，顶上一条 1px 白线才有实体感
    {
      const ig = ctx.createLinearGradient(0, r1.y, 0, r1.y + r1.h * 0.42);
      ig.addColorStop(0, "rgba(255,255,255,.12)");
      ig.addColorStop(1, "rgba(255,255,255,0)");
      ctx.save();
      ctx.beginPath();
      ctx.roundRect ? ctx.roundRect(r1.x, r1.y, r1.w, r1.h, 13 * k)
                    : ctx.rect(r1.x, r1.y, r1.w, r1.h);
      ctx.clip();
      ctx.fillStyle = ig;
      ctx.fillRect(r1.x, r1.y, r1.w, r1.h * 0.5);
      ctx.restore();
    }
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#fff";
    ctx.font = `600 ${Math.round(bh * 0.32)}px ${FACE}`;
    ctx.fillText("开始新故事", r1.x + r1.w / 2, r1.y + bh / 2 + 1);

    if (state.continueRect) {
      const r2 = state.continueRect;
      roundRect(r2.x, r2.y, r2.w, r2.h, 14 * k, "rgba(255,255,255,.10)");
      ctx.fillStyle = "rgba(240,244,255,.86)";
      ctx.font = `500 ${Math.round(bh * 0.30)}px ${FACE}`;
      ctx.fillText("继续上次", r2.x + r2.w / 2, r2.y + bh / 2 + 1);
    }
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";

    drawTitleTools(hasSave);
    drawExitChip();
    ctx.restore();
  }

  /* 标题页也要有出口，不能逼玩家先进游戏、再长按才知道怎么读档/设置/退出。
     三个入口放在右上角一条胶囊里；触控高度按 44px 的下限做，不靠小字硬点。 */
  function drawTitleTools(hasSave) {
    state.titleRects = [];
    // 设置面板、首启向导、引导页打开时，标题层被压住；再画一排点不动的按钮就是骗人。
    if (UI.open || state.setup || state.guide) return;
    const W = L.viewW, u = Math.min(W, L.viewH);
    const k = W / (window.innerWidth || W);
    const items = [["titleSet", "设置"], ["titleLoad", "读档"]];
    if (!isEmbedded()) items.push(["titleExit", "退出"]);
    const fpx = Math.max(12, Math.round(u * 0.034));
    ctx.save();
    ctx.font = "500 " + fpx + "px " + FACE;
    const gap = Math.round(14 * k), padX = Math.round(13 * k);
    const h = Math.max(44 * k, Math.round(fpx * 2.2));
    const ys = Math.round(safeTopCss() * k + 8 * k);
    const widths = items.map(function (it) { return Math.round(ctx.measureText(it[1]).width + padX * 2); });
    const total = widths.reduce(function (a, b) { return a + b; }, 0) + gap * (items.length - 1);
    let x = W - Math.round(12 * k) - total;
    roundRect(x - Math.round(6 * k), ys, total + Math.round(12 * k), h,
              Math.round(h / 2), "rgba(8,10,16,.44)");
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (let i = 0; i < items.length; i++) {
      const w = widths[i], id = items[i][0];
      const dead = id === "titleLoad" && !hasSave;
      ctx.globalAlpha = dead ? 0.38 : 0.92;
      ctx.fillStyle = "#f2f5ff";
      ctx.fillText(items[i][1], x + w / 2, ys + h / 2 + 1);
      state.titleRects.push({id: id, x: x, y: ys, w: w, h: h});
      x += w + gap;
    }
    ctx.restore();
  }

  function exitPlayer() {
    if (isEmbedded()) return exitDemo();
    // 安卓壳新加的桥；老包没有这个对象，就走下面的网页提示，不假装修好了
    try {
      if (window.__MYONLSave && window.__MYONLSave.exit) { window.__MYONLSave.exit(); return; }
    } catch (e) {}
    notice("网页不能自己关闭；按手机/浏览器返回键退出", false);
  }

  // 内嵌试玩时右上角那个「退出试玩」。
  // 单独发布出去的 game.html 用不着（关掉网页就是退出），不在嵌入状态就不画。
  // 抽成独立函数是因为标题页和首启向导都要画 —— 向导盖满整屏，
  // 只画在标题页上等于没画，用户第一次试玩就卡在向导上出不来。
  function drawExitChip() {
    state.exitRect = null;
    if (!isEmbedded()) return;
    // 外层编辑器带了自己的退出栏时不画浮动退出键：
    // 两个「退出试玩」叠在屏幕顶部是重复入口。两种告知方式都认 ——
    // URL 上的 ?shellbar=1（老写法），以及外层在同源 iframe 里直接写 __MYONL_HOSTBAR
    //（编辑器试玩层用这个：blob URL 拼 query 会把 origin 弄成不透明，外层就读不到内容了）。
    if (/[?&]shellbar=1/.test(location.search) || window.__MYONL_HOSTBAR) return;
    const W = L.viewW;
    const u = Math.min(L.viewW, L.viewH);
    const k = W / (window.innerWidth || W);
    const ew = Math.max(Math.round(u * 0.20), 74 * k);
    const eh = Math.max(Math.round(u * 0.062), 30 * k);
    const ex = W - ew - Math.round(10 * k);
    const ey = Math.round(10 * k);
    ctx.save();
    ctx.globalAlpha = 0.92;
    roundRect(ex, ey, ew, eh, 9 * k, "rgba(16,22,33,.82)");
    ctx.globalAlpha = 1;
    ctx.strokeStyle = "rgba(120,160,220,.45)";
    ctx.lineWidth = Math.max(1, k);
    ctx.beginPath();
    ctx.roundRect ? ctx.roundRect(ex, ey, ew, eh, 9 * k) : ctx.rect(ex, ey, ew, eh);
    ctx.stroke();
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "rgba(214,228,248,.92)";
    ctx.font = `500 ${Math.round(eh * 0.40)}px ${FACE}`;
    ctx.fillText("退出试玩", ex + ew / 2, ey + eh / 2 + 1);
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    ctx.restore();
    state.exitRect = {x: ex, y: ey, w: ew, h: eh};
  }

  // 是否运行在某层 iframe 里（编辑器内嵌试玩就是这种）。跨域会抛，按不可退处理。
  function isEmbedded() {
    try { return window.parent !== window; } catch (e) { return false; }
  }

  // 通知外层把自己这个层关掉。外层只认自己那个 iframe 发来的消息（见 editor_home.js）。
  function exitDemo() {
    try { window.parent.postMessage({type: "myonl-exit-demo"}, "*"); } catch (e) { }
  }

  function drawEnding() {
    drawBackground();
    ctx.fillStyle = "rgba(7,8,13,.74)";
    ctx.fillRect(0, 0, L.viewW, L.viewH);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#f4f6ff";
    ctx.font = `700 ${Math.round(Math.min(L.viewW, L.viewH) * 0.08)}px ${FACE}`;
    ctx.fillText("完", L.viewW / 2, L.viewH * 0.44);
    ctx.fillStyle = "rgba(240,244,255,.6)";
    ctx.font = `400 ${Math.round(Math.min(L.viewW, L.viewH) * 0.032)}px ${FACE}`;
    ctx.fillText("点击回到标题", L.viewW / 2, L.viewH * 0.56);
    ctx.textAlign = "left";
  }

  function drawError() {
    ctx.fillStyle = SYS.bg;
    ctx.fillRect(0, 0, L.viewW, L.viewH);
    ctx.fillStyle = "#ff8f8f";
    ctx.font = `400 ${L.fs}px ${FACE}`;
    ctx.textBaseline = "top";
    wrap(state.error, L.viewW - 120).slice(0, 8).forEach((line, i) => {
      ctx.fillText(line, 60, 160 + i * L.lineH);
    });
  }

  /* P473：@blur 的当前像素半径。桌面端用降采样近似，网页端直接用 canvas filter；
     浏览器不支持 ctx.filter（老 Safari）时这里照样算，只是画面不糊，不会报错。 */
  function blurPx() {
    const b = state.blur;
    if (!b) return 0;
    const p = b.secs > 0 ? Math.min(1, Math.max(0, (performance.now() - b.t0) / (b.secs * 1000))) : 1;
    const from = b.from || 0;
    const s = from + ((b.strength || 0) - from) * p;
    return s <= 0.01 ? 0 : s * L.viewH * 0.014;
  }

  /* P475：@glow 的当前叠加值（0~1）。没有 ctx.filter 依赖，纯画色块，低端机也稳。 */
  function glowLevel() {
    const g = state.glow;
    if (!g) return 0;
    const p = g.secs > 0 ? Math.min(1, Math.max(0, (performance.now() - g.t0) / (g.secs * 1000))) : 1;
    const from = g.from || 0;
    const s = from + ((g.strength || 0) - from) * p;
    return s <= 0.01 ? 0 : s;
  }

  /* 叠光只盖场景（对话前就画完），用加法混合，和桌面端 BLEND_ADD 同一口径 */
  function drawGlow() {
    const s = glowLevel();
    if (s <= 0) return;
    const c = state.glow && state.glow.color ? state.glow.color : [255, 244, 214];
    const k = Math.min(1, s) / 255;
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    ctx.fillStyle = `rgba(${Math.round(c[0] * k)},${Math.round(c[1] * k)},${Math.round(c[2] * k)},1)`;
    ctx.fillRect(0, 0, L.viewW, L.viewH);
    ctx.restore();
  }

  /* P481：画面特效（@vfx）。noise = 会跳的颗粒，roll = 绕中心旋转拖影。
     两者都只盖场景，和桌面端 _apply_vfx_layer 同一套强度语义（0~1 线性过渡）。 */
  let _noiseTiles = null;
  let _vfxOff = null;
  function vfxLevel() {
    const v = state.vfx;
    if (!v || !v.kind) { _vfxPrev = 0; return 0; }
    if (v.t0 === undefined) { v.t0 = performance.now(); v.from = _vfxPrev || 0; }
    const p = v.secs > 0 ? Math.min(1, Math.max(0, (performance.now() - v.t0) / (v.secs * 1000))) : 1;
    const s = v.from + ((v.strength || 0) - v.from) * p;
    _vfxPrev = s;
    return s <= 0.01 ? 0 : s;
  }
  let _vfxPrev = 0;
  function buildNoiseTiles() {
    _noiseTiles = [];
    let seed = 481;
    const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; };
    for (let t = 0; t < 4; t++) {
      const c = document.createElement("canvas");
      c.width = 128; c.height = 128;
      const g = c.getContext("2d");
      const img = g.createImageData(128, 128);
      for (let i = 0; i < 240; i++) {
        const x = Math.floor(rnd() * 128);
        const y = Math.floor(rnd() * 128);
        const v = 90 + Math.floor(rnd() * 110);
        const o = (y * 128 + x) * 4;
        img.data[o] = v; img.data[o + 1] = v; img.data[o + 2] = v; img.data[o + 3] = 255;
      }
      g.putImageData(img, 0, 0);
      _noiseTiles.push(c);
    }
  }
  function drawVfx() {
    const s = vfxLevel();
    if (s <= 0) return;
    if (state.reduceEffects) return;
    const kind = state.vfx && state.vfx.kind;
    if (kind === "sparkle") return drawSparkle(s);
    if (kind === "flare") return drawFlare(s);
    if (kind === "barrel") return drawBarrel(s);
    if (kind === "noise") {
      if (!_noiseTiles) buildNoiseTiles();
      const tile = _noiseTiles[Math.floor(performance.now() / 70) % _noiseTiles.length];
      const pat = ctx.createPattern(tile, "repeat");
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      ctx.globalAlpha = 0.35 * Math.min(1, s);
      ctx.fillStyle = pat;
      ctx.fillRect(0, 0, L.viewW, L.viewH);
      ctx.restore();
    } else if (kind === "roll") {
      const w = L.viewW, h = L.viewH;
      if (!_vfxOff) _vfxOff = document.createElement("canvas");
      _vfxOff.width = w; _vfxOff.height = h;
      const og = _vfxOff.getContext("2d");
      og.clearRect(0, 0, w, h);
      og.drawImage(ctx.canvas, 0, 0, w, h);
      const ang = (1 + 9 * Math.min(1, s)) * Math.PI / 180;
      ctx.save();
      for (const sign of [-1, 1]) {
        ctx.globalAlpha = 0.78 * Math.min(1, s);
        ctx.translate(w / 2, h / 2);
        ctx.rotate(sign * ang);
        ctx.drawImage(_vfxOff, -w / 2, -h / 2, w, h);
        ctx.rotate(-sign * ang);
        ctx.translate(-w / 2, -h / 2);
      }
      ctx.restore();
    }
  }

  /* P490：星光 / 光晕 / 超空间三种（桌面端 draw_vfx.py 同一套强度语义）。
     落点用固定种子生成，重看同一句台词星点还在原处，截图也能对照。 */
  let _sparklePts = null;
  let _glints = null;
  let _flareOff = null;
  function buildSparkles() {
    _sparklePts = [];
    let seed = 490;
    const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; };
    const w = L.viewW, h = L.viewH;
    for (let i = 0; i < 64; i++) {
      _sparklePts.push([0.04 * w + rnd() * 0.92 * w, 0.04 * h + rnd() * 0.78 * h,
        0.7 + rnd() * 1.9, rnd() * 6.2832, 0.5 + rnd() * 1.2]);
    }
  }
  function buildGlints() {
    _glints = [];
    for (let v = 1; v <= 4; v++) {
      const c = document.createElement("canvas");
      c.width = 64; c.height = 64;
      const g = c.getContext("2d");
      const k = v / 4;
      g.globalCompositeOperation = "lighter";
      for (let step = 0; step < 32; step++) {
        const a = Math.pow(1 - step / 32, 1.6) * k;
        g.strokeStyle = `rgba(255,255,${Math.round(255 * a)},${a})`;
        g.beginPath();
        g.moveTo(32 - step, 32); g.lineTo(32 + step, 32);
        g.moveTo(32, 32 - step); g.lineTo(32, 32 + step);
        g.stroke();
      }
      _glints.push(c);
    }
  }
  function drawSparkle(s) {
    if (!_sparklePts) buildSparkles();
    if (!_glints) buildGlints();
    const t = performance.now() / 1000;
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    for (const p of _sparklePts) {
      const tw = 0.5 + 0.5 * Math.sin(t * 2.6 * p[4] + p[3]);
      if (tw < 0.1) continue;
      const g = _glints[Math.min(3, Math.floor(tw * 4))];
      const sz = Math.max(10, 22 * p[2]);
      ctx.globalAlpha = Math.min(1, s) * tw;
      ctx.drawImage(g, p[0] - sz / 2, p[1] - sz / 2, sz, sz);
    }
    ctx.restore();
  }
  function drawFlare(s) {
    const w = L.viewW, h = L.viewH, k = Math.min(1, s);
    const cx = w * 0.5, cy = h * 0.36;
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    for (let i = -12; i <= 12; i++) {
      const d = Math.abs(i) / 12;
      const band = Math.exp(-d * d * 7);
      if (band < 0.02) continue;
      const bh = Math.max(1, h * 0.012 * band);
      const lg = ctx.createLinearGradient(cx - w * 0.46, 0, cx + w * 0.46, 0);
      lg.addColorStop(0, "rgba(0,0,0,0)");
      lg.addColorStop(0.5, `rgba(255,255,255,${(0.16 * band * k).toFixed(3)})`);
      lg.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = lg;
      ctx.fillRect(cx - w * 0.46, cy + i * h * 0.006, w * 0.92, bh);
    }
    const rg = ctx.createRadialGradient(cx, cy, 0, cx, cy, h * 0.26);
    rg.addColorStop(0, `rgba(255,255,255,${(0.5 * k).toFixed(3)})`);
    rg.addColorStop(0.35, `rgba(255,250,235,${(0.22 * k).toFixed(3)})`);
    rg.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = rg;
    ctx.fillRect(0, 0, w, h);
    ctx.restore();
  }
  function drawBarrel(s) {
    const w = L.viewW, h = L.viewH, k = Math.min(1, s);
    if (!_vfxOff) _vfxOff = document.createElement("canvas");
    _vfxOff.width = w; _vfxOff.height = h;
    const og = _vfxOff.getContext("2d");
    og.clearRect(0, 0, w, h);
    og.drawImage(ctx.canvas, 0, 0, w, h);
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    for (const f of [1.04, 1.12, 1.22]) {
      ctx.globalAlpha = 0.24 * k;
      ctx.save();
      ctx.translate(w / 2, h / 2);
      ctx.scale(f, f);
      ctx.translate(-w / 2, -h / 2);
      ctx.drawImage(_vfxOff, 0, 0, w, h);
      ctx.restore();
    }
    ctx.restore();
    ctx.save();
    ctx.globalCompositeOperation = "multiply";
    const vg = ctx.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.34,
      w / 2, h / 2, Math.max(w, h) * 0.62);
    vg.addColorStop(0, "rgba(255,255,255,1)");
    vg.addColorStop(1, `rgba(${Math.round(90 + 165 * (1 - k))},${Math.round(90 + 165 * (1 - k))},${Math.round(90 + 165 * (1 - k))},1)`);
    ctx.fillStyle = vg;
    ctx.fillRect(0, 0, w, h);
    ctx.restore();
  }

  // 场景（背景 / 立绘 / CG）套一层镜头变换；对话框和选项永远不跟着镜头动
  function drawScene() {
    ctx.save();
    const bp = blurPx();
    if (bp > 0) ctx.filter = `blur(${bp.toFixed(2)}px)`;
    const cx = L.viewW / 2;
    const cy = L.viewH / 2;
    ctx.translate(cx + cam.panX + cam.sx, cy + cam.panY + cam.sy);
    ctx.scale(cam.zoom, cam.zoom);
    ctx.translate(-cx, -cy);
    drawBackground();
    drawSprites();
    drawCg();
    drawFg();
    ctx.restore();
    drawTint();
    drawVfx();    // P481：噪点/旋转模糊，压在调色之后、叠光之前，与桌面端顺序一致
    drawGlow();   // P475：叠光压在调色之后，和桌面端顺序一致
    drawVignette();
  }

  /* P461：@tint 全屏调色层。只压场景（背景/立绘/前景），对话框与 UI 在它之后画。
     去饱和用 canvas 的 saturation 混合：铺一层中性灰会把底下的彩度压掉，
     比逐像素改 imagedata 便宜得多；叠色就是一层纯色 + alpha。 */
  function drawTint() {
    const t = state.tint;
    if (!t) return;
    const p = t.secs > 0 ? Math.min(1, Math.max(0, (performance.now() - t.t0) / (t.secs * 1000))) : 1;
    const from = t.from || { gray: 0, alpha: 0 };
    const gray = from.gray + ((t.gray || 0) - from.gray) * p;
    const alpha = from.alpha + ((t.alpha || 0) - from.alpha) * p;
    if (gray <= 0.002 && (!t.color || alpha <= 0.002)) return;
    ctx.save();
    if (gray > 0.002) {
      ctx.globalAlpha = Math.min(1, gray);
      ctx.globalCompositeOperation = "saturation";
      ctx.fillStyle = "hsl(0, 0%, 50%)";
      ctx.fillRect(0, 0, L.viewW, L.viewH);
      ctx.globalCompositeOperation = "source-over";
    }
    if (t.color && alpha > 0.002) {
      ctx.globalAlpha = Math.min(1, alpha);
      ctx.fillStyle = `rgb(${t.color[0]},${t.color[1]},${t.color[2]})`;
      ctx.fillRect(0, 0, L.viewW, L.viewH);
    }
    ctx.restore();
  }

  /* 横屏暗角：横屏画面宽，背景常常是一片渐变，边角不收一下就容易「一整块平色」。
     压在场景之上、UI 之下，边缘收暗、视线往里收，看着像一张画面而不是一个网页。 */
  function drawVignette() {
    if (!L.landscape) return;
    const g = ctx.createRadialGradient(
      L.viewW / 2, L.viewH * 0.46, Math.round(L.viewH * 0.30),
      L.viewW / 2, L.viewH * 0.52, Math.round(Math.max(L.viewW, L.viewH) * 0.66));
    g.addColorStop(0, "rgba(0,0,0,0)");
    g.addColorStop(0.62, "rgba(0,0,0,.10)");
    g.addColorStop(1, "rgba(4,6,12,.46)");
    ctx.save();
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, L.viewW, L.viewH);
    ctx.restore();
  }

  // ---------- 章节卡（P73）----------
  // P470：@box hide 期间不画对话框；带 secs 的到点自己放回来。
  function boxHiddenNow() {
    if (!state.boxHidden) return false;
    if (state.boxUntil && performance.now() >= state.boxUntil) {
      state.boxHidden = false;
      state.boxUntil = 0;
      return false;
    }
    return true;
  }

  // @chapter 标题 [秒数]：黑场 + 居中大标题，淡入淡出，播完自动继续。
  function drawChapter() {
    const c = state.chapter;
    if (!c) return;
    const el = (performance.now() - c.t0) / c.dur;
    if (el >= 1) { state.chapter = null; return; }
    const fade = 0.16;
    const a = el < fade ? el / fade : (el > 1 - fade ? (1 - el) / fade : 1);
    const W = L.viewW;
    const H = L.viewH;
    ctx.save();
    ctx.globalAlpha = Math.max(0, Math.min(1, a));
    ctx.fillStyle = "#08090f";
    ctx.fillRect(0, 0, W, H);
    const fs = Math.round(Math.min(W, H) * 0.075);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#f4f6ff";
    ctx.font = `600 ${fs}px ${FACE}`;
    wrap(c.title || "", W * 0.82).slice(0, 3).forEach((line, i, arr) => {
      ctx.fillText(line, W / 2, H * 0.5 + (i - (arr.length - 1) / 2) * fs * 1.4);
    });
    ctx.globalAlpha = Math.max(0, Math.min(1, a)) * 0.75;
    ctx.strokeStyle = visual().accentFill;
    ctx.lineWidth = Math.max(2, Math.round(W * 0.008));
    const lw = W * 0.16;
    ctx.beginPath();
    ctx.moveTo(W / 2 - lw, H * 0.5 + fs * 0.9);
    ctx.lineTo(W / 2 + lw, H * 0.5 + fs * 0.9);
    ctx.stroke();
    ctx.restore();
    ctx.textAlign = "left";
  }

  // ---------- 小游戏卡点（P290 最小运行时 + 最小沙箱；P295 换成全屏外壳）----------
  // idle：画布卡 + 「开始」（跳过是纯文字，不再是灰块）；running：全屏深色外壳，
  // 顶栏一行「小游戏 · 标题」+ 右侧文字「退出」，下面整块留给 sandbox iframe；
  // failed / timeout：卡上显示如实回落说明，稍后自动继续。
  function mgCleanup() {
    if (mgTimer) { clearTimeout(mgTimer); mgTimer = null; }
    if (mgFrame) { if (mgFrame.parentNode) mgFrame.parentNode.removeChild(mgFrame); mgFrame = null; }
    if (mgOverlay) mgOverlay.style.display = "none";
  }

  // 外壳只建一次：深色底 + 一条 1px 分隔的顶栏 + iframe 容器。
  // 之前是「半透明遮罩 + 白色 iframe + 下方灰胶囊『跳过』」，两层底色打架最显廉价。
  function mgEnsureOverlay() {
    if (mgOverlay) return mgOverlay;
    mgOverlay = document.createElement("div");
    mgOverlay.style.cssText = "position:fixed;inset:0;z-index:30;display:none;"
      + "flex-direction:column;background:" + SYS.bg + ";";
    const bar = document.createElement("div");
    bar.style.cssText = "flex:0 0 auto;display:flex;align-items:center;gap:10px;"
      + "height:calc(46px + env(safe-area-inset-top));padding:env(safe-area-inset-top) 14px 0;"
      + "border-bottom:1px solid rgba(255,255,255,.07);";
    mgTitleEl = document.createElement("div");
    mgTitleEl.style.cssText = "flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;"
      + "white-space:nowrap;font:500 13px system-ui,sans-serif;color:" + SYS.sub + ";letter-spacing:.04em;";
    mgExitBtn = document.createElement("button");
    mgExitBtn.textContent = "退出";
    mgExitBtn.style.cssText = "flex:0 0 auto;padding:8px 2px;border:0;background:none;"
      + "color:" + SYS.ink + ";font:600 14px system-ui,sans-serif;cursor:pointer;";
    mgExitBtn.addEventListener("click", mgSkip);
    bar.appendChild(mgTitleEl);
    bar.appendChild(mgExitBtn);
    mgBody = document.createElement("div");
    mgBody.style.cssText = "flex:1;min-height:0;display:flex;align-items:center;"
      + "justify-content:center;padding:10px 12px calc(10px + env(safe-area-inset-bottom));";
    mgOverlay.appendChild(bar);
    mgOverlay.appendChild(mgBody);
    document.body.appendChild(mgOverlay);
    return mgOverlay;
  }

  function mgStart() {
    const s = state.minigame;
    if (!s || s.state !== "idle") return;
    // P294：单文件成品 / 编辑器试玩里入口 html 是内联的（s.html），走 srcdoc；
    // 网页包（旁边真有 minigames/ 目录）或外部链接（http(s)）走 src。
    if (!s.html && !s.entry) { mgFail(); return; }
    s.start();
    state.minigameRects = [];   // 进行中由 DOM overlay 接管，清掉旧 canvas 命中区
    mgEnsureOverlay();
    mgTitleEl.textContent = "小游戏 · " + (s.title || s.name);
    mgFrame = document.createElement("iframe");
    // 只给 allow-scripts，不给 allow-same-origin，其余 allow 一律不给（core 常量钉死）
    mgFrame.setAttribute("sandbox", CORE.MINIGAME_SANDBOX);
    if (s.html) mgFrame.setAttribute("srcdoc", s.html); else mgFrame.src = s.entry;
    // 深色底铺满：白底会在深色壳里闪一块刺眼的方块；1px 发丝线收边，不做灰框。
    mgFrame.style.cssText = "width:100%;height:100%;border:1px solid " + SYS.line + ";"
      + "border-radius:4px;background:" + SYS.bg + ";";
    mgFrame.addEventListener("error", mgFail);
    // P300：小游戏读档 —— 等它自己 load 完再发一帧变量快照。
    // 立刻 post 的话，小游戏那边的监听器还没挂上，消息就丢了（srcdoc 尤其明显）。
    mgFrame.addEventListener("load", function () {
      try {
        const init = (vm && vm.minigameInitVars) ? vm.minigameInitVars() : {};
        mgFrame.contentWindow.postMessage(
          {type: "myonl-minigame-init", name: s.name, title: s.title || s.name, args: s.args || [], vars: init, save: (vm && vm.minigameSave) ? vm.minigameSave(s.name) : null}, "*");
      } catch (e) { /* 跨域外链读不到窗口时就算了，小游戏自己从零开始也能玩 */ }
    });
    mgBody.appendChild(mgFrame);
    mgOverlay.style.display = "flex";
    mgTimer = setTimeout(mgTimeout, s.timeoutMs);
  }

  function mgDone(vars) {
    const s = state.minigame;
    if (!s) return;
    s.done(vars, state.mgSave); state.mgSave = null;
    // P294：先写变量再记账，保证记账那一刻的画面/后续分支看到的是玩完后的数
    if (s.resultVars) {
      const r = vm.applyMinigameVars(s.resultVars);
      if (r.applied.length) {
        // P295 衔接：玩完把结果当场告诉玩家。这里不能走 notice() —— 那是设置面板里
        // 的一行字，游戏正文中没有面板，玩家根本看不见（P295 实测踩过）。
        // 数字带正负号（「分数 +5」一眼看出涨没涨），字符串带等号（「名字 = 阿明」）
        const fmtVar = (x) => (typeof x.value === "number"
          ? x.key + " " + (x.value >= 0 ? "+" + x.value : String(x.value))
          : x.key + " = " + x.value);
        state.mgToast = {
          text: "小游戏结果：" + r.applied.map(fmtVar).join("，"),
          t0: performance.now(), dur: 2400,
        };
      }
      if (r.applied.length || r.rejected.length) {
        console.log("[MYONL] @minigame 写回变量：" + r.applied.map((x) => x.key + "=" + x.value).join(" ")
          + (r.rejected.length ? "｜没收：" + r.rejected.map((x) => x.key + "（" + x.why + "）").join(" ") : ""));
      }
    }
    vm.applyMinigameRecord(s);
    mgCleanup();
    state.minigame = null;
    state.minigameRects = [];
    next();
  }

  function mgFail() {
    const s = state.minigame;
    if (!s || s.state === "done") return;
    s.fail();
    vm.applyMinigameRecord(s);
    state.minigameRects = [];   // 回落挂文案期间旧按钮不抢推进
    mgCleanup();
    mgAfterFallback();
  }

  function mgTimeout() {
    const s = state.minigame;
    if (!s || s.state === "done") return;
    s.timeout();
    vm.applyMinigameRecord(s);
    state.minigameRects = [];
    mgCleanup();
    mgAfterFallback();
  }

  function mgSkip() {
    const s = state.minigame;
    if (!s) return;
    s.skip();
    vm.applyMinigameRecord(s);
    mgCleanup();
    state.minigame = null;
    state.minigameRects = [];
    next();
  }

  // 失败 / 超时：说明文案在卡上挂一小段再自动往下走，这期间点击不抢推进。
  function mgAfterFallback() {
    setTimeout(() => {
      const s = state.minigame;
      if (s && (s.state === "failed" || s.state === "timeout")) {
        state.minigame = null;
        state.minigameRects = [];
        next();
      }
    }, 1400);
  }

  // 只收本 iframe 回传的完成信号：source 必须是挂着的那个 iframe 的 window。
  window.addEventListener("message", (e) => {
    const s = state.minigame;
    if (!s || s.state !== "running") return;
    if (!mgFrame || e.source !== mgFrame.contentWindow) return;
    const d = e.data;
    if (d && d.type === CORE.MINIGAME_DONE_TYPE) { state.mgSave = d.save; mgDone(d.vars); }
  });

  function drawMinigameCard(vis) {
    const m = state.minigame;
    if (!m) return;
    if (m.state === "running") return;   // 进行中：iframe overlay 接管画面
    const W = L.viewW, H = L.viewH;
    ctx.save();
    ctx.fillStyle = "rgba(6,8,12,.56)";
    ctx.fillRect(0, 0, W, H);

    const padX = Math.round(L.fs * 1.1);
    const padTop = Math.round(L.fs * 1.15);
    const padBot = Math.round(L.fs * 1.0);
    const labelFs = Math.round(L.fs * 1.05);
    const noteFs = Math.round(L.fs * 0.52);
    const btnH = Math.max(44, Math.round(L.fs * 2.0));

    const innerW = Math.round(Math.min(L.panelW, W * 0.86) - padX * 2);
    const labelLines = wrap(m.label || "", innerW);
    const noteLines = m.note ? wrap(m.note, innerW) : [];
    const hasButtons = m.state === "idle";
    // P295：卡上加一行说明，把「玩完会回来、结果会记进变量」当场讲清 —— 之前卡上只有标题，
    // 玩家不知道按开始会发生什么，也不知道能退出。
    const hintFs = Math.round(L.fs * 0.46);
    const hintLines = hasButtons ? wrap("玩完回到这句，结果记进变量", innerW) : [];

    const h = padTop
      + labelLines.length * Math.round(labelFs * 1.35)
      + (noteLines.length ? Math.round(L.fs * 0.55) + noteLines.length * Math.round(noteFs * 1.4) : 0)
      + (hintLines.length ? Math.round(L.fs * 0.45) + hintLines.length * Math.round(hintFs * 1.4) : 0)
      + (hasButtons ? Math.round(L.fs * 0.8) + btnH : 0) + padBot;
    const w = Math.round(Math.min(L.panelW, W * 0.86));
    const x = Math.round((W - w) / 2);
    const y = Math.round((H - h) / 2);
    // P295：卡片不再自带一块渐变底 —— 一块带圆角的深色板压在画面中间，
    // 上下两条硬边就是「贴上去的一张纸」。改成和选项同一套语言：整幅轻压暗，
    // 字和按钮直接浮在画面上，没有边界，也就不会和背景打架。
    ctx.save();
    ctx.fillStyle = L.landscape ? "rgba(6,8,12,.52)" : "rgba(6,8,12,.46)";
    ctx.fillRect(0, 0, W, H);
    ctx.restore();

    let cy = y + padTop;
    ctx.save();
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.font = `600 ${labelFs}px ${FACE}`;
    ctx.fillStyle = SYS.ink;
    labelLines.forEach((ln) => { ctx.fillText(ln, x + w / 2, cy); cy += Math.round(labelFs * 1.35); });
    if (noteLines.length) {
      cy += Math.round(L.fs * 0.55);
      ctx.font = `400 ${noteFs}px ${FACE}`;
      ctx.fillStyle = "rgba(240,244,255,.52)";
      noteLines.forEach((ln) => { ctx.fillText(ln, x + w / 2, cy); cy += Math.round(noteFs * 1.4); });
    }
    if (hintLines.length) {
      cy += Math.round(L.fs * 0.45);
      ctx.font = `400 ${hintFs}px ${FACE}`;
      ctx.fillStyle = SYS.sub;
      hintLines.forEach((ln) => { ctx.fillText(ln, x + w / 2, cy); cy += Math.round(hintFs * 1.4); });
    }
    ctx.restore();

    state.minigameRects = [];
    if (hasButtons) {
      const gap = Math.round(L.fs * 0.6);
      const bw = Math.round((w - padX * 2 - gap) * 0.62);
      // 「跳过」贴着按钮右缘，不铺到卡片最右 —— 铺满会让它变成一根孤零零的字，
      // 中间一段空距看着像漏排版；命中区仍给足一整块高度
      const skipW = Math.min(Math.round(btnH * 3.2), w - padX * 2 - gap - bw);
      const bx0 = x + padX;
      const by = y + h - padBot - btnH;
      uiButton("mgStart", bx0, by, bw, btnH, "开始", {on: true, fs: Math.round(btnH * 0.36)});
      // 跳过不再是灰底胶囊：同一行右侧纯文字，命中区照旧整块（手不用瞄准）
      ctx.save();
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.font = `600 ${Math.round(btnH * 0.30)}px ${FACE}`;
      ctx.fillStyle = SYS.sub;
      ctx.fillText("跳过", bx0 + bw + gap + skipW / 2, by + btnH / 2 + 1);
      ctx.restore();
      state.minigameRects.push({id: "start", x: bx0, y: by, w: bw, h: btnH});
      state.minigameRects.push({id: "skip", x: bx0 + bw + gap, y: by, w: skipW, h: btnH});
    }
    ctx.restore();
    ctx.textAlign = "left";
  }

  // 小游戏结果的一行提示：不铺底、不描边，只用一行浅色字 + 呼吸式淡入淡出。
  // 放在画面上方居中，避开右上角的 存/回/设 和顶上的小游戏顶栏。
  function drawMgToast() {
    const t = state.mgToast;
    if (!t) return;
    const el = performance.now() - t.t0;
    if (el >= t.dur) { state.mgToast = null; return; }
    const fadeIn = Math.min(1, el / 200);
    const fadeOut = Math.min(1, (t.dur - el) / 420);
    ctx.save();
    ctx.globalAlpha = 0.94 * Math.min(fadeIn, fadeOut);
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.font = `500 ${Math.round(L.fs * 0.72)}px ${FACE}`;
    ctx.shadowColor = "rgba(0,0,0,.62)";
    ctx.shadowBlur = 10;
    ctx.shadowOffsetY = 2;
    ctx.fillStyle = "#e6ecf8";
    ctx.fillText(t.text, Math.round(L.viewW / 2), Math.round(L.viewH * 0.10));
    ctx.restore();
  }

  function frame() {
    const vis = visual();
    const now = performance.now();
    UI.rects = [];        // 一帧一套热点：谁画谁 push，别让上一帧的坐标留到下一帧
    updatePanelH(now);
    updateCam(now);
    if (state.error) {
      drawError();
    } else if (!pack) {
      /* 等加载 */
    } else if (state.scene === "title") {
      drawTitle();
      // 首次打开作品：先问三件事（画面方向 / 台词排法 / 怎么玩），问完直接进游戏。
      // 老玩家 hasSave 或看过引导的不再弹，别拿流程拦人。
      // 内嵌试玩例外：玩家只想看一眼，不该先被问三个问题；向导还会盖满整屏把「退出试玩」压住。
      // 分享成品（网页包 / 单文件）同理：发给别人看时第一眼该是标题，不是设置向导。
      if (!setupDone && !state.setup && !isEmbedded() && !window.MYONL_SHARE) {
        // P255：作品限定了方向时，"用哪种画面"这一问没有意义（选了也不算），
        // 直接从第二问开始，picks 先填作品的方向。
        state.setup = {step: LOCK_ORIENT !== "auto" ? 1 : 0,
                       picks: {orient: LOCK_ORIENT !== "auto" ? LOCK_ORIENT : PREF.orient, dlg: PREF.dlg},
                       t0: now};
      }
      if (state.setup) drawSetup();
    } else if (state.scene === "ending") {
      // 结局页点一下回标题，那里才是出口；这里不挂退出键，清掉残留命中区
      state.exitRect = null;
      drawEnding();
    } else {
      // 游戏正文里不画「退出试玩」，那一格留给菜单里的同名项。
      // 但上一屏留下的命中区必须清掉 —— 不清的话点右上角会误退。
      state.exitRect = null;
      drawScene();
      drawUi();   // P480：UI 贴图层在场景之上、章节卡与对话框之下
      drawChapter();
      // P467：章节卡是独立演出，卡还在播时不画台词/选项。
      // 桌面端 _draw_chapter 返回 True 就直接提前返回，网页端原来是照画不误，
      // 结果卡片下方压着上一句台词（实测：黑场卡 + 「她的名字是——」同时出现）。
      if (!state.chapter) {
        drawChoiceVeil();
        // P470：@box hide 期间只留画面，不画对话框（对应原作 box_hide_show）
        // P519：浮层打开时也不画 —— 面板再接近不透明，底下那行台词还是会剩 3% 的灰影，
        // 浅皮下是"深字 + 白面板"最明显的一档；暂停态本来也用不着读那句。
        if (!boxHiddenNow() && !UI.open) drawDialogue(vis);
        drawChoices(vis);
        drawMinigameCard(vis);
        drawMgToast();
      }
      drawMute();
      drawMenuButton();
      drawOrbit();
      if (state.guide) drawGuide();
      if (state.waitUntil && performance.now() >= state.waitUntil) {
        state.waitUntil = 0;
        next();
      }
      // 快进（二周目用）：55ms 一句，遇到选项/@wait/结局自动停。开关在菜单里。
      if (PREF.skip && !state.choice && !state.minigame && !(state.waitUntil > 0) && !state.ended) {
        if (now - (state.skipAt || 0) > 55) { state.skipAt = now; next(); }
      }
      // 自动翻页：只在打字读完、没有选项、没有 @wait 时走
      if (PREF.auto > 0 && !state.choice && !state.minigame && !(state.waitUntil > 0)) {
        const total = totalChars(state.lines);
        if (total && typedCount() >= total) {
          const doneAt = state.typeStart + (total / cps()) * 1000;
          if (now - doneAt >= PREF.auto * 1000) { autoSave(); next(); }
        }
      }
    }
    if (UI.open) drawMenu();
    drawNotice();
    // P125：每 60 帧扫一次运行期内存（约 1 秒）。每帧扫太费 —— 解一张 1080p 图
    // 就是 8 MB，扫一次要把所有图名遍历一遍算总量。
    if (++assetSweepTick >= 60) { assetSweepTick = 0; sweepAssets(); }
    requestAnimationFrame(frame);
  }

  // 标题页/游玩时的短提示：save 面板自己有 footer，别重复画一层。
  function drawNotice() {
    const ifresh = !!UI.notice && performance.now() - (UI.noticeAt || 0) < 4000;
    if (!ifresh || (UI.open && (UI.view === "save" || UI.view === "load"))) return;
    const light = PREF.read === "light";
    const k = L.viewW / Math.max(1, window.innerWidth);
    const fs = Math.round(L.fs * 0.48);
    const maxW = L.viewW - L.marginX * 2;
    const src = String(UI.notice).slice(0, 80);
    let text = src;
    ctx.save();
    ctx.font = `600 ${fs}px ${FACE}`;
    if (ctx.measureText(text).width > maxW - fs * 2.2) {
      while (text.length > 1 && ctx.measureText(text + "…").width > maxW - fs * 2.2) {
        text = text.slice(0, -1);
      }
      text += "…";
    }
    const tw = ctx.measureText(text).width;
    const w = Math.min(maxW, tw + fs * 2.2);
    const h = Math.round(fs * 2.0);
    const x = (L.viewW - w) / 2;
    const y = Math.max(safeTopCss() * k + Math.round(48 * k) + Math.round(fs * 0.6),
                       Math.round(L.viewH * 0.04));
    const age = performance.now() - (UI.noticeAt || 0);
    ctx.globalAlpha = Math.min(1, age / 140);
    roundRect(x, y, w, h, h / 2, light ? "rgba(245,240,229,.97)" : "rgba(10,13,20,.94)");
    ctx.fillStyle = UI.noticeOk
      ? (light ? "rgba(20,110,60,.96)" : "rgba(120,220,160,.92)")
      : (light ? "rgba(160,30,30,.96)" : "rgba(255,120,120,.92)");
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, x + w / 2, y + h / 2);
    ctx.restore();
  }

  // ---------- 启动 ----------
  loadPrefs();
  bgmVolume = PREF.vol;
  audioOn = PREF.vol > 0;        // 上次选了「静音」档，这次进来也别出声
  fit();
  requestAnimationFrame(frame);

  // 页面卸载前放走视频：句柄留在内存里，关标签页后浏览器仍可能挂着解码缓冲。
  window.addEventListener("beforeunload", releaseMovie);

  // 调试口：给 tools/web_shot.py 之类的验收脚本读状态（只读，不改剧情）
  window.MYONL_DEBUG = {
    get layout() { return L; },
    // 面板实测几何：验收脚本要看面板有没有出屏（h 超过 viewH 就是被裁）
    get panel() {
      const r = menuPanel();
      return {view: UI.view, open: !!UI.open, x: r.x, y: r.y, w: r.w, h: r.h,
              viewH: L.viewH, viewW: L.viewW};
    },
    // 小游戏卡点：验收脚本靠 rects 点「开始 / 跳过」，靠 vars 看回传结果进没进变量
    get minigame() {
      const m = state.minigame;
      if (!m) return null;
      return {name: m.name, state: m.state, line: m.line, entry: m.entry,
              inline: !!m.html, note: m.note, rects: state.minigameRects.slice()};
    },
    get vars() { return Object.assign({}, vm.state.vars); },
    // 菜单/存档/设置里当帧可点的按钮（id + 布局坐标），验收脚本靠它点，不靠猜像素
    get rects() { return UI.rects.slice(); },
    // 命中区自测：给一个逻辑坐标，返回这五个常驻控件里最近的那个（"" = 都不是）。
    // 走纯几何、不受场景门禁影响 —— 用来验"画 26 CSS、认 44 CSS"这条。
    ctrlHit: (x, y) => ctrlHitRaw({x: x, y: y}),
    get state() {
      return {
        scene: state.scene, say: state.say, choice: state.choice,
        choiceRects: state.choiceRects, sprites: state.sprites, bg: state.bg,
        cg: state.cg,
        video: state.video ? Object.assign({}, state.video) : null,
        lines: state.lines, ended: state.ended, error: state.error,
        guide: !!state.guide,
        titleRects: state.titleRects.slice(),
        setup: state.setup ? {step: state.setup.step, picks: state.setup.picks} : null,
        panelH: panelHNow(), panelTop: panelTopY(),
        // 台词打字机的实测读数：typeStart=undefined / typed=0 就是「有话但一个字没画」，
        // 光看 lines 有没有内容判断不出来（P295 排这个空屏时补的）
        typed: typedCount(), typeStart: state.typeStart,
        panelRect: panelRect(),
      };
    },
    get audio() {
      return bgm ? {paused: bgm.paused, muted: bgm.muted, volume: bgm.volume,
                    on: audioOn} : null;
    },
    // @video 帧池的实测读数：验收脚本用它确认"缓存有上限、切走会释放"
    get video() {
      return {name: state.video ? state.video.name : "", fps: state.video ? state.video.fps : 0,
              cached: videoKeys.length, keep: VIDEO_KEEP,
              ready: Object.keys(videoCache).filter(k => videoCache[k].complete
                                                      && videoCache[k].naturalWidth).length,
              // 真视频单实例读数：count = 活着的 <video> 个数（切走后必须回到 0）
              movie: {
                name: (state.video && state.video.file) ? state.video.name : "",
                count: movieElRef ? 1 : 0,
                readyState: movieElRef ? movieElRef.readyState : 0,
                paused: movieElRef ? movieElRef.paused : true,
              }};
    },
    // P125：内存回收的实测读数 —— 验收脚本要知道"多少张在图里、共多少 MB"
    get assets() {
      const names = Object.keys(assets);
      let bytes = 0, ready = 0;
      for (const n of names) {
        bytes += assetBytes(assets[n]);
        if (assets[n] && assets[n].complete && assets[n].naturalWidth) ready++;
      }
      return {names: names.length, ready: ready, mb: Math.round(bytes / 1048576),
              keepMb: Math.round(ASSET_KEEP_BYTES / 1048576)};
    },
    sweepAssets: () => sweepAssets(),
    tap: (x, y) => {
      const box = canvas.getBoundingClientRect();
      onTap({
        clientX: box.left + (x / L.viewW) * box.width,
        clientY: box.top + (y / L.viewH) * box.height,
        preventDefault: function () {},
      });
    },
    // 存档码的纯逻辑入口：验收脚本用它验"导出→清空→导入"的往返，
    // 不必绕系统文件选择器（那条路要真机手势，浏览器不让脚本点）。
    exportCode: () => storeExportCode(),
    importCode: (code) => storeImportCode(code),
    // 标题页「继续游戏」按钮的位置：验收要能验"重开还能接着上次进度"
    get continueRect() { return state.continueRect ? Object.assign({}, state.continueRect) : null; },
    // 一眼看清存档到底落在哪个键上（升级不丢档的迁移也要能验）
    get saveKeyNow() { return storeKey(); },
    get saveKeys() { return Object.keys(localStorage).filter((k) => k.indexOf("myonl:v2:save") === 0); },
    migrateSave: () => storeMigrate() + storeMigrateGid(),
  };

  // P67：作者在编辑器「设置」里选了「竖屏 / 横屏」时，玩家拿反了就提示一句。
  // 不硬锁方向（网页锁方向要全屏权限，各家浏览器不一致），只提示，转过来提示自己消失。
  let orientChip = null;
  function syncOrientationHint(want) {
    if (!want || want === "any") {
      if (orientChip) { orientChip.remove(); orientChip = null; }
      return;
    }
    const isPortrait = window.innerHeight >= window.innerWidth;
    const ok = (want === "portrait") === isPortrait;
    if (ok) {
      if (orientChip) { orientChip.remove(); orientChip = null; }
      return;
    }
    if (!orientChip) {
      orientChip = document.createElement("div");
      orientChip.style.cssText = "position:fixed;left:50%;bottom:calc(24px + env(safe-area-inset-bottom));"
        + "transform:translateX(-50%);z-index:9;padding:9px 16px;border-radius:999px;"
        + "background:rgba(0,0,0,.78);color:#fff;font:13px/1.4 system-ui,sans-serif;"
        + "pointer-events:none;white-space:nowrap";
      document.body.appendChild(orientChip);
    }
    orientChip.textContent = want === "portrait"
      ? "这个作品是竖屏的 · 把手机竖过来 ↕"
      : "这个作品是横屏的 · 把手机横过来 ↔";
  }

  const bootPack = window.__MYONL_PACK__
    ? Promise.resolve(window.__MYONL_PACK__)
    : fetch("pack.json", {cache: "no-store"})
        .then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); });

  // 启动遮罩：模板里那块 #boot（纯黑 + 一颗脉动的蓝点 + 作品名）。
  // 素材加载完就撤掉；出错也要撤，否则一块黑屏挡住错误文字。
  function dismissBoot() {
    var el = document.getElementById("boot");
    if (!el) return;
    el.classList.add("gone");
    setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
    }, 360);
  }

  bootPack
    .then((data) => {
      pack = data;
      FOCAL = pack.focal || {};
      vm = CORE.createVM(pack);
      return loadAssets();
    })
    .then(() => {
      storeMigrate();            // 旧版散装存档搬进新结构（只搬本作品）
      fit();
      syncOrientationHint(pack.orientation);
      window.addEventListener("resize", () => syncOrientationHint(pack.orientation));
      if (pack.unsupported && pack.unsupported.length) {
        console.warn("[MYONL] 桌面端有、手机端暂不支持：" + pack.unsupported.join("、"));
      }
      dismissBoot();
    })
    .catch((err) => {
      state.error = "加载失败：" + err.message
        + "。单文件版可直接双击打开；分目录版需要静态服务器（file:// 取不到 pack.json）。";
      dismissBoot();
    });
  // ---------- 菜单 / 存档 / 设置（P69）----------
  /* 全部 canvas 自绘：单文件导出版和分目录版共用同一份逻辑，DOM 覆盖层在单文件里会丢样式。
     设置只存本机 localStorage（离线作品没有服务器），键名不分游戏——换作品也沿用同一套手感。*/

  function loadPrefs() {
    try {
      // 旧键迁移：P85 之前的顶层 myonl:prefs 与 myonl:helpSeen
      const legacy = localStorage.getItem("myonl:prefs");
      if (legacy && !localStorage.getItem(PREF_KEY)) {
        localStorage.setItem(PREF_KEY, legacy);
        localStorage.removeItem("myonl:prefs");
      }
      if (localStorage.getItem("myonl:helpSeen") === "1") {
        helpSeen = true;
        localStorage.removeItem("myonl:helpSeen");
      }
      const v = JSON.parse(localStorage.getItem(PREF_KEY) || "{}");
      if (v.helpSeen === 1) helpSeen = true;
      // 老玩家（已经看过「怎么玩」的）不再弹首启配置询问：那是给第一次打开的人看的
      if (v.setupDone === 1 || helpSeen) setupDone = true;
      if (typeof v.speed === "number") PREF.speed = v.speed;
      if (typeof v.text === "number") PREF.text = v.text;
      if (typeof v.vol === "number") PREF.vol = v.vol;
      if (typeof v.auto === "number") PREF.auto = v.auto;
      // P84：quality / skip / orient 原来写了但没读回来 —— 玩家关了快进、调了画质，
      // 关掉网页再进就全恢复默认，这种"记不住设置"是最廉价的廉价感。
      if (typeof v.quality === "number") PREF.quality = v.quality;
      if (v.read === "light") PREF.read = "light";
      if (typeof v.skip === "number") PREF.skip = v.skip;
      if (v.orient === "auto" || v.orient === "portrait" || v.orient === "landscape") {
        PREF.orient = v.orient;
      }
      if (typeof v.dlg === "number") PREF.dlg = Math.max(0, Math.min(2, Math.trunc(v.dlg)));
    } catch (e) { /* 隐私模式禁读 */ }
  }

  function savePrefs() {
    const o = Object.assign({}, PREF, {helpSeen: helpSeen ? 1 : 0, setupDone: setupDone ? 1 : 0});
    try { localStorage.setItem(PREF_KEY, JSON.stringify(o)); } catch (e) { /* 禁写 */ }
  }

  function markHelpSeen() { helpSeen = true; savePrefs(); }

  function cps() { return BASE_CPS * PREF.speed; }

  /* 字号放大后不能只是字变大：行高、名字牌、可用行数都要跟着改，否则会挤出面板 */
  function applyTextScale() {
    if (PREF.text === 1) return;
    const k = PREF.text;
    L.fs = Math.round(L.fs * k);
    L.lineH = Math.round(L.lineH * k);
    L.nameSize = Math.round(L.nameSize * k);
    L.maxTextRows = k > 1 ? 4 : 6;
    L.textW = L.panelW - L.padX * 2;
  }

  function slotCount() { return 6; }

  function previewLine() {
    if (!state.say) return "";
    const who = state.say.char ? state.say.char + "：" : "";
    return (who + (state.say.text || "")).slice(0, 18);
  }

  function readSlot(i) { return storeSlot(i); }

  function writeSlot(i) {
    // 没有在跑的进度就明说（storeErr=2），不要静默 return ——
    // 玩家点了格子、什么都没有发生，只会以为"存上了"。
    if (!vm) { UI.storeErr = 2; return; }
    storeSetSlot(i, {s: vm.save(), t: Date.now(), say: previewLine(), bg: state.bg || "",
                     char: (state.say && state.say.char) || ""});
    UI.t0 = performance.now();
  }

  function loadSlot(i) {
    const d = readSlot(i);
    if (!d || !d.s) return;
    UI.open = false;
    state.scene = "game";
    state.ended = false;
    state.say = null;
    state.lines = [];
    state.choice = null;
    state.choiceRects = [];
    mgCleanup();
    state.minigame = null;
    state.minigameRects = [];
    state.waitUntil = 0;
    vm.load(d.s);
    state.bg = vm.state.bg || "";
    state.cg = vm.state.cg || "";
    state.sprites = (vm.state.sprites || []).slice();
    state.fg = vm.state.fg || null;
    state.anim = vm.state.anim || {};
    state.video = vm.state.video ? Object.assign({}, vm.state.video) : null;
    releaseMovie();          // 读档先清旧片，再按档里的视频类型重新接
    if (state.video) {
      state.video.t0 = performance.now();
      if (state.video.file) warmMovie(); else warmVideo();
    }
    if (vm.state.music) playMusic(vm.state.music, 0, 0);
    next();
    settleAfterLoad();
    // 走到脚本末尾也没有台词（作者在结尾只放了 @end）时，存档那句补上，
    // 别让"读档"变成一个纯黑画面。
    if (!state.say && !state.choice && !state.ended && d.say) {
      state.say = {char: d.char || "", text: String(d.say)};
      state.lines = wrap(CORE.stripRich(String(d.say)), L.textW);
      state.typeStart = performance.now() - 9999;
      state.typedBefore = 0;
    }
  }

  function openMenu() { UI.open = true; UI.view = "menu"; UI.t0 = performance.now(); }

  /* 直接开某一页（右侧竖列用），跳过"先进菜单再点一层" */
  function openPanel(view) { UI.open = true; UI.view = view; UI.t0 = performance.now(); }

  /* 安卓壳的返回键先问这里。返回 false 时壳会 finish()，所以这里只在自己真的处理了的时候说 true。

     老的写法在游戏里永远 return true（scene 一直是 "game"，走不到最后一行），
     玩家在游戏里按返回只能在"菜单开/关"之间来回，永远退不出去 —— 只能杀掉应用。
     现在按层级逐层消费：
       内嵌试玩 → 通知外层关层（外层关掉之后就是编辑器了）
       面板开着 → 子页先回菜单，菜单页才关面板
       游戏里   → 开菜单
       标题/结局 → 真的让壳退出（这里就是应用入口，返回=退出是标准行为）
  */
  window.myonlBack = function () {
    if (isEmbedded()) { exitDemo(); return true; }
    if (UI.open) {
      // 在存档/设置/回顾子页按返回，应该先回菜单，而不是一下把整个面板关掉
      if (UI.view && UI.view !== "menu") { UI.view = "menu"; return true; }
      UI.open = false;
      return true;
    }
    if (state.scene === "game" && !state.error) { openPanel("menu"); return true; }
    if (state.scene === "ending") { state.scene = "title"; return true; }
    return false;
  };

  function stamp(t) {
    const d = new Date(t || 0);
    const p2 = (n) => (n < 10 ? "0" : "") + n;
    return (d.getMonth() + 1) + "-" + p2(d.getDate()) + " " + p2(d.getHours()) + ":" + p2(d.getMinutes());
  }

  function menuBtnSize() {
    // 原来 0.105 → 最小 64px：竖屏 390 宽时是 68，两个键就把右上角占满，
    // 右侧竖列又各 56 —— 五个控件互相争焦点。收到 0.072（最小 44，正好是手指的舒适下限），
    // 让画面回来的第一眼是立绘，不是按钮。
    return Math.min(96, Math.max(44, Math.round(Math.min(L.viewW, L.viewH) * 0.072)));
  }

  /* 菜单键放在喇叭左边：右上角本来就是"两个键"的位置，玩家不用记新手势 */
  function menuRect() {
    const s2 = menuBtnSize();
    const m = Math.round(Math.min(L.viewW, L.viewH) * 0.03);
    const mr = muteRect();
    return {x: mr.x - s2 - Math.round(m * 0.5), y: m, w: s2, h: s2};
  }

  function drawMenuButton() {
    if (state.scene !== "game" || state.error) return;
    // 小游戏卡点期间收起右上角菜单钮：卡是暂停态，存档/读档此刻没有意义，
    // 且它会和卡面右缘挤在一起（390 竖屏实测贴着「设」字）
    if (state.minigame) return;
    const r = menuRect();
    ctx.save();
    // P97：去掉那圈 1px 描边。深色底上一圈等亮度细线就是"图标按钮"的模样，
    // 只留一个半透明圆 + 三条线，它才真的缩进画面里。
    ctx.globalAlpha = 0.55;
    roundRect(r.x, r.y, r.w, r.h, r.h / 2, "rgba(12,14,20,.86)");
    ctx.globalAlpha = 1;
    const cx = r.x + r.w / 2;
    const cy = r.y + r.h / 2;
    const half = r.w * 0.17;
    ctx.strokeStyle = "rgba(240,244,255,.76)";
    ctx.lineWidth = Math.max(1.5, Math.round(r.h * 0.026));
    ctx.lineCap = "round";
    for (let i = -1; i <= 1; i++) {
      ctx.beginPath();
      ctx.moveTo(cx - half, cy + i * r.h * 0.16);
      ctx.lineTo(cx + half, cy + i * r.h * 0.16);
      ctx.stroke();
    }
    ctx.restore();
    // 验收脚本用（onTap 走 menuRect 判定）
    hit("menuBtn", r.x, r.y, r.w, r.h);
  }

  /* ---- 右侧竖列工具条 --------------------------------------------------------
     对齐桌面 QUICKBAR：存 / 读 / 回 / 自 / 快 / 设（能全屏再加一颗「全」）。
     导航动作在 ☰ 菜单，播放开关（自动 / 快进）常驻屏边，不用进菜单就能切。 */
  const ORBIT = [
    ["save", "存"], ["load", "读"], ["log", "回"],
    ["auto", "自"], ["skip", "快"], ["settings", "设"],
  ];

  /* P519：手动全屏。
     P517 去掉了"进游戏自动 requestFullscreen"，之后就没有任何全屏入口了 ——
     桌面玩家只能自己按 F11，手机上没有这个键。不支持全屏的环境（iPhone Safari、
     内嵌试玩的 iframe）不画这颗键：摆一个按不动的按钮比不摆更糟。 */
  function fsSupported() {
    if (isEmbedded()) return false;
    const el = document.documentElement;
    return !!(el && (el.requestFullscreen || el.webkitRequestFullscreen));
  }
  function isFullscreen() {
    return !!(document.fullscreenElement || document.webkitFullscreenElement);
  }
  function toggleFullscreen() {
    const el = document.documentElement;
    try {
      if (isFullscreen()) {
        const out = document.exitFullscreen || document.webkitExitFullscreen;
        if (out) out.call(document);
        return;
      }
      const ask = el.requestFullscreen || el.webkitRequestFullscreen;
      const p = ask.call(el);
      if (p && p.catch) p.catch(function () {});
    } catch (e) {}
  }
  function orbitItems() {
    return fsSupported() ? ORBIT.concat([["fs", "全"]]) : ORBIT;
  }

  function toggleSkip() { PREF.skip = PREF.skip ? 0 : 1; savePrefs(); state.skipAt = 0; }
  function toggleAuto() { PREF.auto = PREF.auto ? 0 : 3; savePrefs(); state.autoAt = 0; }

  function orbitRect(i) {
    // P520：常驻列是"次级工具条"，不该跟右上主入口一样大。桌面 65 CSS 一颗时整列像一串贴纸，
    // 压到 44 CSS（手机上本来就是 28，不变），层级才跟 ☰ / 音量分开。
    const s2 = Math.min(menuBtnSize(), Math.round(44 / Math.max(0.2, L.scale)));
    const m = Math.round(Math.min(L.viewW, L.viewH) * 0.022);
    const gap = Math.round(s2 * 0.26);
    // 竖列整体垂直居中偏下：从 34% 屏高硬起排会正好压在人脸上/腰上。
    // P97 再往下挪到 55%：46% 那会儿三条正好卡在立绘腰侧，看着跟人物长在一起。
    const n = orbitItems().length;
    const total = (n - 1) * (s2 + gap) + s2;
    const top = Math.round(L.viewH * (L.landscape ? 0.44 : 0.55) - total / 2);
    return {x: L.viewW - m - s2, y: top + i * (s2 + gap), w: s2, h: s2};
  }

  /* 画得小、点得大。
     竖屏 360 宽时按钮只有 26 CSS（78 逻辑 / scale 3），不到手指舒适下限的一半，
     点起来全靠运气。但按 44 CSS 画出来，右上角和竖列会把画面吃掉一大块 ——
     这是当初把它缩到 0.072 的原因，不是不小心。
     所以视觉尺寸一点不动，只把"认不认这一下"的判定区撑到 44 CSS；
     按钮之间因此会重叠，重叠的那一圈归离中心最近的那个，不会串。 */
  const TAP_MIN_CSS = 44;
  // 纯几何：这个点离几个常驻控件里哪个最近（含 44 CSS 的判定半径）。
  // 场景/面板这些门禁在 gameCtrlHit 里，这里只管"点到哪了"，方便单独验。
  function ctrlHitRaw(p) {
    const half = (TAP_MIN_CSS / (L.scale || 1)) / 2;
    const cands = [["menu", menuRect()], ["mute", muteRect()]];
    const items = orbitItems();
    for (let i = 0; i < items.length; i++) cands.push([items[i][0], orbitRect(i)]);
    let best = "", bestD = 2;
    for (let i = 0; i < cands.length; i++) {
      const r = cands[i][1];
      const hw = Math.max(r.w / 2, half);
      const dx = Math.abs(p.x - (r.x + r.w / 2)) / hw;
      const dy = Math.abs(p.y - (r.y + r.h / 2)) / hw;
      // 8 方向的方形判定，取"离中心最远那一维"当距离：最近的赢
      const d = Math.max(dx, dy);
      if (d <= 1 && d < bestD) { bestD = d; best = cands[i][0]; }
    }
    return best;
  }
  function gameCtrlHit(p) {
    if (state.scene !== "game" || state.error || UI.open || state.guide) return "";
    return ctrlHitRaw(p);
  }

  function drawOrbit() {
    if (state.scene !== "game" || state.error || UI.open || state.guide) return;
    if (state.minigame) return;   // 同上：暂停态不吃这列浮钮的像素
    const vis = visual();
    const items = orbitItems();
    // P519：六颗孤零零的圆点贴在画面右缘，亮背景上像掉了几个墨点，也看不出是一组控件。
    // 合成一条胶囊工具栏：一整块暗底压住背景，字才有稳定的对比；
    // 亮景（白天、白瓷面板旁的雪景）上也不会"半透明圆消失"。
    const r0 = orbitRect(0);
    const rN = orbitRect(items.length - 1);
    const padP = Math.round(r0.w * 0.30);
    const px = r0.x - padP;
    const py = r0.y - padP;
    const pw = r0.w + padP * 2;
    const ph = (rN.y + rN.h - r0.y) + padP * 2;
    roundRect(px, py, pw, ph, Math.min(pw, ph) / 2, "rgba(8,10,16,.46)");
    ctx.save();
    ctx.strokeStyle = "rgba(255,255,255,.14)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(px + pw / 2, py);
    ctx.arcTo(px + pw, py, px + pw, py + ph, Math.min(pw, ph) / 2);
    ctx.arcTo(px + pw, py + ph, px, py + ph, Math.min(pw, ph) / 2);
    ctx.arcTo(px, py + ph, px, py, Math.min(pw, ph) / 2);
    ctx.arcTo(px, py, px + pw, py, Math.min(pw, ph) / 2);
    ctx.closePath();
    ctx.stroke();
    ctx.restore();
    for (let i = 0; i < items.length; i++) {
      const r = orbitRect(i);
      const rad = r.h / 2;
      const id = items[i][0];
      const on = (id === "auto" && !!PREF.auto) || (id === "skip" && !!PREF.skip);
      // 分隔：一条极淡的短线，把"一组控件"切成能数清几颗
      if (i > 0) {
        const gy = r.y - Math.round((r.w * 0.26) / 2);
        ctx.save();
        ctx.strokeStyle = "rgba(255,255,255,.20)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(r.x + r.w * 0.22, gy);
        ctx.lineTo(r.x + r.w * 0.78, gy);
        ctx.stroke();
        ctx.restore();
      }
      // 开着的开关（自动 / 快进）给一块实心圆：位置本身就说清"现在是开的"
      if (on) roundRect(r.x + Math.round(r.w * 0.06), r.y + Math.round(r.h * 0.06),
                        r.w - Math.round(r.w * 0.12), r.h - Math.round(r.h * 0.12),
                        rad, vis.accentFill);
      ctx.save();
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillStyle = on ? "#fff" : "rgba(240,244,255,.82)";
      ctx.font = "500 " + Math.round(r.w * 0.36) + "px " + FACE;
      ctx.fillText(items[i][1], r.x + r.w / 2, r.y + r.h / 2 + 1);
      ctx.restore();
      // 只用于验收脚本定位（onTap 走 gameCtrlHit，不读这里）
      hit("orbit:" + id, r.x, r.y, r.w, r.h);
    }
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
  }

  /* 横屏只有 390 高，5 个按钮按竖屏的尺寸会顶到屏幕上下边 */
  // P102：竖屏菜单从 8 行变 9 行，行高 2.3 → 2.12，否则最底下「回到标题」会被屏底裁掉半行
  function menuRowH() { return Math.round(L.fs * (L.landscape ? 1.75 : 2.12)); }
  function menuGap() { return Math.round(L.fs * (L.landscape ? 0.22 : 0.16)); }
  function setRowH() { return Math.round(L.fs * (L.landscape ? 2.0 : 2.4)); }
  /* 回顾一页几行：横屏矮，一页 6 行；竖屏高，7 行 */
  function logRows() { return L.landscape ? 6 : 7; }
  function logRowH() { return Math.round(L.fs * 1.45); }
  function logGap() { return Math.round(L.fs * 0.3); }

  /* 面板高度跟着内容走：写死 74% 会在底部留一大片空，还漏出后面的对话框 */
  function menuPanel() {
    const land = L.landscape;
    const w = land ? Math.min(L.viewW * 0.62, 900) : L.viewW * 0.94;
    // P519：宽屏上菜单不再是一块浮在画面正中的小卡片 —— 它从右上角那颗 ☰ 里弹出来，
    // 所以就该挂在 ☰ 正下方、贴右缘，和入口是一条竖线。居中的时候左边一大片空、
    // 卡片还正好压在人物身上，点开和点选是两条视线。
    const cssW = L.viewW * (L.scale || 1);
    const side = UI.view === "menu" && land && cssW >= 900;
    const sideW = Math.round(Math.min(340 / Math.max(0.2, L.scale), L.viewW * 0.32));
    // 菜单瘦成一列导航窄条：不再铺两列宽面板，背景画面大面积露出。
    const menuW = side ? sideW : (land ? Math.min(L.viewW * 0.42, 520) : L.viewW * 0.92);
    const pad = Math.round(w * 0.055);
    const headH = Math.round(L.fs * 1.85);
    const footH = Math.round(L.fs * 2.3);
    const gap = Math.round(L.fs * 0.55);
    let bodyH;
    if (UI.view === "menu") {
      // 列表行数跟着 menuItems() 走，一列排。
      const mrows = Math.ceil(menuItems().length / 1);
      bodyH = Math.round(L.fs * 0.35)
              + mrows * (menuRowH() + menuGap());
    } else if (UI.view === "settings") {
      // 行数与列数从 settingsGroups() 现算，不再写死（作品限定方向时那一条不出现）。
      // 写死 6 行 / 横屏 3 行的时候，列表已经长到 7 组，最后那组「对话框」被挤出面板底边。
      bodyH = Math.round(L.fs * 0.3)
              + settingsRows() * (setRowH() + settingsGap());
    } else if (UI.view === "log") {
      // 按「这一页实际有几条」留高：最后一页常常只剩三四条，
      // 照 7 行的固定高度留位，底下就是一整块空 —— 之前就是这样。
      const hist = state.history || [];
      const per = logRows();
      const pages = Math.max(1, Math.ceil(hist.length / per));
      const pg = Math.min(Math.max(0, UI.logPage || 0), pages - 1);
      const shown = hist.length ? Math.min(per, hist.length - pg * per) : 2;
      bodyH = Math.round(L.fs * 0.5)
               + Math.max(2, shown) * (logRowH() + logGap())
               + Math.round(L.fs * 2.4);
    } else {
      const rows = land ? 2 : 3;
      // 必须和 drawSlots() 里的 ch 一致，否则面板比格子高、底下空出一条
      const ch = Math.round(L.fs * (land ? 4.4 : 3.9));
      bodyH = Math.round(L.fs * 0.4) + rows * (ch + gap);
    }
    // 回顾要一屏能读，比菜单面板宽；横屏设置两列，也要更宽才装得下两组
    const w2 = UI.view === "menu"
      ? menuW
      : UI.view === "log"
      ? (land ? Math.min(L.viewW * 0.78, 1100) : L.viewW * 0.92)
      : UI.view === "settings"
        ? (land ? Math.min(L.viewW * 0.78, 1180) : L.viewW * 0.88)
        : w;
    const pad2 = Math.round(w2 * 0.055);
    // 存档页的脚注只有一行，按菜单页的 footH 留位会在格子下面空出一条空洞；
    // 设置页的说明文案 P97 已删，再按 footH 留就是一块纯空。
    const footUsed = (UI.view === "save" || UI.view === "load")
      ? Math.round(L.fs * 1.6)
      : UI.view === "settings" ? Math.round(L.fs * 0.45)
        // P102：菜单页最后一项就是「回到标题」，脚注区没有字可写 —— 按 footH 留 42px
        // 会在列表下面挂一块空幕，背景台词从缝里透出来，一眼就是没画完。
        : UI.view === "menu" ? Math.round(L.fs * 0.5) : footH;
    const h = Math.min(headH + bodyH + footUsed + pad2, L.viewH * (land ? 0.96 : 0.88));
    // 竖屏做成"底部抽屉"：贴屏底、左右留 3% 边。原来垂直居中浮在半空，
    // 上下各一整块黑，看着像一张贴在墙上的纸。
    // 底部间距必须用 L.bottom（含全面屏手势条的安全区）：写死 3% 的话，
    // 手势条会压住最后一行 —— 菜单页是「回到标题」，存档页是「清空存档」。
    // 侧挂菜单（P519）不贴底：它跟 ☰ 对齐，从按钮下沿往下排，高度按内容走。
    const yTop = side ? Math.min(menuRect().y + menuBtnSize() + Math.round(12 / Math.max(0.2, L.scale)),
                                L.viewH - h - L.bottom) : 0;
    const y = land
      ? (side ? yTop : (L.viewH - h) / 2)
      : L.viewH - h - L.bottom;
    const x = side ? L.viewW - w2 - Math.round(18 / Math.max(0.2, L.scale))
                   : (L.viewW - w2) / 2;
    return {x: x, y: y, w: w2, h: h, pad: pad2, headH: headH, side: side};
  }

  function hit(id, x, y, w, h) { UI.rects.push({id: id, x: x, y: y, w: w, h: h}); }

  function uiButton(id, x, y, w, h, label, opts) {
    const o = opts || {};
    const on = !!o.on;
    const r = Math.round(Math.min(h / 2, 18));
    const vis = visual();
    const bg = o.bg || (on ? (o.accent || vis.accentFill) : vis.cardBg);
    roundRect(x, y, w, h, r, bg);
    if (!on) {
      ctx.save();
      ctx.strokeStyle = o.edge || vis.cardEdge;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x + r, y);
      ctx.arcTo(x + w, y, x + w, y + h, r);
      ctx.arcTo(x + w, y + h, x, y + h, r);
      ctx.arcTo(x, y + h, x, y, r);
      ctx.arcTo(x, y, x + w, y, r);
      ctx.closePath();
      ctx.stroke();
      ctx.restore();
    }
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = o.fg || (on ? "#fff" : (o.dim ? vis.inkFaint : vis.menuText));
    ctx.font = (o.weight || 600) + " " + (o.fs || Math.round(h * 0.30)) + "px " + FACE;
    ctx.fillText(label, x + w / 2, y + h / 2 + 1);
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    if (o.disabled) return;
    hit(id, x, y, w, h);
  }

  // 画面方向的三档文字：菜单里直接点一次循环切换，不用再进「设置 → 画面方向」
  function orientLabel() {
    // P255：作品限定了方向时，这里显示的就是那个"限定"，不是玩家的偏好
    const v = LOCK_ORIENT !== "auto" ? LOCK_ORIENT : PREF.orient;
    return v === "portrait" ? "竖屏"
      : v === "landscape" ? "横屏" : "自动";
  }

  // 菜单项统一在这里出。被内嵌试玩时多一项「退出试玩」——
  // 试玩最容易让人骂的是"玩完想退，退不出去只能杀掉整个应用"。
  // 面板高度也照这个列表算行数，所以两边不会对不上。
  function menuItems() {
    // 菜单只放导航动作。快进 / 自动 / 方向是播放开关，走右侧常驻钮与设置，
    // 不塞进暂停菜单（对齐桌面 QUICKBAR 与 MENU_ITEMS 的分工）。
    const items = [
      ["resume", "继续游戏"],
      ["toSave", "保存进度"],
      ["toLoad", "读取进度"],
      ["toSet", "设置"],
      ["toTitle", "回到标题"],
    ];
    if (isEmbedded()) items.push(["exitDemo", "退出试玩"]);
    return items;
  }

  function drawMenuList(x, y, w, p) {
    const items = menuItems();
    const vis = visual();
    const cols = 1;
    const perCol = Math.ceil(items.length / cols);
    const colGap = Math.round(L.fs * 0.6);
    const colW = (w - colGap * (cols - 1)) / cols;
    const rowH = menuRowH();
    const gap = menuGap();
    const padX = Math.round(L.fs * 0.66);
    const top = y + Math.round(L.fs * 0.35);
    items.forEach((pair, idx) => {
      const id = pair[0];
      const label = pair[1];
      const toggle = !!pair[2];
      const on = id === "resume";
      const ci = Math.floor(idx / perCol);
      const ri = idx % perCol;
      const bx = x + ci * (colW + colGap);
      const by = top + ri * (rowH + gap);
      if (on) {
        roundRect(bx, by, colW, rowH, Math.round(rowH * 0.18), vis.selBg);
        roundRect(bx, by + Math.round(rowH * 0.26),
                  Math.max(3, Math.round(rowH * 0.055)), rowH - Math.round(rowH * 0.52),
                  2, vis.selBorder);
      }
      if (idx + 1 < items.length) {
        ctx.save();
        ctx.strokeStyle = vis.divider;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(bx + padX, by + rowH + Math.round(gap / 2) + 0.5);
        ctx.lineTo(bx + colW - padX * 0.4, by + rowH + Math.round(gap / 2) + 0.5);
        ctx.stroke();
        ctx.restore();
      }
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillStyle = on ? vis.selFg : vis.menuText;
      ctx.font = (on ? 600 : 500) + " " + uiText(0.62, 14) + "px " + FACE;
      ctx.fillText(label, bx + padX, by + rowH / 2);

      const ax = bx + colW - padX * 0.7;
      const ay = by + rowH / 2;
      if (toggle) {
        // 开关：右侧一个小圆点，开=强调色、关=淡色
        ctx.beginPath();
        ctx.arc(ax - Math.round(L.fs * 0.2), ay, Math.max(3, Math.round(L.fs * 0.14)), 0, Math.PI * 2);
        ctx.fillStyle = on ? vis.selBorder : vis.menuSub;
        ctx.fill();
      } else {
        const s3 = Math.round(L.fs * 0.18);
        ctx.strokeStyle = vis.menuSub;
        ctx.lineWidth = Math.max(1.5, Math.round(L.fs * 0.06));
        ctx.beginPath();
        ctx.moveTo(ax - s3 * 0.7, ay - s3);
        ctx.lineTo(ax + s3 * 0.3, ay);
        ctx.lineTo(ax - s3 * 0.7, ay + s3);
        ctx.stroke();
      }
      hit(id, bx, by, colW, rowH);
    });

    ctx.textAlign = "left";
  }

  function drawSlotCard(id, x, y, w, h, d, saving, no) {
    const empty = !d;
    const vis = visual();
    const r = Math.round(Math.min(h / 6, 16));
    // P98：有档的格子铺一张当时的背景图。
    // 原来有档和空档长得一样（都是一行字），六个格子读起来是张列表；
    // 铺上图之后"哪一幕"不用读字就认出来了。老档没有 bg 字段 → 退回实底，不报错。
    const shot = empty ? null : (getAsset(d.bg) || (d.bg ? getAsset(d.bg + "_p") : null));
    if (!empty && !shot) roundRect(x, y, w, h, r, vis.cardBg);
    if (shot) {
      ctx.save();
      pathRound(x, y, w, h, r);
      ctx.clip();
      // cover 裁切、纵向偏上：背景的信息基本都在上半部，居中会把关键区域切掉
      const s = Math.max(w / shot.width, h / shot.height);
      const iw = shot.width * s;
      const ih = shot.height * s;
      ctx.drawImage(shot, x + (w - iw) / 2, y + (h - ih) * 0.35, iw, ih);
      // 左重右轻的压暗：文字压在左侧，右边把画面留出来
      const sg = ctx.createLinearGradient(x, y, x + w, y);
      sg.addColorStop(0, "rgba(6,8,12,.80)");
      sg.addColorStop(0.55, "rgba(6,8,12,.52)");
      sg.addColorStop(1, "rgba(6,8,12,.28)");
      ctx.fillStyle = sg;
      ctx.fillRect(x, y, w, h);
      ctx.restore();
    }
    ctx.save();
    if (empty) ctx.setLineDash([Math.max(4, Math.round(L.fs * 0.17)), Math.max(4, Math.round(L.fs * 0.15))]);
    ctx.strokeStyle = empty ? vis.inkFaint : vis.cardEdge;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
    ctx.stroke();
    ctx.restore();

    const ix = x + Math.round(w * 0.055);
    const avail = w - Math.round(w * 0.055) * 2;   // 卡片里能写字的内宽
    // P519：有截图时字压在暗色渐变上，用纯白；没有截图（老档 / 存档失败回退）
    // 的时候底色是皮肤给的浅卡，还写死白字就是白上白 —— 这里跟皮肤走。
    const inkMain = (empty || !shot) ? vis.menuText : "rgba(240,244,255,.96)";
    const inkSub = (empty || !shot) ? vis.inkSoft : "rgba(240,244,255,.72)";
    const inkDim = (empty || !shot) ? vis.inkFaint : "rgba(240,244,255,.34)";
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillStyle = empty ? vis.inkFaint : inkMain;
    ctx.font = "600 " + uiText(0.56, 13) + "px " + FACE;
    ctx.fillText(no + " 号档", ix, y + Math.round(h * 0.11));

    ctx.font = "400 " + uiText(0.46, 12) + "px " + FACE;
    if (empty) {
      ctx.fillStyle = vis.inkFaint;
      ctx.fillText(saving ? "空 · 点这里存" : "空", ix, y + Math.round(h * 0.40));
    } else {
      ctx.fillStyle = inkSub;
      // P100：按卡片的真实内宽收字。原来 hard slice(0,16)，
      // 横屏三列时卡片比竖屏两列窄，16 个中文字会横着压到隔壁格子上。
      ctx.fillText(ellipsisTo(String(d.say || "（存档）"), avail), ix, y + Math.round(h * 0.34));
      ctx.fillStyle = inkDim;
      ctx.font = "400 " + uiText(0.38, 11) + "px " + FACE;
      ctx.fillText(ellipsisTo(stamp(d.t), avail), ix, y + h - Math.round(L.fs * 0.70));
    }
    ctx.textBaseline = "alphabetic";
    if (!saving && empty) return;
    hit(id, x, y, w, h);
  }

  function drawSlots(x, y, w, p) {
    const vis = visual();
    const land = L.landscape;
    const cols = land ? 3 : 2;
    const gap = Math.round(L.fs * 0.55);
    const cw = (w - gap * (cols - 1)) / cols;
    const ch = Math.round(L.fs * (land ? 4.4 : 3.9));
    const saving = UI.view === "save";
    for (let i = 0; i < slotCount(); i++) {
      const rr = Math.floor(i / cols);
      const cc = i % cols;
      const bx = x + cc * (cw + gap);
      const by = y + Math.round(L.fs * 0.4) + rr * (ch + gap);
      drawSlotCard("s" + i, bx, by, cw, ch, readSlot(i), saving, i + 1);
    }
    // 脚注：左边一句说明，右边「清空存档」。存不下的时候这里换成红字 ——
    // 静默失败最难查：玩家以为存上了，下次打开什么都没有。
    const fy = p.y + p.h - Math.round(L.fs * 1.0);
    const done = !!UI.wipeDone && performance.now() - UI.wipeDone < 2600;
    if (UI.storeErr) {
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillStyle = "rgba(255,120,120,.92)";
      ctx.font = "600 " + Math.round(L.fs * 0.5) + "px " + FACE;
      ctx.fillText("存不下了：浏览器存储已满或被禁止", p.x + p.w / 2, fy);
      ctx.textAlign = "left";
      ctx.textBaseline = "alphabetic";
      return;
    }
    if (done) {
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillStyle = "rgba(120,220,160,.9)";
      ctx.font = "600 " + Math.round(L.fs * 0.46) + "px " + FACE;
      ctx.fillText("已清空本作品的进度", p.x, fy);
      ctx.textAlign = "left";
      ctx.textBaseline = "alphabetic";
      return;
    }
    const confirm = !!UI.wipeConfirm && performance.now() - UI.wipeConfirm < 4000;
    const bh = Math.round(L.fs * 1.3);
    // 左边「导出 / 导入」：手机端存档跟 origin 走，换文件就看不见 —— 这是唯一的搬运口
    const bwS = Math.round(L.fs * 3.2);
    const gapB = Math.round(L.fs * 0.3);
    uiButton("exp", p.x, fy - bh / 2, bwS, bh, "导出", {fs: Math.round(L.fs * 0.44)});
    uiButton("imp", p.x + bwS + gapB, fy - bh / 2, bwS, bh, "导入", {fs: Math.round(L.fs * 0.44)});
    const bw = Math.round(L.fs * 4.6);
    uiButton("wipe", p.x + p.w - bw, fy - bh / 2, bw, bh,
             confirm ? "再点一次" : "清空存档",
             {fs: Math.round(L.fs * 0.46), dim: !confirm, on: confirm,
              accent: "rgba(190,60,60,.9)", weight: confirm ? 700 : 500});

    // 中间一行：导出/导入的结果（做成败色），平时是一句提示
    const nx = p.x + bwS * 2 + gapB + Math.round(L.fs * 0.45);
    const nw = p.w - (bwS * 2 + gapB) - bw - Math.round(L.fs * 0.9);
    const fresh = !!UI.notice && performance.now() - (UI.noticeAt || 0) < 4000;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    if (fresh) {
      ctx.fillStyle = UI.noticeOk ? "rgba(120,220,160,.92)" : "rgba(255,120,120,.92)";
      ctx.font = "600 " + Math.round(L.fs * 0.42) + "px " + FACE;
      let t = UI.notice;
      if (ctx.measureText(t).width > nw) {
        let n = t.length;
        while (n > 1 && ctx.measureText(t.slice(0, n) + "…").width > nw) n--;
        t = t.slice(0, n) + "…";
      }
      ctx.fillText(t, nx, fy);
    } else {
      // 写不进存档要当场说清楚，不能"点了没反应、玩家以为存上了"
      const note = UI.storeErr === 2 ? "这局还没在跑，没有可存的进度"
                 : UI.storeErr === 1 ? "这台机器写不进存档（隐私模式或空间不足）"
                 : (saving ? "存在本机 · 换文件前先导出" : "点格子读档");
      // P130：这里原来是 rgba(255,150,120) 的橙红 —— 整屏只有主色是蓝、其余全是灰白，
      // 一个橙红点冒出来像"另一个产品"。错误色统一成别处已经在用的那个红。
      ctx.fillStyle = UI.storeErr ? "rgba(255,120,120,.88)" : vis.inkFaint;
      ctx.font = "400 " + uiText(0.42, 11) + "px " + FACE;
      ctx.fillText(note, nx, fy);
    }
    ctx.textBaseline = "alphabetic";
  }

  // 回顾：手机上一划一点，台词就过去了，漏掉的得能翻回来。
  // 一页放满就停（不做自由滚动 —— canvas 里滚动条手感差），底部用「更早 / 更晚」翻页。
  function drawLog(x, y, w, p) {
    const vis = visual();
    const rows = logRows();
    const rowH = Math.round(L.fs * 1.45);
    const gap = Math.round(L.fs * 0.3);
    const hist = state.history || [];
    const per = rows;
    const pages = Math.max(1, Math.ceil(hist.length / per));
    UI.logPage = Math.min(Math.max(0, UI.logPage || 0), pages - 1);

    let yy = y + Math.round(L.fs * 0.5);
    if (!hist.length) {
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillStyle = vis.inkFaint;
      ctx.font = "400 " + Math.round(L.fs * 0.6) + "px " + FACE;
      ctx.fillText("还没有可回顾的台词", x + w / 2, y + rows * rowH / 2);
      ctx.textAlign = "left";
      return;
    }

    const end = hist.length - UI.logPage * per;
    const start = Math.max(0, end - per);
    for (let i = start; i < end; i++) {
      const h = hist[i];
      const hl = yy + (rowH - L.fs * 1.2) / 2;
      // 一行的结构：名字（角色色）+ 台词，超宽就截断加省略号
      let cx = x;
      if (h.char) {
        ctx.font = "600 " + uiText(0.58, 13) + "px " + FACE;
        ctx.fillStyle = vis.accentInk;
        ctx.textAlign = "left";
        ctx.textBaseline = "top";
        ctx.fillText(h.char, cx, hl + Math.round(L.fs * 0.06));
        cx += ctx.measureText(h.char).width + Math.round(L.fs * 0.6);
      }
      ctx.font = "400 " + uiText(0.58, 13) + "px " + FACE;
      ctx.fillStyle = vis.inkSoft;
      ctx.textAlign = "left";
      ctx.textBaseline = "top";
      let t = h.text || "";
      const room = x + w - cx;
      while (t.length > 1 && ctx.measureText(t).width > room) t = t.slice(0, -1);
      if (t !== (h.text || "")) t = t.slice(0, Math.max(1, t.length - 1)) + "…";
      ctx.fillText(t, cx, hl);
      yy += rowH + gap;
    }

    const per2 = per;
    const total = hist.length;
    const olderAllowed = (UI.logPage + 1) * per2 < total;
    const bw = Math.round(w * 0.28);
    const bh = Math.round(L.fs * 1.6);
    const by = p.y + p.h - Math.round(L.fs * 2.2);
    uiButton("logOlder", x, by, bw, bh, "更早", {dim: !olderAllowed, fs: Math.round(bh * 0.44)});
    uiButton("logNewer", x + w - bw, by, bw, bh, "更晚",
             {dim: UI.logPage === 0, fs: Math.round(bh * 0.44)});
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = vis.inkFaint;
    ctx.font = "400 " + uiText(0.46, 12) + "px " + FACE;
    ctx.fillText("第 " + (UI.logPage + 1) + " / " + pages + " 页 · 按更早往回翻",
                 x + w / 2, by + bh / 2);
    ctx.textAlign = "left";
  }

  /* 第一次打开作品的一次性说明。手机上没键盘没右键，用户得先知道点哪、怎么叫菜单 ——
     这一段是「别人愿不愿意继续玩」的门槛，比任何视觉打磨都值。 */
  function drawGuide() {
    const a = Math.min(1, (performance.now() - (state.guideT0 || 0)) / 200);
    ctx.save();
    ctx.globalAlpha = a;
    ctx.fillStyle = "rgba(4,6,12,.62)";
    ctx.fillRect(0, 0, L.viewW, L.viewH);

    const w = L.landscape ? Math.min(L.viewW * 0.54, 820) : L.viewW * 0.86;
    const pad = Math.round(w * 0.058);
    const titleH = Math.round(L.fs * 2.1);
    const rowH = Math.round(L.fs * (L.landscape ? 2.05 : 2.35));
    const btnH = Math.round(L.fs * 2.1);
    const h = titleH + 3 * rowH + btnH + pad * 2;
    const x = (L.viewW - w) / 2;
    const y = (L.viewH - h) / 2;
    const rr = Math.round(w * 0.038);
    roundRect(x, y, w, h, rr, "rgba(17,20,29,.98)");
    ctx.strokeStyle = "rgba(255,255,255,.10)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
    ctx.stroke();

    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#f2f5ff";
    ctx.font = "700 " + Math.round(L.fs * 0.86) + "px " + FACE;
    ctx.fillText("怎么玩", x + pad, y + pad + titleH / 2 - Math.round(L.fs * 0.2));

    // P519：菜单入口早就从「长按」换成右上角 ☰ 了，引导却只教长按 ——
    // 第一次进来的人找不到那颗键。两行都给，字号也抬到看得清。
    const rows = [
      ["轻点画面", "推进一句；再点一次整句立显"],
      ["右上角", "菜单键：存档、读档、回顾、设置"],
      ["选项出现", "直接点你想选的那一句"],
    ];
    let yy = y + pad + titleH;
    const keyW = Math.round(L.fs * 3.4);
    for (const r of rows) {
      // P520：一屏只留一处颜色。三颗说明芯片原来也染蓝，跟下面的主按钮抢，
      // 眼睛不知道该先看哪；改成中性底 + 正文色，颜色只留给「开始」。
      roundRect(x + pad, yy + Math.round(rowH * 0.18), keyW,Math.round(rowH * 0.62),
                Math.round(rowH * 0.2), "rgba(255,255,255,.06)");
      ctx.fillStyle = "rgba(240,244,255,.92)";
      ctx.font = "600 " + uiText(0.5, 12) + "px " + FACE;
      ctx.textAlign = "center";
      ctx.fillText(r[0], x + pad + keyW / 2, yy + rowH / 2 - Math.round(L.fs * 0.06));
      ctx.textAlign = "left";
      ctx.fillStyle = "rgba(240,244,255,.72)";
      ctx.font = "400 " + uiText(0.5, 12) + "px " + FACE;
      ctx.fillText(r[1], x + pad + keyW + Math.round(L.fs * 0.7), yy + rowH / 2);
      yy += rowH;
    }

    const bh = btnH;
    uiButton("guideOk", x + pad, y + h - pad - bh, w - pad * 2, bh, "开始",
             {on: true, fs: Math.round(bh * 0.44)});
    ctx.restore();
    // 引导层是半透明的满屏遮罩，退出键得压在它上面，不然第一次进游戏就退不出去
    drawExitChip();
  }

  /* ---------- 首启配置询问 ----------
     一屏只问一件事：三个大按钮 + 一句话 + 右下「下一步」。
     为什么不把设置项堆一页：第一次打开的人不知道自己想要什么，
     六项并排只会让人关掉。问完这三屏（画面 / 台词排法 / 怎么玩）就够开局了，
     剩下的细节全在设置里，随时能改。 */
  const SETUP_Q = [
    {key: "orient", q: "用哪种画面？", hint: "拿不准就选自动，转手机时会自己换", 
     opts: [["自动", "跟着手机转", "auto"], ["竖屏", "单手拿，字更大", "portrait"], ["横屏", "画面更宽，像看电影", "landscape"]]},
    {key: "dlg", q: "台词怎么排？", hint: "三档都只是换个样子，剧情不受影响",
     opts: [["幕", "居中的一句话，留白多", 1], ["经典", "叠在画面底部", 0], ["字幕", "贴底细条，最不挡画面", 2]]},
  ];

  function setupStep() { return Math.min(state.setup ? state.setup.step : 0, SETUP_Q.length); }

  function drawSetup() {
    const s = state.setup;
    const W = L.viewW, H = L.viewH, u = Math.min(W, H), land = W > H;
    const vis = visual();
    const a = Math.min(1, (performance.now() - (s.t0 || 0)) / 180);
    ctx.save();
    ctx.globalAlpha = a;
    // 标题页的字是纯白 + 亮蓝，只压 .92 还是会从底下透出来抢眼（横屏尤其明显）。
    // 压到 .955：背景只剩一点氛围，"正在玩哪个作品"仍然认得出来，但不会跟向导打架。
    ctx.fillStyle = "rgba(6,8,14,.955)";
    ctx.fillRect(0, 0, W, H);

    const step = setupStep();
    const isHow = step >= SETUP_Q.length;
    // 卡片宽度不能只按屏宽百分比：字号在 CSS 里是固定 ~18px，屏一宽卡片就跟着变宽，
    // 于是行里 label 和说明被拉到两头、中间一大片空白（平板竖屏最明显）。
    // 用「字号 × 22」当上限 —— 大约一行 20 个中文字，手机上不生效（本来就窄），平板上收回来。
    const baseW = land ? Math.min(W * 0.66, 800) : W * 0.88;
    // 横屏还要给右侧那行说明留位置，上限放宽到 32 个字宽。
    const w = Math.min(baseW, L.fs * (land ? 32 : 22));
    const pad = Math.round(w * 0.062);
    const fs = L.fs;
    const rowH = Math.round(fs * (land ? 1.95 : 2.15));
    const gap = Math.round(fs * 0.36);
    const btnH = Math.round(fs * 2.2);
    const headH = Math.round(fs * 1.35);
    const titleH = Math.round(fs * 1.6);
    const hintH = Math.round(fs * 1.25);
    const rows = 3;
    const h = pad + headH + titleH + hintH + rows * (rowH + gap) - gap + btnH + pad;
    const x = Math.round((W - w) / 2);
    const y = Math.round((H - h) * (window.innerHeight >= 1000 ? 0.40 : 0.50));
    const rr = Math.round(w * 0.036);

    roundRect(x, y, w, h, rr, "rgba(15,18,27,.99)");
    ctx.save();
    ctx.strokeStyle = "rgba(255,255,255,.10)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
    ctx.stroke();
    ctx.restore();

    // 抬头：左边说是第几步，右边三个点 —— 让玩家知道"还有几屏就结束"
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "rgba(240,244,255,.40)";
    ctx.font = `600 ${Math.round(fs * 0.46)}px ${FACE}`;
    ctx.fillText("首次设置 · " + (step + 1) + "/" + (SETUP_Q.length + 1), x + pad, y + pad + headH * 0.4);
    const dotR = Math.round(fs * 0.15), dotGap = Math.round(fs * 0.55);
    const dotsW = (SETUP_Q.length + 1) * dotGap;
    for (let i = 0; i <= SETUP_Q.length; i++) {
      const cx = x + w - pad - dotsW + dotGap * i + dotR;
      ctx.beginPath();
      ctx.arc(cx, y + pad + headH * 0.4, dotR, 0, Math.PI * 2);
      ctx.fillStyle = i <= step ? vis.accentFill : "rgba(255,255,255,.16)";
      ctx.fill();
    }

    // 标题 + 一句解释
    const q = isHow ? {q: "怎么玩", hint: "手机上没有右键和滚轮，记住这三个动作就够"} : SETUP_Q[step];
    ctx.fillStyle = "#f4f7ff";
    ctx.font = `800 ${Math.round(fs * 1.02)}px ${FACE}`;
    ctx.fillText(q.q, x + pad, y + pad + headH + titleH * 0.5);
    ctx.fillStyle = "rgba(240,244,255,.52)";
    ctx.font = `400 ${Math.round(fs * 0.48)}px ${FACE}`;
    ctx.fillText(q.hint, x + pad, y + pad + headH + titleH + hintH * 0.35);

    let yy = y + pad + headH + titleH + hintH;
    const rowX = x + pad, rowW = w - pad * 2;
    const rowRR = Math.round(rowH * 0.24);

    if (isHow) {
      // 第三屏：不讲设置，讲操作 —— 原来那张「怎么玩」卡并进来，少一步点
      const rowsHow = [
        ["轻点画面", "推进一句；没读完再点，整句立刻出来"],
        ["右上角", "菜单键：存档、读档、回顾、设置"],
        ["选项出现", "直接点你想选的那一句"],
      ];
      for (const r of rowsHow) {
        roundRect(rowX, yy, rowW, rowH, rowRR, "rgba(255,255,255,.045)");
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillStyle = "#9dbcff";
        ctx.font = `700 ${Math.round(fs * 0.6)}px ${FACE}`;
        ctx.fillText(r[0], rowX + pad * 0.62, yy + rowH / 2);
        ctx.fillStyle = "rgba(240,244,255,.50)";
        ctx.font = `400 ${Math.round(fs * 0.44)}px ${FACE}`;
        ctx.textAlign = "right";
        ctx.fillText(r[1], rowX + rowW - pad * 0.62, yy + rowH / 2 + 1);
        yy += rowH + gap;
      }
      ctx.textAlign = "left";
    } else {
      q.opts.forEach((o, i) => {
        const on = s.picks[q.key] === o[2];
        roundRect(rowX, yy, rowW, rowH, rowRR,
                  on ? vis.accentSoft : "rgba(255,255,255,.05)");
        ctx.save();
        ctx.strokeStyle = on ? hexA(vis.accentFill, 0.8) : "rgba(255,255,255,.09)";
        ctx.lineWidth = on ? 2 : 1;
        ctx.beginPath();
        ctx.moveTo(rowX + rowRR, yy);
        ctx.arcTo(rowX + rowW, yy, rowX + rowW, yy + rowH, rowRR);
        ctx.arcTo(rowX + rowW, yy + rowH, rowX, yy + rowH, rowRR);
        ctx.arcTo(rowX, yy + rowH, rowX, yy, rowRR);
        ctx.arcTo(rowX, yy, rowX + rowW, yy, rowRR);
        ctx.closePath();
        ctx.stroke();
        ctx.restore();
        if (on) {
          ctx.fillStyle = vis.accentFill;
          ctx.fillRect(rowX + Math.round(pad * 0.28), yy + Math.round(rowH * 0.26),
                       Math.max(3, Math.round(fs * 0.1)), Math.round(rowH * 0.48));
        }
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillStyle = on ? "#eaf1ff" : "rgba(240,244,255,.84)";
        ctx.font = `700 ${Math.round(fs * 0.62)}px ${FACE}`;
        ctx.fillText(o[0], rowX + pad * 0.72, yy + rowH / 2 + 1);
        ctx.textAlign = "right";
        ctx.fillStyle = on ? "rgba(214,230,255,.72)" : "rgba(240,244,255,.42)";
        ctx.font = `400 ${Math.round(fs * 0.44)}px ${FACE}`;
        ctx.fillText(o[1], rowX + rowW - pad * 0.62, yy + rowH / 2 + 1);
        hit("su:" + step + "." + i, rowX, yy, rowW, rowH);
        yy += rowH + gap;
      });
      ctx.textAlign = "left";
    }

    // 底部：最后一屏左侧给「‹ 返回」让选错的人能回去改（这一屏按「开始」就进游戏了，
    // 再放个「跳过」等于两个按钮做同一件事），前面两屏才放很轻的「跳过」。
    const by = y + h - pad - btnH;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "rgba(240,244,255,.46)";
    ctx.font = `500 ${Math.round(fs * 0.5)}px ${FACE}`;
    if (isHow) {
      ctx.fillText("‹ 返回", x + pad + Math.round(fs * 0.1), by + btnH / 2);
      hit("suBack", x + pad - Math.round(fs * 0.3), by, Math.round(fs * 3.4), btnH);
    } else {
      ctx.fillText("跳过", x + pad + Math.round(fs * 0.1), by + btnH / 2);
      hit("suSkip", x + pad - Math.round(fs * 0.3), by, Math.round(fs * 3), btnH);
    }

    const bw = Math.round(rowW * (land ? 0.42 : 0.5));
    uiButton("suNext", x + w - pad - bw, by, bw, btnH, isHow ? "开始" : "下一步",
             {on: true, fs: Math.round(btnH * 0.38)});

    ctx.restore();
    // 向导是满屏的，退出键必须画在它之后（也就是压在它上面），否则第一次试玩就出不去
    drawExitChip();
  }

  function onSetupTap(p) {
    for (const r of UI.rects) {
      if (p.x >= r.x && p.x <= r.x + r.w && p.y >= r.y && p.y <= r.y + r.h) {
        setupAct(r.id);
        return;
      }
    }
  }

  function setupAct(id) {
    const s = state.setup;
    if (!s) return;
    if (id === "suSkip") return finishSetup(true);
    if (id === "suBack") {
      // 回上一步：picks 留着，所以回去时原来选的那项还是亮的
      s.step = Math.max(0, s.step - 1);
      s.t0 = performance.now();
      return;
    }
    if (id === "suNext") {
      if (s.step < SETUP_Q.length) {
        s.step++;
        s.t0 = performance.now();
        return;
      }
      return finishSetup(false);
    }
    if (id.indexOf("su:") === 0) {
      const pair = id.slice(3).split(".");
      const q = SETUP_Q[Number(pair[0])];
      if (!q) return;
      const o = q.opts[Number(pair[1])];
      if (!o) return;
      s.picks[q.key] = o[2];
    }
  }

  /* 收尾：把三个选择落盘，然后直接进游戏。
     helpSeen 一并置真 —— 第三屏已经把「怎么玩」讲完了，不该再弹一次同样的卡。 */
  function finishSetup(skipped) {
    if (!skipped && state.setup) {
      PREF.orient = state.setup.picks.orient;
      // 作品自己限定了方向时，玩家的选择不生效 —— 成品里那一问也已经被跳过
      if (LOCK_ORIENT !== "auto") PREF.orient = LOCK_ORIENT;
      PREF.dlg = Math.max(0, Math.min(2, Math.trunc(state.setup.picks.dlg)));
    }
    state.setup = null;
    setupDone = true;
    helpSeen = true;
    savePrefs();
    fit();
    startGame(false);
  }

  // 设置项统一在这里出。面板高度和绘制都必须数同一个列表：
  // 以前面板按 6 行预留、实际画 7 组，最后那组「对话框」被挤出面板底边。
  const SETTINGS_ALL = [
    ["文字速度", "speed", ["慢", "中", "快"], [0.6, 1, 1.6], PREF.speed],
    ["字号", "text", ["小", "中", "大"], [0.9, 1, 1.15], PREF.text],
    // 音量四档：静音 = 总开关，一键全哑（BGM/音效/语音/视频一起哑，且喇叭图标同步成静音）；
    // 另外三档是「跟随系统」——这里的数只是乘在系统音量上，玩家把手机调小声，作品也跟着小。
    ["音量", "vol", ["静音", "小", "中", "大"], [0, 0.4, 0.7, 1], PREF.vol],
    ["自动翻页", "auto", ["关", "3 秒", "6 秒"], [0, 3, 6], PREF.auto],
    // 弱机自救：降渲染分辨率，字和图会软一点，但帧率能上来
    ["画面质量", "quality", ["流畅", "标准", "清晰"], [0.62, 0.82, 1], PREF.quality],
    // P336：阅读底色。深色保留作者画面；浅色只换对话/选项的文字与底板，
    // 不动背景图，也不把整个作品强行改成另一套美术。
    ["阅读底色", "read", ["深色", "浅色"], ["dark", "light"], PREF.read],
    // 手选方向：横屏作品在竖持手机上也能玩（画布变成上下留黑的一段横屏），
    // 反过来竖屏作品横持手机也能强制竖排 —— 不用真的转手机
    ["画面方向", "orient", ["自动", "竖屏", "横屏"],
     ["auto", "portrait", "landscape"], PREF.orient || "auto"],
    // P101：对话框占多大画面。三档都保证"读得清"，区别在于挡住多少画面：
    // 经典 = 不透明底板（传统 galgame 手感）；幕 = 全宽暗幕、无框（默认，画面留得住）；
    // 字幕 = 同样无框但更轻，几乎像影院字幕。
    ["对话框", "dlg", ["经典", "幕", "字幕"], [0, 1, 2], PREF.dlg],
  ];

  // P255：作品限定了画面方向时，「画面方向」整条不出现 —— 摆一个按不动的键，
  // 比不摆更糟（用户原话："不要多按键不能用"）。面板行列数都从这里现算。
  function settingsGroups() {
    return LOCK_ORIENT === "auto" ? SETTINGS_ALL : SETTINGS_ALL.filter(g => g[1] !== "orient");
  }

  function settingsCols() { return L.landscape ? 2 : 1; }
  function settingsRows() { return Math.ceil(settingsGroups().length / settingsCols()); }
  function settingsGap() { return Math.round(L.fs * 0.5); }

  function drawSettings(x, y, w, p) {
    const vis = visual();
    const groups = settingsGroups();
    const rowH = setRowH();
    const gap = settingsGap();
    const cols = settingsCols();
    const colGap = Math.round(L.fs * 1.1);
    const colW = (w - colGap * (cols - 1)) / cols;
    const perCol = Math.ceil(groups.length / cols);
    for (let gi = 0; gi < groups.length; gi++) {
      const g = groups[gi];
      const label = g[0], key = g[1], labels = g[2], vals = g[3], cur = g[4];
      const ci = Math.floor(gi / perCol);
      const rowIdx = ci === 0 ? gi : gi - perCol;
      const gx = x + ci * (colW + colGap);
      const yy = y + gap + rowIdx * (rowH + gap);
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillStyle = vis.menuText;
      ctx.font = "500 " + uiText(0.56, 14) + "px " + FACE;
      ctx.fillText(label, gx, yy + rowH / 2);

      const segW = Math.round(colW * (cols === 2 ? 0.54 : 0.44));
      const sx = gx + colW - segW;
      const bw = segW / labels.length;
      const bh = Math.round(L.fs * 1.5);
      const sy = yy + (rowH - bh) / 2;
      // P97：三个独立小盒 -> 一条分段控件。
      // 三个各带圆角底和描边的小盒并排，是"三个按钮"，玩家每次都要认一遍哪个是选中的；
      // 一条胶囊底 + 里面一块实心滑块，位置本身就说清了"三选一、当前在哪个"。
      roundRect(sx, sy, segW, bh, bh / 2, vis.segTrack);
      for (let i = 0; i < labels.length; i++) {
        const on = typeof cur === "string"
          ? cur === vals[i]
          : Math.abs(cur - vals[i]) < 0.001;
        const bx = sx + i * bw;
        if (on) {
          roundRect(bx + Math.max(2, Math.round(bw * 0.02)), sy + 2,
                    bw - Math.max(2, Math.round(bw * 0.02)) * 2, bh - 4,
                    (bh - 4) / 2, vis.accentSoft);
        }
        ctx.save();
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillStyle = on ? vis.accentInk : vis.inkSoft;
        ctx.font = (on ? "600 " : "500 ") + Math.max(Math.round(bh * (cols === 2 ? 0.36 : 0.40)), uiPx(12)) + "px " + FACE;
        ctx.fillText(labels[i], bx + bw / 2, sy + bh / 2 + 1);
        ctx.restore();
        hit(key + ":" + i, bx, sy, bw, bh);
      }
      // 行分隔线：六组排下来没有分隔就是一张"表单"，有线才像"设置清单"
      if (rowIdx < perCol - 1) {
        ctx.save();
        ctx.strokeStyle = vis.divider;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(gx, yy + rowH + gap / 2);
        ctx.lineTo(gx + colW, yy + rowH + gap / 2);
        ctx.stroke();
        ctx.restore();
      }
    }
    ctx.textAlign = "left";
  }

  function drawMenu() {
    const p = menuPanel();
    const vis = visual();
    const a = Math.min(1, (performance.now() - UI.t0) / 160);

    ctx.save();
    // 一层轻膜：看得见画面，还知道自己在哪。原来上浅下深压到 0.66，等于把画面关掉。
    // P519：竖屏浮层本来就落在对话框正上方，压到 0.40 时底下的台词还透得出来，
    // 一行字叠一行字 —— 面板本身改成近乎不透明之后，底膜也可以再压深一档。
    const veil = ctx.createLinearGradient(0, 0, 0, L.viewH);
    veil.addColorStop(0, "rgba(4,6,12," + (0.20 * a) + ")");
    veil.addColorStop(1, "rgba(4,6,12," + (0.48 * a) + ")");
    ctx.fillStyle = veil;
    ctx.fillRect(0, 0, L.viewW, L.viewH);
    ctx.globalAlpha = a;
    ctx.translate(0, (1 - a) * Math.round(L.viewH * 0.03));

    const rr = Math.round(p.w * 0.035);
    // 所有浮层页（菜单 / 存档 / 读档 / 设置 / 回顾）面板底都跟作品皮肤走：浅皮浅底深字，深皮深底浅字。
    // P519：不透明度收到 0.97 —— 0.90/0.92 时底下的台词会从面板里透出来，
    // 浅皮更明显（深字 + 底下的浅色台词）。浮层是暂停态，先把"读得清"放第一位。
    const menuPale = vis.menuPale;
    const panelBg = menuPale ? hexA(vis.menuPanel, 0.97) : "rgba(13,16,24,.97)";
    const edge = menuPale ? "rgba(16,20,24,.12)" : "rgba(255,255,255,.09)";
    roundRect(p.x, p.y, p.w, p.h, rr, panelBg);
    ctx.strokeStyle = edge;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(p.x + rr, p.y);
    ctx.arcTo(p.x + p.w, p.y, p.x + p.w, p.y + p.h, rr);
    ctx.arcTo(p.x + p.w, p.y + p.h, p.x, p.y + p.h, rr);
    ctx.arcTo(p.x, p.y + p.h, p.x, p.y, rr);
    ctx.arcTo(p.x, p.y, p.x + p.w, p.y, rr);
    ctx.closePath();
    ctx.stroke();

    const pad = p.pad;
    const headH = p.headH;
    const titles = {menu: "菜单", save: "保存进度", load: "读取进度", settings: "设置", log: "回顾台词"};
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillStyle = menuPale ? vis.menuText : "#f2f5ff";
    ctx.font = "700 " + uiText(0.86, 20) + "px " + FACE;
    ctx.fillText(titles[UI.view] || "菜单", p.x + pad, p.y + headH / 2 + Math.round(L.fs * 0.1));

    // 关闭/返回键：原来只有 1.1×fs（手机上约 20 CSS），看得见但点不准；按 34 CSS 起。
    const xw = Math.max(Math.round(L.fs * 1.1), uiPx(34));
    uiButton(UI.view === "menu" ? "close" : "back",
             p.x + p.w - pad - xw, p.y + headH / 2 - xw / 2, xw, xw,
             UI.view === "menu" ? "×" : "‹", {
               fs: Math.round(xw * 0.62),
               bg: menuPale ? "rgba(16,20,24,.08)" : "rgba(255,255,255,.075)",
               edge: edge, fg: menuPale ? vis.menuText : "#f2f5ff",
             });

    const innerX = p.x + pad;
    const innerW = p.w - pad * 2;
    const top = p.y + headH;

    if (UI.view === "menu") drawMenuList(innerX, top, innerW, p);
    else if (UI.view === "save" || UI.view === "load") drawSlots(innerX, top, innerW, p);
    else if (UI.view === "log") drawLog(innerX, top, innerW, p);
    else drawSettings(innerX, top, innerW, p);

    ctx.restore();
  }

  function act(id) {
    if (id === "wipe") {
      // 第一次点只是"亮起来问一句"，4 秒内再点才真清 —— 手指在手机上很容易点歪
      if (UI.wipeConfirm && performance.now() - UI.wipeConfirm < 4000) {
        storeWipe();
      } else {
        UI.wipeConfirm = performance.now();
      }
      UI.t0 = performance.now();
      return;
    }
    UI.wipeConfirm = 0;
    if (id === "exp") {
      const code = storeExportCode();
      if (!code) { notice("还没有可导出的存档", false); return; }
      const how = storeExportFile(code);
      if (how === "bridge") notice("已导出（在「保存到」选的位置里）", true);
      else if (how === "download") notice("已导出（在浏览器的下载里）", true);
      else notice("导出被拦，换个浏览器试", false);
      return;
    }
    if (id === "imp") { storeImportFile(); return; }
    if (id === "close") { UI.open = false; return; }
    if (id === "back") { UI.view = "menu"; return; }
    if (id === "resume") { UI.open = false; return; }
    if (id === "skip") { toggleSkip(); return; }
    // P102：点一次循环 自动 → 竖屏 → 横屏 → 自动。切完立即按新方向重算布局（fit 内部会 rewrap 正文）
    if (id === "orient") {
      PREF.orient = PREF.orient === "auto" ? "portrait"
        : PREF.orient === "portrait" ? "landscape" : "auto";
      savePrefs();
      fit();
      return;
    }
    if (id === "autoTgl") { toggleAuto(); return; }
    if (id === "toSave") { UI.view = "save"; return; }
    if (id === "toLoad") { UI.view = "load"; return; }
    if (id === "toLog") { UI.view = "log"; UI.logPage = 0; return; }
    if (id === "logOlder") {
      const per = logRows();
      const maxPage = Math.max(0, Math.ceil((state.history || []).length / per) - 1);
      UI.logPage = Math.min(maxPage, (UI.logPage || 0) + 1);
      return;
    }
    if (id === "logNewer") { UI.logPage = Math.max(0, (UI.logPage || 0) - 1); return; }
    if (id === "toSet") { UI.view = "settings"; return; }
    if (id === "exitDemo") {
      // 退出前先存一次：玩家在试玩里改的进度不该因为"退出去"就丢
      autoSave();
      UI.open = false;
      releaseMovie();
      exitDemo();
      return;
    }
    if (id === "toTitle") {
      autoSave();
      UI.open = false;
      state.scene = "title";
      state.titleT0 = 0;      // 回标题也重新播一次入场，不是硬切一张静止图
      releaseMovie();         // 回标题：把背景视频一并放走，标题页底下不再空解
      return;
    }
    if (/^s[0-9]$/.test(id)) {
      const i = Number(id.slice(1));
      if (UI.view === "save") writeSlot(i);
      else loadSlot(i);
      return;
    }
    const parts = String(id).split(":");
    if (parts.length !== 2) return;
    const key = parts[0];
    const i = Number(parts[1]) || 0;
    if (key === "speed") PREF.speed = [0.6, 1, 1.6][i];
    else if (key === "text") { PREF.text = [0.9, 1, 1.15][i]; savePrefs(); fit(); return; }
    else if (key === "vol") {
      PREF.vol = [0, 0.4, 0.7, 1][i];
      bgmVolume = PREF.vol;
      audioOn = PREF.vol > 0;          // 「静音」档等于总静音，右上角喇叭同步显示成静音
      if (bgm) { bgm.volume = Math.max(0, Math.min(1, PREF.vol * bgmVol)); bgm.muted = !audioOn; }
      savePrefs();
    } else if (key === "auto") PREF.auto = [0, 3, 6][i];
    else if (key === "quality") { PREF.quality = [0.62, 0.82, 1][i]; savePrefs(); fit(); return; }
    else if (key === "read") { PREF.read = ["dark", "light"][i]; savePrefs(); return; }
    else if (key === "orient") {
      // P255：作品限定了方向时这一项是死的 —— 点了不生效比"点了变一下又弹回来"诚实
      if (LOCK_ORIENT !== "auto") return;
      PREF.orient = ["auto", "portrait", "landscape"][i];
      savePrefs();
      fit();          // 立刻按新方向重算布局（画布 letterbox 自己居中；fit 内部会 rewrap 正文）
      return;
    }
    // P101：对话框样式只影响下一帧怎么画，不碰布局，存完回设置页即可看到效果
    else if (key === "dlg") PREF.dlg = [0, 1, 2][i];
    savePrefs();
  }

  function onMenuTap(p) {
    for (const r of UI.rects) {
      if (p.x >= r.x && p.x <= r.x + r.w && p.y >= r.y && p.y <= r.y + r.h) {
        act(r.id);
        return;
      }
    }
    const pn = menuPanel();
    const inside = p.x >= pn.x && p.x <= pn.x + pn.w && p.y >= pn.y && p.y <= pn.y + pn.h;
    if (!inside) UI.open = false;
  }

})();

