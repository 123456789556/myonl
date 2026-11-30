/* P307：离线层的「这个剧本引用了什么」口径。
 *
 * 为什么单独一个文件：作品卡素材数、封面选图、导出前缺口提示三处都要这套规则；
 * 而 gal_offline.js 已经顶着 1859 行预算，不能再往它身上堆。
 * 规则与 engine/asset_refs.py 对齐：只认行首 @，台词（@ 空格）与 @label/@set 不算素材。
 */
(function () {
  var REF_RES = [
    [/^@(?:bg|cg|fg)\s+(\S+)/, "img"],
    [/^@(?:music|sfx|voice)\s+(\S+)/, "img"],
    [/^@video\s+(\S+)/, "img"],
    [/^@show\s+(\S+)\s+(\S+)/, "show"]
  ];

  // 引用到的素材名（去重、去扩展名、跳过「无/none」）
  function refsOf(text) {
    var out = [], seen = {};
    String(text || "").split("\n").forEach(function (line) {
      var s = line.trim();
      if (s.charAt(0) !== "@" || s.charAt(1) === " ") return;
      for (var i = 0; i < REF_RES.length; i++) {
        var m = s.match(REF_RES[i][0]);
        if (!m) continue;
        var n = REF_RES[i][1] === "show" ? m[1] + "_" + m[2] : m[1].split("#")[0].trim();
        n = n.replace(/\.(png|jpg|jpeg|webp|gif|ogg|mp3|wav|mp4|webm|mov)$/i, "");
        if (n && n !== "无" && n !== "none" && !seen[n]) { seen[n] = true; out.push(n); }
        break;
      }
    });
    return out;
  }

  function countRefs(text) { return refsOf(text).length; }

  // 指令数（与电脑端 _home 同口径：@ 开头的行，不含 @label）
  function countIns(text) { return String(text || "").split("\n").filter(function (l) { var t = l.trim(); return t.charAt(0) === "@" && !/^@label(?:\s|$)/.test(t); }).length; }
  // 页面底部写“N 指令”时只认源码里所有 @ 行（含 @label）：这是作者能数出来的行数，
  // 不是解析器执行后的 op 数。示范案例 30 行 @，parse_text 只有 29 个 op（@if 里的台词沉进 body）。
  function countDirectives(text) { return String(text || "").split("\n").filter(function (l) { return l.trim().charAt(0) === "@"; }).length; }

  // 台词正文：与 engine/parser.py 的 say 口径对齐。
  // 返回 {who, text, next, nvl}；不是台词返回 null。
  // 为什么单独抽出来：首页「N 句」、场景页头「N 字」、预览「第 N 句」以前各算一套，
  // 结果同一份剧本能同时显示 25 句 / 10 字 / 30 行，用户没法判断哪个是真的。
  function sayOfLine(line) {
    var t = String(line == null ? "" : line).trim();
    if (!t || t.charAt(0) === "#") return null;
    if (t === "@") return { who: "", text: "", next: true, nvl: false };
    if (t.indexOf("@[[") === 0) {
      var c2 = t.indexOf("]]", 3);
      if (c2 > 3) {
        var inner = t.slice(3, c2).trim(), rest2 = t.slice(c2 + 2).trim();
        return rest2 ? { who: inner, text: rest2, nvl: true }
                     : { who: "", text: inner, nvl: true };
      }
      return null;
    }
    if (t.indexOf("@[") === 0) {
      var depth = 0, close = -1;
      for (var k = 2; k < t.length; k++) {
        var ch = t.charAt(k);
        if (ch === "[") depth += 1;
        else if (ch === "]") { if (depth === 0) { close = k; break; } depth -= 1; }
      }
      if (close > 2) {
        var who = t.slice(2, close).trim(), rest = t.slice(close + 1).trim();
        if (who) return rest ? { who: who, text: rest, nvl: false }
                             : { who: who, text: "", next: true, nvl: false };
      }
      return null;
    }
    if (t.charAt(0) !== "@" || !/^@\s/.test(t)) return null;
    var body = t.slice(1).trim();
    if (!body) return null;
    var sp = body.indexOf(" ");
    // `@ 旁白文本` 是最常见的旁白；`@ 角色 文本` 也能演。
    // 这里不查角色库：句数按「一行一屏」算，字数把第一个词当角色名会让
    // `@ 晚风把...` 少算两个字，所以统一把 body 当正文；`@ 角色 文本` 的
    // 角色名会多算两个字，属于可接受误差，绝不再出现整句被漏掉。
    return { who: sp > 0 ? body.slice(0, sp) : "", text: body, nvl: false };
  }

  function saysOf(text) {
    var lines = String(text || "").replace(/^\uFEFF/, "").split("\n");
    var out = [];
    for (var i = 0; i < lines.length; i++) {
      var s = sayOfLine(lines[i]);
      if (!s) continue;
      if (s.next) {
        var nx = String(lines[i + 1] == null ? "" : lines[i + 1]).trim();
        if (!nx || nx.charAt(0) === "@" || nx.charAt(0) === "#") continue;
        s.text = nx; i += 1;
      }
      if (s.text) out.push({ who: s.who, text: s.text, nvl: s.nvl, line: i + 1 });
    }
    return out;
  }

  // 首页作品卡只写「N 句」；这里只数真台词，不数指令。
  function countSays(text) { return saysOf(text).length; }

  // 正文总字数：台词正文 + 选项文字；指令、注释、@label 不算。
  // 台词格式是 `@[角色] 文本`，旧实现一看到行首 @ 就 return，把全部台词漏光。
  function countChars(text) {
    var lines = String(text || "").replace(/^\uFEFF/, "").split("\n");
    var n = 0;
    for (var i = 0; i < lines.length; i++) {
      var t = String(lines[i] == null ? "" : lines[i]).trim();
      if (!t || t.charAt(0) === "#") continue;
      if (/^>/.test(t)) {
        var choice = t.replace(/->\s*\S+\s*$/, "").replace(/^\s*>\s*/, "").trim();
        n += choice.replace(/\s/g, "").length;
        continue;
      }
      var s = sayOfLine(t);
      if (!s) continue;
      if (s.next) {
        var nx = String(lines[i + 1] == null ? "" : lines[i + 1]).trim();
        if (!nx || nx.charAt(0) === "@" || nx.charAt(0) === "#") continue;
        s.text = nx; i += 1;
      }
      n += s.text.replace(/\s/g, "").length;
    }
    return n;
  }

  // 封面：这个剧本第一张被引用的图（不是全设备素材库第一张）
  function coverOf(text) {
    var lines = String(text || "").split("\n");
    for (var i = 0; i < lines.length; i++) {
      var s = lines[i].trim();
      var m = s.match(/^@(?:bg|cg|fg)\s+(\S+)/);
      if (m) return m[1];
      m = s.match(/^@show\s+(\S+)\s+(\S+)/);
      if (m) return m[1] + "_" + m[2];
    }
    return "";
  }

  // 库里没有的引用；have 是素材键数组。动画序列按「名前缀_」算命中。
  function missing(text, have) {
    return refsOf(text).filter(function (name) {
      return !have.some(function (k) { return k === name || k.indexOf(name + "_") === 0; });
    });
  }

  // 某个作品库里的封面素材名（首页卡片拿 folder 来要封面）
  function coverIn(lib, folder) {
    var ps = (lib && lib.projects) || [];
    for (var i = 0; i < ps.length; i++) {
      if (ps[i].name === folder) return ps[i].cover || coverOf(ps[i].text);
    }
    return "";
  }

  // 导出页「准备够不够」那行：只挂到导出条，不复制体积那次读库（共用同一个 promise）
  function attachPrep(bar, light, splitP, getText) {
    var el = document.createElement("div");
    el.style.cssText = "font-size:12px;line-height:1.6;margin:0 0 4px;display:none;color:" +
      (light ? "#8a5a00" : "#e0b155");
    bar.appendChild(el);
    splitP.then(function (sp) {
      var have = Object.keys(Object.assign({}, sp.assets || {}, sp.audio || {}));
      var miss = missing(getText(), have);
      if (!miss.length) return;
      el.textContent = "还缺 " + miss.length + " 个素材：" + miss.slice(0, 3).join("、") +
        (miss.length > 3 ? " 等" : "") + "。导出后这几处会是空的";
      el.style.display = "";
    }).catch(function () {});
  }

  window.MYONLRefs = { refsOf: refsOf, countRefs: countRefs, countIns: countIns, countDirectives: countDirectives,
    saysOf: saysOf, countSays: countSays, countChars: countChars,
    coverOf: coverOf, missing: missing, coverIn: coverIn, attachPrep: attachPrep };
})();
