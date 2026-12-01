/* 外观预览的台词来源：读当前作品根剧本的第一屏，不再画假灰条。 */
(function () {
  "use strict";
  const FALLBACK = {speaker: "旁白", text: "台词会显示在这里。", opts: [], bg: ""};
  let cur = null, tried = false;

  function parse(raw) {
    const rows = String(raw || "").split(/\r?\n/);
    let last = null, at = -1, bg = "";
    for (let i = 0; i < rows.length; i++) {
      const b = rows[i].trim().match(/^@bg\s+(\S+)/);
      if (b) bg = b[1];
      const m = rows[i].match(/^@\[([^\]]*)\]\s*(.+)$/);
      if (m) last = {speaker: m[1].trim() || "旁白", text: m[2].trim()};
      if (/^@choice\s*:/.test(rows[i].trim())) { at = i; break; }
    }
    if (!last) return null;
    const opts = [];
    if (at >= 0) {
      for (let i = at + 1; i < rows.length && opts.length < 2; i++) {
        const m = rows[i].trim().match(/^>\s*(.+?)(?:\s*(?:->|→)\s*.+)?$/);
        if (m) opts.push(m[1].trim());
      }
    }
    return {speaker: last.speaker, text: last.text, opts: opts, bg: bg};
  }

  function load() {
    if (tried) return Promise.resolve();
    tried = true;
    return fetch("/api/script", {cache: "no-store"}).then(function (r) { return r.json(); }).then(function (r) {
      const c = parse(r && r.text);
      if (c) cur = c;
    }).catch(function () {});
  }

  function cut(g, text, w) {
    let s = String(text || "");
    if (g.measureText(s).width <= w) return s;
    while (s.length && g.measureText(s + "…").width > w) s = s.slice(0, -1);
    return s + "…";
  }
  window.UIDCopy = {load: load, get: function () { return cur || FALLBACK; }, parse: parse, cut: cut};
})();
