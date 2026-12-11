/* 台词的三种写法与"旁白"判定 —— 从 editor_scene.js 拆出来的（P484）。
 *
 * 为什么单独一个文件：editor_scene.js 已顶到 1157 行预算，加功能只能加新文件。
 *
 * 要解决的问题：老实现把 `@ 她在雨里站着。` 里第一个词当成角色名，
 * 于是纯旁白在可视化里显示成「角色=她在雨里站着。」+ 空正文，作者以为必须先有角色。
 * 引擎侧规则其实很清楚（parser.py `_say`）：
 *   - 第一个词是**已登记角色** → 角色台词；
 *   - 否则整段就是旁白，`@ 旁白 xxx` 的「旁白」前缀会被吃掉。
 * 这里把同一套规则搬到编辑器，两边判定一致。
 *
 * 契约：只做纯函数，不碰 DOM；parse / lineOf 互为逆运算（除空白差异）。
 */
(function () {
  "use strict";

  var BRACKET2 = "@[[";
  var BRACKET = "@[";

  function isSay(line) {
    var t = String(line == null ? "" : line);
    return /^@\s/.test(t) || t.indexOf(BRACKET) === 0;
  }

  // 方括号台词，规则与 parser.py `_say_bracket` 一致：
  //   @[[X]]        → 整屏旁白（正文就是 X）
  //   @[[X]] 文本   → 整屏独白，角色 X
  //   @[X] 文本     → 普通台词；@[X] 单独一行 → 下一行整行是台词（这里只认行内文本）
  function bracket(line, nvl) {
    var from = nvl ? 3 : 2;
    var close = -1;
    if (nvl) {
      close = line.indexOf("]]", from);
      if (close < 0) return null;
    } else {
      var depth = 0;
      for (var k = from; k < line.length; k++) {
        var ch = line.charAt(k);
        if (ch === "[") depth += 1;
        else if (ch === "]") {
          if (depth === 0) { close = k; break; }
          depth -= 1;
        }
      }
      if (close < 0) return null;
    }
    var inner = line.slice(from, close).trim();
    if (!inner) return null;
    var text = line.slice(close + (nvl ? 2 : 1)).trim();
    if (/^[:：]/.test(text)) text = text.slice(1).trim();
    if (nvl && !text) return { who: "", text: inner, style: "bracket2" };
    return { who: inner, text: text, style: nvl ? "bracket2" : "bracket" };
  }

  /**
   * @param {string} line 剧本一行
   * @param {function(string):boolean} [isChar] 是否是已登记角色
   * @returns {{who:string, text:string, style:string}|null} who 为空 = 旁白
   */
  function parse(line, isChar) {
    var t = String(line == null ? "" : line);
    if (t.indexOf(BRACKET2) === 0) return bracket(t, true);
    if (t.indexOf(BRACKET) === 0) return bracket(t, false);
    var m = t.match(/^@\s+(\S+)(?:\s+(.*))?$/);
    if (!m) return null;
    var first = m[1], rest = (m[2] || "").trim();
    // 已登记角色 + 有正文 → 角色台词
    if (rest && typeof isChar === "function" && isChar(first)) {
      return { who: first, text: rest, style: "plain" };
    }
    // `@ 旁白 文本`：与引擎一致，前缀「旁白」不显示
    if (first === "旁白" && rest) {
      // explicit 只是为了让 lineOf 原样写回 `@ 旁白 xxx`，语义与普通旁白完全一样
      return { who: "", text: rest, style: "plain", explicit: true };
    }
    // 其余一律旁白，整段（含被误当名字的那个词）都是正文
    return { who: "", text: t.replace(/^@\s+/, "").trim(), style: "plain" };
  }

  /** parse 的逆：卡片 → 剧本一行。who 为空写 `@ 文本`（旁白）。 */
  function lineOf(x) {
    var who = x && x.who ? String(x.who) : "";
    var text = x && x.text ? String(x.text) : "";
    var style = (x && x.style) || "plain";
    if (style === "bracket2") {
      // 整屏旁白回写成 @[[正文]]，整屏独白回写成 @[[角色]] 正文
      return who ? BRACKET2 + who + "]]" + (text ? " " + text : "")
        : BRACKET2 + text + "]]";
    }
    if (style === "bracket") return BRACKET + who + "]" + (text ? " " + text : "");
    if (who) return "@ " + who + (text ? " " + text : "");
    if (!text) return "@";
    // 作者显式写过 `@ 旁白 xxx` 就原样写回，别在保存时悄悄改成 `@ xxx`
    return x && x.explicit ? "@ 旁白 " + text : "@ " + text;
  }

  /** 紧跟在第 i 行台词下面的那条配音（引擎要求 @voice 紧邻台词）。 */
  function voiceAt(seg, i) {
    var next = seg && seg[i + 1];
    if (!next) return "";
    var m = String(next).match(/^@voice\s+(\S+)\s*$/);
    return m ? m[1] : "";
  }

  window.MYONLSay = { isSay: isSay, parse: parse, lineOf: lineOf, voiceAt: voiceAt };
})();