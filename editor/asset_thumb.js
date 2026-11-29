/* 素材缩略图 —— 只生成「列表里显示用的小图」，绝不替换原图。
 *
 * 为什么分开：原图是作品的一部分，缩了画质就永久没了；
 * 而素材列表一屏要铺十几张，每张都按原尺寸解码，4000×3000 的一张就是 48MB，
 * 打开素材库那一下足够让低端机闪退。
 *
 * 所以存两份：原图（导出用）+ 240 边的缩略图（列表用）。
 * 缩略图丢了也没关系，取不到就退回原图。
 *
 * P338：`inspect` 与缩略图共用同一次解码，顺手把原图尺寸带回来——
 * 导入时能解不开就拒，素材卡也能写「1920×1080」，不用再解第二遍。
 */
(function () {
  "use strict";
  var EDGE = 240;

  function inspect(url, edge) {
    return new Promise(function (res, rej) {
      var img = new Image();
      img.onload = function () {
        var ow = img.naturalWidth || img.width;
        var oh = img.naturalHeight || img.height;
        if (!ow || !oh) { rej(new Error("这张图没有有效尺寸")); return; }
        var w = ow, h = oh;
        var m = Math.max(w, h), e = edge || EDGE;
        if (m > e) { var k = e / m; w = Math.round(w * k); h = Math.round(h * k); }
        var cv = document.createElement("canvas");
        cv.width = w; cv.height = h;
        var cx = cv.getContext("2d");
        // 透明底（png/webp）铺黑：素材卡本来就是深色底，白底会炸出来
        var isPng = /png|webp/i.test(String(url).slice(0, 30));
        if (!isPng) { cx.fillStyle = "#000"; cx.fillRect(0, 0, w, h); }
        if ("imageSmoothingQuality" in cx) cx.imageSmoothingQuality = "high";
        cx.drawImage(img, 0, 0, w, h);
        res({ thumb: isPng ? cv.toDataURL("image/png") : cv.toDataURL("image/jpeg", 0.72),
              width: ow, height: oh });
      };
      img.onerror = function () { rej(new Error("这张图读不出来")); };
      img.src = url;
    });
  }

  function fromDataUrl(url, edge) {
    return inspect(url, edge).then(function (r) { return r.thumb; });
  }

  window.MYONLThumb = { EDGE: EDGE, fromDataUrl: fromDataUrl, inspect: inspect };
})();
