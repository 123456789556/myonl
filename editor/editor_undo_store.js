/* P362：撤销栈落盘。
 *
 * 撤销/重做原先只在内存里，关掉页面就没了。这里只做一件事：把最近 20 个
 * 快照按「工程根 + 当前文件」写进 localStorage，重开编辑器后能接着撤销。
 *
 * 不存 500 个：整份剧本可能几百 KB，500 帧会把配额打满。20 帧够覆盖
 * 「改错一句话 → 关页 → 重开 → 撤销」。写盘失败（隐私模式/配额满）就
 * 静默放弃，绝不让编辑器因为存档失败而崩。
 */
(() => {
  "use strict";

  window.MyonlUndoStore = function (getRoot, getPath) {
    const LIMIT = 20;
    const MAX_BYTES = 600000;
    let timer = 0;

    function key() {
      try {
        return "myonl:undo:v1:" + encodeURIComponent(getRoot() || "") +
          ":" + encodeURIComponent(getPath() || "");
      } catch (e) {
        return "";
      }
    }

    function load() {
      try {
        const k = key();
        if (!k) return null;
        const raw = localStorage.getItem(k);
        if (!raw) return null;
        const data = JSON.parse(raw);
        if (!data || !Array.isArray(data.stack) || !data.stack.length) return null;
        const stack = data.stack.filter((s) =>
          s && typeof s.v === "string" && Number.isFinite(s.s) && Number.isFinite(s.e)
        );
        if (!stack.length) return null;
        const idx = Math.max(0, Math.min(Number(data.idx) || 0, stack.length - 1));
        return { stack, idx };
      } catch (e) {
        return null;
      }
    }

    function flushNow(stack, idx) {
      try {
        if (!stack || stack.length < 2) return;
        const k = key();
        if (!k) return;
        const out = stack.slice(-LIMIT);
        let i = (Number(idx) || 0) - (stack.length - out.length);
        i = Math.max(0, Math.min(i, out.length - 1));
        const raw = JSON.stringify({ stack: out, idx: i });
        const bytes = typeof Blob !== "undefined" ? new Blob([raw]).size : raw.length;
        if (bytes > MAX_BYTES) return;
        localStorage.setItem(k, raw);
      } catch (e) {
        /* 配额满 / 隐私模式：撤销继续留在内存，不弹错 */
      }
    }

    function save(stack, idx) {
      clearTimeout(timer);
      timer = setTimeout(() => flushNow(stack, idx), 200);
    }

    return { load, save, flushNow };
  };
})();
