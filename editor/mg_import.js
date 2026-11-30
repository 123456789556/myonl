/* 手机端小游戏导入面板：本地 HTML、整个文件夹、外链三条路都在这里。
 * 之前只藏在一个「留空才选文件」的提示后面，很多人以为手机不能导本地 html。
 */
(function () {
  "use strict";

  var SINGLE_MAX = 256 * 1024, TOTAL_MAX = 2 * 1024 * 1024;

  function toast(msg, bad) { if (window.toast) window.toast(msg, bad); }

  function post(data) {
    return fetch("/api/minigames", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data)
    }).then(function (r) { return r.json(); })
      .catch(function () { return { ok: false, message: "小游戏接口没响应，刷新后再试" }; });
  }

  function saveMg(D, stem, html, tip, max) {
    var size = new Blob([html]).size;
    if (size > (max || TOTAL_MAX)) {
      toast("小游戏内联后 " + (size / 1024).toFixed(0) + " KB，超过上限；先精简或改外链", true);
      return;
    }
    D.prompt({ title: "小游戏名字", msg: "剧本里写 @minigame 后面那个名字。",
      placeholder: stem, value: stem, maxlength: 20, ok: "保存" }).then(function (name) {
      name = String(name || "").trim();
      if (!name) return;
      return post({
        action: "add", name: name,
        entry: "minigames/" + name.replace(/[^\w\u4e00-\u9fa5-]/g, "_") + ".html",
        html: html
      }).then(function (r) {
        var msg = r && r.ok ? "已登记「" + name + "」，" + tip : ((r && r.message) || "没存上");
        if (r && r.ok && r.warning) msg += "；" + r.warning;
        toast(msg, !(r && r.ok));
      });
    });
  }

  function pickFile(D) {
    var inp = document.createElement("input");
    inp.type = "file"; inp.accept = ".html,.htm,text/html"; inp.multiple = false;
    inp.style.display = "none";
    document.body.appendChild(inp);
    inp.addEventListener("change", function () {
      var f = (inp.files || [])[0];
      inp.remove();
      if (!f) return;
      if (f.size > SINGLE_MAX) { toast("单个小游戏 HTML 超过 256 KB，成品不内联；先拆小或改外链", true); return; }
      var rd = new FileReader();
      rd.onload = function () {
        var text = String(rd.result || "");
        if (!/<html[\s>]/i.test(text)) { toast("这不是一个 html 文件", true); return; }
        saveMg(D, String(f.name || "小游戏").replace(/\.html?$/i, "").slice(0, 20) || "小游戏",
          text, "html 已内联", SINGLE_MAX);
      };
      rd.onerror = function () { toast("这个文件读不出来", true); };
      rd.readAsText(f);
    });
    inp.click();
  }

  function pickDir(D) {
    var inp = document.createElement("input");
    inp.type = "file"; inp.multiple = true;
    inp.setAttribute("webkitdirectory", ""); inp.setAttribute("directory", "");
    inp.style.display = "none";
    document.body.appendChild(inp);
    inp.addEventListener("change", function () {
      var fl = Array.prototype.slice.call(inp.files || []);
      inp.remove();
      if (!fl.length) return;
      var total = fl.reduce(function (n, f) { return n + (f.size || 0); }, 0);
      if (total > TOTAL_MAX) { toast("小游戏文件夹合计超过 2 MB，成品不内联；先精简或改外链", true); return; }
      if (!window.MYONLMG) { toast("内联模块没加载，刷新一下页面", true); return; }
      window.MYONLMG.inline(fl).then(function (html) {
        var tip = fl.length + " 个文件已内联";
        var warns = window.MYONLMG.lastWarnings || [];
        if (warns.length) tip += "；" + warns.length + " 处没内联（" + warns[0] + "）";
        saveMg(D, "小游戏", html, tip, TOTAL_MAX);
      }).catch(function (e) { toast("文件夹没内联成：" + (e.message || e), true); });
    });
    inp.click();
  }

  function openFlow(D) {
    D.prompt({
      title: "小游戏从哪来",
      msg: "外链直接填 URL；本地 HTML / 整个文件夹留空，点「下一步」再选。",
      placeholder: "https://…（可留空）", value: "", ok: "下一步"
    }).then(function (v) {
      var entry = String(v || "").trim();
      if (entry) {
        return D.prompt({ title: "小游戏名字", msg: "剧本里写 @minigame 后面那个名字。",
          placeholder: "密码锁", value: "小游戏", maxlength: 20, ok: "保存" })
          .then(function (name) {
            name = String(name || "").trim();
            if (!name) return;
            return post({ action: "add", name: name, entry: entry }).then(function (r) {
              var msg = r && r.ok ? "已登记「" + name + "」" : ((r && r.message) || "没存上");
              if (r && r.ok && r.warning) msg += "；" + r.warning;
              toast(msg, !(r && r.ok));
            });
          });
      }
      if (/Android/i.test(navigator.userAgent || "") && !window.__MYONL_CAN_PICK) {
        toast("这个安装包还选不了文件，先用外链", true);
        return;
      }
      return D.confirm({
        title: "本地小游戏怎么放",
        msg: "选文件夹：index.html 和 js/css/图片一起内联；选单个文件：只导入一个 html。",
        ok: "选文件夹", cancel: "选单个 html"
      }).then(function (dir) { if (dir) pickDir(D); else pickFile(D); });
    });
  }

  function open(mode) {
    var D = window.MYONLDialog;
    if (!D || !D.prompt) { toast("面板没加载，刷新一下页面", true); return; }
    if (mode === "file" || mode === "dir") {
      if (/Android/i.test(navigator.userAgent || "") && !window.__MYONL_CAN_PICK) {
        toast("这个安装包还选不了文件，先用外链", true); return;
      }
      return mode === "file" ? pickFile(D) : pickDir(D);
    }
    return openFlow(D);
  }

  window.MYONLMGMENU = { open: open, pickFile: pickFile, pickDir: pickDir };
})();
