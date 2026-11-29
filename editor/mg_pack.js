/* P327：把「小游戏文件夹」压成一个能塞进 srcdoc 的单 html。
 *
 * WebView 里 iframe 的 srcdoc 没有目录概念：index.html 里写的 ./game.js、./a.png
 * 全是断的。这里做的事很窄 —— 选一个文件夹，读 index.html，把同目录的
 * css / js / 图片 / 字体按相对路径换进 html 文本里；换不进的（远程地址、
 * 模块 import）原样留着，不假装它一定能跑。
 */
(function () {
  "use strict";

  function extOf(p) { var m = /\.([a-z0-9]+)$/i.exec(p || ""); return m ? m[1].toLowerCase() : ""; }
  function isText(p) { return /^(html?|css|js|mjs|json|txt|xml|svg)$/i.test(extOf(p)); }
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
  function attr(tag, name) {
    var m = new RegExp(name + "\\s*=\\s*([\"'])(.*?)\\1", "i").exec(tag);
    return m ? m[2] : "";
  }
  function cssInline(css, assets) {
    return String(css || "").replace(/url\(\s*([\"']?)([^\"')]+)\1\s*\)/gi, function (all, q, u) {
      var k = norm(u);
      return assets[k] ? "url('" + assets[k] + "')" : all;
    });
  }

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
      if (isText(p) && extOf(p) !== "svg") return readText(f).then(function (t) { texts[p] = t; });
      return readUrl(f).then(function (u) { assets[p] = u; });
    });
    return Promise.all(jobs).then(function () {
      var html = texts[htmlPath] || "";
      if (!/<html[\s>]/i.test(html)) throw new Error("index.html 里没有 html 结构");

      // 先内联 css（css 里的图片也要一起换）
      html = html.replace(/<link\b[^>]*>/gi, function (tag) {
        if (!/rel\s*=\s*["']?stylesheet/i.test(tag)) return tag;
        var h = attr(tag, "href");
        var k = norm(h);
        if (!h || !texts[k]) return tag;
        return "<style>\n" + cssInline(texts[k], assets) + "\n</style>";
      });

      // 再内联 script
      html = html.replace(/<script\b[^>]*\bsrc\s*=\s*["'][^"']+["'][^>]*>\s*<\/script>/gi, function (tag) {
        var s = attr(tag, "src");
        var k = norm(s);
        if (!s || !texts[k]) return tag;
        var rest = tag.replace(/\s+src\s*=\s*["'][^"']+["']/i, "").replace(/<\/script>\s*$/i, "");
        return rest + "\n" + texts[k].replace(/<\/script/gi, "<\\/script") + "\n</script>";
      });

      // 图片 / 音频 / 视频 / 字体：只换 src/poster，srcset 仍原样
      html = html.replace(/(src|poster)\s*=\s*["']([^"']+)["']/gi, function (all, name, u) {
        if (/^(https?:|data:|blob:|#)/i.test(u)) return all;
        var k = norm(u);
        return assets[k] ? name + '="' + assets[k] + '"' : all;
      });

      // 行内 style 里的 url() 也换
      html = html.replace(/style\s*=\s*["']([^"']*)["']/gi, function (all, s) {
        return 'style="' + cssInline(s, assets).replace(/"/g, "&quot;") + '"';
      });
      return html;
    });
  }

  window.MYONLMG = { inline: inline };
})();
