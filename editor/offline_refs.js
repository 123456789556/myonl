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

  window.MYONLRefs = { refsOf: refsOf, countRefs: countRefs, countIns: countIns, coverOf: coverOf,
    missing: missing, coverIn: coverIn, attachPrep: attachPrep };
})();
