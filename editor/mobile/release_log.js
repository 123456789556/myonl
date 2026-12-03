/* 更新日志渲染器：只读 window.MYONL_RELEASE_DATA，不手写版本内容。
   schema 不认识时给可读的兜底，不把空白页当“没有更新”。 */
(function () {
  "use strict";
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c];
    });
  }

  function fallback(text) {
    return '<div class="m-log-lead">' + esc(text) + '</div>';
  }

  function itemHtml(it) {
    if (!it) return "";
    var title = it.title || it.t || "";
    var detail = it.detail || it.d || "";
    if (!title && !detail) return "";
    return "<li>" + (title ? "<b>" + esc(title) + "。</b> " : "") +
      esc(detail) + "</li>";
  }

  window.MYONLReleaseLogHtml = function () {
    var data = window.MYONL_RELEASE_DATA;
    if (!data || data.schema_version !== 1 || !data.releases || !data.releases.length) {
      return fallback("这个包没带可读的更新日志数据；完整记录见项目里的 CHANGELOG.md。");
    }

    var out = '<div class="m-log-lead">按发版倒序。只列下载新版后能感觉到的变化。</div>';
    var rendered = 0;
    for (var i = 0; i < data.releases.length; i++) {
      var n = data.releases[i];
      if (!n || !n.version) continue;
      var sections = n.sections || (n.items ? [{title: "", items: n.items}] : []);
      var count = n.item_count || 0;
      if (!count) {
        for (var s0 = 0; s0 < sections.length; s0++) {
          count += (sections[s0].items || []).length;
        }
      }
      out += '<div class="m-log-card"><div class="m-log-head">' +
        '<span class="m-log-v">v' + esc(n.version) + "</span>" +
        '<span class="m-log-date">' + esc(n.date) + "</span>" +
        (count ? '<span class="m-log-count">' + esc(count) + " 个改动点</span>" : "") +
        (n.current ? '<span class="m-log-cur">当前</span>' : "") +
        "</div>";
      if (n.summary) out += '<div class="m-log-sum">' + esc(n.summary) + "</div>";
      for (var s = 0; s < sections.length; s++) {
        var section = sections[s] || {};
        var items = section.items || [];
        if (!items.length) continue;
        if (section.title && section.title !== "本次改动") {
          out += '<div class="m-log-sec">' + esc(section.title) + "</div>";
        }
        out += '<ul class="m-log-list">';
        for (var j = 0; j < items.length; j++) out += itemHtml(items[j]);
        out += "</ul>";
      }
      out += "</div>";
      rendered++;
    }
    if (!rendered) {
      return fallback("这个包里的更新日志没有可读条目；完整记录见项目里的 CHANGELOG.md。");
    }
    return out + '<div class="m-log-foot">更早的版本留在项目的 CHANGELOG.md；' +
      "安装包只带当前版本线的发版摘要。</div>";
  };
})();
