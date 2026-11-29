/* 手机端「网页版 ZIP」：HTML 只带剧本与播放器，图片/音频/视频放 assets/。
 *
 * 有安卓流式桥时直接边算边写临时文件，ZIP 本体不再在 JS 里堆成一整块；
 * 浏览器（没有桥）退回 MYONLZip.pack 的整包 Blob。
 */
(function () {
  "use strict";

  function textBytes(s) { return new TextEncoder().encode(String(s)); }

  function dataBytes(u) {
    var s = String(u || ""), comma = s.indexOf("base64,");
    if (comma < 0) return new Uint8Array(0);
    var bin = atob(s.slice(comma + 7));
    var out = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  function u16(n) { return [n & 255, (n >>> 8) & 255]; }
  function u32(n) { return [n & 255, (n >>> 8) & 255, (n >>> 16) & 255, (n >>> 24) & 255]; }
  function cat(parts) {
    var len = 0, i, out, at = 0;
    for (i = 0; i < parts.length; i++) len += parts[i].length || 1;
    out = new Uint8Array(len);
    for (i = 0; i < parts.length; i++) {
      if (typeof parts[i] === "number") out[at++] = parts[i];
      else { out.set(parts[i], at); at += parts[i].length; }
    }
    return out;
  }
  function nameBytes(n) { return new TextEncoder().encode(String(n)); }

  function local(name, crc, size) {
    return cat([u32(0x04034b50), u16(20), u16(0x0800), u16(0), u16(0), u16(0x21),
      u32(crc), u32(size), u32(size), u16(name.length), u16(0), name]);
  }
  function central(name, crc, size, off) {
    return cat([u32(0x02014b50), u16(20), u16(20), u16(0x0800), u16(0), u16(0), u16(0x21),
      u32(crc), u32(size), u32(size), u16(name.length), u16(0), u16(0), u16(0), u16(0),
      u32(0), u32(off), name]);
  }
  function end(count, cdSize, cdOff) {
    return cat([u32(0x06054b50), u16(0), u16(0), u16(count), u16(count),
      u32(cdSize), u32(cdOff), u16(0)]);
  }

  function fileName() {
    try {
      var lib = window.__myonlLib.read() || {}, list = lib.projects || [], cur = null;
      for (var i = 0; i < list.length; i++) if (list[i].name === lib.current) cur = list[i];
      cur = cur || list[0];
      if (cur && cur.name) return String(cur.name).replace(/[\\/:*?"<>|]/g, "_") + "-网页版.zip";
    } catch (e) {}
    return "MYONL-网页版.zip";
  }

  function collect() {
    if (!window.__myonlBuildPackHtml || !window.MYONLPack) {
      return Promise.reject(new Error("打包器没加载，刷新一下"));
    }
    return window.__myonlBuildPackHtml({ noHtml: true }).then(function (r) {
      var ext = window.MYONLPack.externalize(r.pack, "assets/");
      r.pack = null;
      var html = window.MYONLPack.renderSingle(ext.pack, r.playerSrc || []);
      return { html: html, files: ext.files, images: r.images, audio: r.audio, movies: r.movies };
    });
  }

  function entriesOf(c) {
    var entries = [{ name: "index.html", data: textBytes(c.html) }];
    Object.keys(c.files).forEach(function (rel) {
      entries.push({ name: rel, uri: c.files[rel] });
    });
    entries.push({ name: "README.txt", data: textBytes(
      "MYONL 网页版（素材外置）\n\n解压后双击 index.html 用浏览器打开。\n" +
      "素材都在 assets/ 里；整个文件夹一起发，不要只发 index.html。\n") });
    return entries;
  }

  function streamZip(c, name) {
    var ss = window.MYONLStreamSave;
    if (!ss || typeof ss.open !== "function") return false;
    if (!ss.open(name, "application/zip")) { try { ss.abort(); } catch (e) {} return false; }
    var offset = 0, centralDir = [], entries = entriesOf(c), i;
    try {
      for (i = 0; i < entries.length; i++) {
        var e = entries[i], data = e.data || dataBytes(e.uri);
        var crc = window.MYONLZip.crc32(data), n = nameBytes(e.name);
        var head = local(n, crc, data.length);
        if (!ss.write(head) || !ss.write(data)) throw new Error("write");
        centralDir.push(central(n, crc, data.length, offset));
        offset += head.length + data.length;
      }
      var cd = cat(centralDir);
      if (!ss.write(cd) || !ss.write(end(entries.length, cd.length, offset))) throw new Error("write");
      if (!ss.close()) throw new Error("close");
      return true;
    } catch (e2) {
      try { ss.abort(); } catch (e3) {}
      return false;
    }
  }

  function blobFrom(c) {
    var entries = entriesOf(c).map(function (e) {
      return { name: e.name, data: e.data || dataBytes(e.uri) };
    });
    return window.MYONLZip.pack(entries).arrayBuffer().then(function (buf) {
      return { bytes: new Uint8Array(buf), files: entries.length,
               images: c.images, audio: c.audio, movies: c.movies };
    });
  }

  function build() { return collect().then(blobFrom); }

  function exportZip() {
    var name = fileName();
    if (window.toast) window.toast("正在把素材外置包打成 ZIP…");
    collect().then(function (c) {
      if (window.MYONLStreamSave && streamZip(c, name)) {
        if (window.toast) window.toast("ZIP 已写好，选保存位置：" + name);
        return;
      }
      return blobFrom(c).then(function (r) {
        window.__myonlDownloadBinary(r.bytes, name, "application/zip");
        if (window.toast) window.toast("网页版 ZIP 好了：" + (r.bytes.length / 1048576).toFixed(2)
          + " MB，" + r.files + " 个文件；解压后双击 index.html");
      });
    }).catch(function (e) {
      if (window.toast) window.toast("打 ZIP 失败：" + ((e && e.message) || e), true);
    });
  }

  window.MYONLWebZip = { build: build, export: exportZip, streamZip: streamZip };
})();
