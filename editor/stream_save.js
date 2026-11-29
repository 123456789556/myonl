/* 安卓流式保存：把 Uint8Array 分片送进 __MYONLSave，Java 直接写临时文件。
 *
 * 解决 WebView JS 桥一次只能过一份 base64 的问题：成品再大，峰值也只跟
 * 4 MB 单分片有关。没有 begin/append/finish 的旧壳返回 false，调用方退回旧路。
 */
(function () {
  "use strict";

  var CHUNK = 4 * 1024 * 1024, STEP = 4096;

  function hasBridge() {
    var b = window.__MYONLSave;
    return b && typeof b.begin === "function" && typeof b.append === "function"
      && typeof b.finish === "function" ? b : null;
  }

  function open(filename, mime) {
    var bridge = hasBridge();
    return bridge && bridge.begin(filename, mime) === "ok";
  }

  function write(bytes) {
    var bridge = hasBridge();
    if (!bridge) return false;
    try {
      for (var i = 0; i < bytes.length; i += CHUNK) {
        var end = Math.min(i + CHUNK, bytes.length), bin = "";
        for (var p = i; p < end; p += STEP) {
          bin += String.fromCharCode.apply(null, bytes.subarray(p, Math.min(p + STEP, end)));
        }
        if (bridge.append(btoa(bin)) !== "ok") return false;
      }
      return true;
    } catch (e) { return false; }
  }

  function close() {
    var bridge = hasBridge();
    return !!(bridge && bridge.finish() === "ok");
  }

  function abort() {
    var bridge = hasBridge();
    try { if (bridge && typeof bridge.abort === "function") bridge.abort(); } catch (e) {}
  }

  function saveBytes(bytes, filename, mime) {
    if (!open(filename, mime)) return false;
    if (!write(bytes)) { abort(); return false; }
    if (!close()) { abort(); return false; }
    return true;
  }

  window.MYONLStreamSave = { saveBytes: saveBytes, open: open, write: write,
                             close: close, abort: abort, available: !!hasBridge() };
})();

