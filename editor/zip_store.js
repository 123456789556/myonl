/* P328：把工程写成真正的目录树（.zip，存储方式不压缩）。
 *
 * 目的只有一个：手机导出的东西，到了电脑上解压就是
 *   script.gal
 *   project.json
 *   images/…
 * 能直接拿 Git、VS Code、任何文本编辑器改；不是只给 MYONL 认的私有包。
 * 不引第三方库，ZIP 只写 store（method=0），CRC32 自己算。
 */
(function () {
  "use strict";

  var table = null;
  function crc32(bytes) {
    if (!table) {
      table = new Uint32Array(256);
      for (var n = 0; n < 256; n++) {
        var c = n;
        for (var k = 0; k < 8; k++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
        table[n] = c >>> 0;
      }
    }
    var c = 0xFFFFFFFF;
    for (var i = 0; i < bytes.length; i++) c = table[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }

  function u16(v) { var a = new Uint8Array(2); new DataView(a.buffer).setUint16(0, v, true); return a; }
  function u32(v) { var a = new Uint8Array(4); new DataView(a.buffer).setUint32(0, v >>> 0, true); return a; }
  function cat(list) {
    var n = 0; list.forEach(function (a) { n += a.length; });
    var out = new Uint8Array(n), p = 0;
    list.forEach(function (a) { out.set(a, p); p += a.length; });
    return out;
  }
  function utf8(s) { return new TextEncoder().encode(String(s)); }

  function dosTime(d) {
    return ((d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() / 2)) & 0xFFFF;
  }
  function dosDate(d) {
    return (((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate()) & 0xFFFF;
  }

  // entries: [{name, data: Uint8Array, text?: boolean}]
  function pack(entries) {
    var now = new Date(), t = dosTime(now), d = dosDate(now);
    var locals = [], centrals = [], offset = 0;
    entries.forEach(function (e) {
      var name = utf8(e.name);
      var data = e.data instanceof Uint8Array ? e.data : utf8(e.data || "");
      var crc = crc32(data);
      var local = cat([
        u32(0x04034b50), u16(20), u16(0x0800), u16(0), u16(t), u16(d),
        u32(crc), u32(data.length), u32(data.length), u16(name.length), u16(0), name, data
      ]);
      locals.push(local);
      centrals.push(cat([
        u32(0x02014b50), u16(20), u16(20), u16(0x0800), u16(0), u16(t), u16(d),
        u32(crc), u32(data.length), u32(data.length), u16(name.length), u16(0), u16(0),
        u16(0), u16(0), u32(0), u32(offset), name
      ]));
      offset += local.length;
    });
    var cd = cat(centrals);
    var eocd = cat([
      u32(0x06054b50), u16(0), u16(0), u16(entries.length), u16(entries.length),
      u32(cd.length), u32(offset), u16(0)
    ]);
    return new Blob([cat(locals), cd, eocd], { type: "application/zip" });
  }

  function rd16(v, o) { return v.getUint16(o, true); }
  function rd32(v, o) { return v.getUint32(o, true); }

  async function inflateRaw(data) {
    if (typeof DecompressionStream !== "function") {
      throw new Error("这个浏览器不支持解压 deflate，先用电脑解压后再导入文件夹");
    }
    var stream = new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }

  // P329：读 zip。中央目录是唯一可靠的索引，本地头里的尺寸可能被 data descriptor 写成 0。
  // 支持 store(0) 与 deflate(8)；其他压缩方式直接说清楚，不静默乱解。
  async function unpack(input) {
    var bytes = input instanceof Uint8Array ? input : new Uint8Array(input);
    if (bytes.length < 22) throw new Error("这不是一个完整的 zip");
    var dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    var eocd = -1, floor = Math.max(0, bytes.length - 22 - 0xFFFF);
    for (var i = bytes.length - 22; i >= floor; i--) {
      if (rd32(dv, i) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd < 0) throw new Error("zip 结尾没找到目录，可能没下载完整");
    var n = rd16(dv, eocd + 10), cdOff = rd32(dv, eocd + 16);
    var p = cdOff, out = [], dec = new TextDecoder("utf-8");
    for (var k = 0; k < n; k++) {
      if (rd32(dv, p) !== 0x02014b50) throw new Error("zip 目录第 " + (k + 1) + " 项坏了");
      var method = rd16(dv, p + 10), csize = rd32(dv, p + 20);
      var nlen = rd16(dv, p + 28), elen = rd16(dv, p + 30), clen = rd16(dv, p + 32);
      var loff = rd32(dv, p + 42);
      var name = dec.decode(bytes.subarray(p + 46, p + 46 + nlen));
      if (rd32(dv, loff) !== 0x04034b50) throw new Error("zip 文件头坏了：" + name);
      var ln = rd16(dv, loff + 26), le = rd16(dv, loff + 28);
      var start = loff + 30 + ln + le;
      var raw = bytes.subarray(start, start + csize);
      var data;
      if (method === 0) data = raw;
      else if (method === 8) data = await inflateRaw(raw);
      else throw new Error("这个 zip 用了不认识的压缩方式（" + method + "），先解压再导文件夹");
      out.push({ name: name, data: data });
      p += 46 + nlen + elen + clen;
    }
    return out;
  }

  window.MYONLZip = { pack: pack, unpack: unpack, crc32: crc32 };
})();
