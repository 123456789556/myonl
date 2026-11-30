/* P327：把「小游戏文件夹」压成一个能塞进 srcdoc 的单 html。
 *
 * WebView 里 iframe 的 srcdoc 没有目录概念：index.html 里写的 ./game.js、./a.png
 * 全是断的。这里做的事很窄 —— 选一个文件夹，读 index.html，把同目录的
 * css / js / 图片 / 字体按相对路径换进 html 文本里；换不进的（远程地址、
 * 模块 import）原样留着，并记一条 warning，不假装它一定能跑。
 *
 * P360：补两条真实缺口 ——
 *   1. CSS @import 递归展开（以前只内联入口 css，子 css 仍是断链）；
 *   2. CSS url() 按 css 文件自己的目录解析，不再一律按根目录。
 *
 * srcset 里的候选地址不能换成 data URI：data URI 自带逗号，会被 srcset 语法当候选分隔符。
 * 这里一律去掉 srcset 并记 warning，图片改走 src（src 仍会内联），高清屏用同一张图。
 */
(function () {
  "use strict";

  function extOf(p) { var m = /\.([a-z0-9]+)$/i.exec(p || ""); return m ? m[1].toLowerCase() : ""; }
  function isText(p) { return /^(html?|css|js|mjs|json|txt|xml)$/i.test(extOf(p)); }
  function stripRoot(list) {
    var first = String(list[0].webkitRelativePath || list[0].name || "").split("/");
    if (first.length < 2) return function (f) { return f.name; };
    var root = first[0];
    var all = list.every(function (f) { return String(f.webkitRelativePath || "").indexOf(root + "/") === 0; });
    return function (f) {
      var p = String(f.webkitRelativePath || f.name);
      return all ? p.slice(root.length + 1) : p;
    };
  }
  function readText(f) {
    return new Promise(function (ok, bad) {
      var r = new FileReader();
      r.onload = function () { ok(String(r.result || "")); };
      r.onerror = function () { bad(new Error("读不出 " + f.name)); };
      r.readAsText(f);
    });
  }
  function readUrl(f) {
    return new Promise(function (ok, bad) {
      var r = new FileReader();
      r.onload = function () { ok(String(r.result || "")); };
      r.onerror = function () { bad(new Error("读不出 " + f.name)); };
      r.readAsDataURL(f);
    });
  }
  function norm(p) {
    var s = String(p || "").replace(/\\/g, "/").split(/[?#]/)[0].replace(/^\.?\//, "");
    try { s = decodeURIComponent(s); } catch (e) { /* 原样 */ }
    var out = [];
    s.split("/").forEach(function (x) {
      if (!x || x === ".") return;
      if (x === "..") out.pop(); else out.push(x);
    });
    return out.join("/");
  }
  function dirOf(p) {
    var s = String(p || "").replace(/\\/g, "/");
    var i = s.lastIndexOf("/");
    return i < 0 ? "" : s.slice(0, i);
  }
  // 相对路径按「当前文件所在目录」解析；远程 / data / blob 原样返回 null。
  function resolve(base, p) {
    var s = String(p || "").trim();
    if (/^(https?:|data:|blob:|\/\/|#)/i.test(s)) return null;
    if (/^\//.test(s)) return norm(s);
    return norm((base ? base + "/" : "") + s);
  }
  function attr(tag, name) {
    var m = new RegExp(name + "\\s*=\\s*([\"'])(.*?)\\1", "i").exec(tag);
    return m ? m[2] : "";
  }

  // CSS 里的 @import 递归展开；url() 按该 css 自身目录解析。
  // texts: 相对路径 → css 文本；seen: 防循环。
  function cssInline(css, assets, base, texts, seen) {
    seen = seen || {};
    var out = String(css || "").replace(
      /@import\s+(?:url\(\s*)?["']([^"']+)["'](?:\s*\))?\s*([^;]*);/gi,
      function (all, u, media) {
        var k = resolve(base, u);
        if (!k || seen[k] || !texts || !texts[k]) return all;
        seen[k] = true;
        var inner = cssInline(texts[k], assets, dirOf(k), texts, seen);
        var m = String(media || "").trim();
        return m ? "@media " + m + " {\n" + inner + "\n}" : inner;
      }
    );
    return out.replace(/url\(\s*([\"']?)([^\"')]+)\1\s*\)/gi, function (all, q, u) {
      var k = resolve(base, u);
      return k && assets[k] ? "url('" + assets[k] + "')" : all;
    });
  }

  // srcset 不碰：换成 data URI 后逗号会拆坏候选列表；图片走 src 兜底。

  // files: FileList/Array（来自 <input webkitdirectory>）
  // 返回 Promise<string>：一份不依赖同目录文件的 html
  function inline(list) {
    list = Array.prototype.slice.call(list || []);
    if (!list.length) return Promise.reject(new Error("文件夹是空的"));
    var rel = stripRoot(list);
    var paths = {};
    list.forEach(function (f) { paths[rel(f)] = f; });
    var htmlPath = null;
    ["index.html", "index.htm", "main.html"].forEach(function (n) {
      if (!htmlPath && paths[n]) htmlPath = n;
    });
    if (!htmlPath) {
      Object.keys(paths).some(function (k) {
        if (!/\.html?$/i.test(k)) return false;
        htmlPath = k; return true;
      });
    }
    if (!htmlPath) return Promise.reject(new Error("文件夹里没找到 index.html"));
    var texts = {}, assets = {};
    var jobs = list.map(function (f) {
      var p = rel(f);
      if (isText(p)) return readText(f).then(function (t) { texts[p] = t; });
      return readUrl(f).then(function (u) { assets[p] = u; });
    });
    return Promise.all(jobs).then(function () {
      var html = texts[htmlPath] || "";
      if (!/<html[\s>]/i.test(html)) throw new Error("index.html 里没有 html 结构");
      var base = dirOf(htmlPath);
      var warnings = [];

      // 先内联 css（@import 递归，css 里的图片按 css 目录换）
      html = html.replace(/<link\b[^>]*>/gi, function (tag) {
        if (!/rel\s*=\s*["']?stylesheet/i.test(tag)) return tag;
        var h = attr(tag, "href");
        var k = resolve(base, h);
        if (!h || !k || !texts[k]) {
          if (h && k === null) warnings.push("样式表仍是远程地址：" + h);
          return tag;
        }
        var seen = {}; seen[k] = true;
        return "<style>\n" + cssInline(texts[k], assets, dirOf(k), texts, seen) + "\n</style>";
      });

      // 再内联 script；type=module 的相对 import 在 srcdoc 里仍会断，记 warning。
      html = html.replace(/<script\b[^>]*\bsrc\s*=\s*["'][^"']+["'][^>]*>\s*<\/script>/gi, function (tag) {
        var s = attr(tag, "src");
        var k = resolve(base, s);
        if (!s || !k || !texts[k]) return tag;
        var rest = tag.replace(/\s+src\s*=\s*["'][^"']+["']/i, "").replace(/<\/script>\s*$/i, "");
        if (/\btype\s*=\s*["']module["']/i.test(rest)) warnings.push("模块脚本仍是相对路径：" + s);
        return rest + "\n" + texts[k].replace(/<\/script/gi, "<\\/script") + "\n</script>";
      });

      // 图片 / 音频 / 视频 / 字体：src、poster 换；srcset 去掉，避免浏览器选到没内联的候选。
      html = html.replace(/\s+srcset\s*=\s*["'][^"']*["']/gi, function () {
        if (warnings.indexOf("srcset 已去掉，改走 src") < 0) warnings.push("srcset 已去掉，改走 src");
        return "";
      });
      html = html.replace(/(src|poster)\s*=\s*["']([^"']+)["']/gi, function (all, name, u) {
        if (/^(https?:|data:|blob:|#)/i.test(u)) return all;
        var k = resolve(base, u);
        return k && assets[k] ? name + '="' + assets[k] + '"' : all;
      });

      // 行内 style 里的 url() 也换
      html = html.replace(/style\s*=\s*["']([^"']*)["']/gi, function (all, s) {
        return 'style="' + cssInline(s, assets, base, texts, {}).replace(/"/g, "&quot;") + '"';
      });
      window.MYONLMG.lastWarnings = warnings;
      return html;
    });
  }

  window.MYONLMG = {
    inline: inline,
    lastWarnings: [],
    _test: { norm: norm, dirOf: dirOf, resolve: resolve, cssInline: cssInline },
  };
})();
