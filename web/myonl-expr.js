/* MYONL 移动端安全表达式求值器（纯函数，无 DOM）。
 *
 * 与 engine/expr.py 同一子集：变量、数字/字符串、+ - * /、括号、比较、and/or/not。
 * 绝不用 eval，也不碰属性/下标/函数调用。
 *
 * 单独成文件的原因：P357 把它塞进 myonl-core.js 后核心涨到 847 行；
 * 求值器只依赖 token 流和 vars，拆出来可单独测、单独换，不再和 VM 状态机混住。
 */
(function (root) {
  "use strict";

  /* 安全表达式求值器：与 engine/expr.py 同一子集 —— 变量、数字/字符串、+ - * /、
     括号、比较、and/or/not。绝不用 eval，也不碰属性/下标/函数调用。
     字符串只允许 + 拼接与比较；字符串和数字混算抛中文错误。未定义变量按 0。 */
  function exprTokens(src) {
    const toks = [];
    let i = 0;
    const isNameStart = (c) => /[A-Za-z_\u4e00-\u9fff\u3400-\u4dbf]/.test(c);
    const isDigit = (c) => /[0-9]/.test(c);
    while (i < src.length) {
      const c = src.charAt(i);
      if (/\s/.test(c)) { i++; continue; }
      if (c === '"' || c === "'") {
        const quote = c, start = ++i;
        while (i < src.length && src.charAt(i) !== quote) i++;
        if (i >= src.length) throw new Error("字符串没有闭合");
        toks.push({t: "str", v: src.slice(start, i)});
        i++;
        continue;
      }
      if (isDigit(c) || (c === "." && isDigit(src.charAt(i + 1)))) {
        const m = /^[0-9]+(?:\.[0-9]+)?/.exec(src.slice(i));
        toks.push({t: "num", v: Number(m[0])});
        i += m[0].length;
        continue;
      }
      if (isNameStart(c)) {
        const start = i;
        while (i < src.length && (/[0-9A-Za-z_\u4e00-\u9fff\u3400-\u4dbf]/.test(src.charAt(i)))) i++;
        toks.push({t: "name", v: src.slice(start, i)});
        continue;
      }
      const two = src.slice(i, i + 2);
      if (two === "==" || two === "!=" || two === ">=" || two === "<=") {
        toks.push({t: "op", v: two});
        i += 2;
        continue;
      }
      if ("+-*/()<>".indexOf(c) >= 0) {
        toks.push({t: "op", v: c});
        i++;
        continue;
      }
      throw new Error('表达式里有不认识的字符 "' + c + '"');
    }
    return toks;
  }

  function evalExpr(src, vars) {
    if (typeof src !== "string" || !src.trim()) throw new Error("表达式为空");
    const toks = exprTokens(src);
    let pos = 0;

    function peek() { return toks[pos]; }
    function eat(v) {
      const tok = toks[pos];
      if (!tok || tok.v !== v) throw new Error('表达式缺少 "' + v + '"');
      pos++;
      return tok;
    }
    function isName(v) { const tok = peek(); return tok && tok.t === "name" && tok.v === v; }

    function parseOr() {
      let left = parseAnd();
      while (isName("or")) {
        pos++;
        const right = parseAnd();
        left = !!left || !!right;
      }
      return left;
    }
    function parseAnd() {
      let left = parseNot();
      while (isName("and")) {
        pos++;
        const right = parseNot();
        left = !!left && !!right;
      }
      return left;
    }
    function parseNot() {
      if (isName("not")) { pos++; return !parseNot(); }
      return parseCompare();
    }
    function cmp(op, a, b) {
      const aStr = typeof a === "string", bStr = typeof b === "string";
      if (op === "==" || op === "!=") {
        const eq = (aStr && bStr) ? a === b : (!aStr && !bStr ? a === b : false);
        return op === "==" ? eq : !eq;
      }
      if (aStr !== bStr) throw new Error("字符串和数字不能比大小（== / != 可以混用）");
      if (!aStr && (typeof a !== "number" || typeof b !== "number")) throw new Error("比较的两边必须是数字或字符串");
      switch (op) {
        case ">": return a > b;
        case ">=": return a >= b;
        case "<": return a < b;
        case "<=": return a <= b;
      }
      throw new Error("不支持的比较运算 " + op);
    }
    function parseCompare() {
      let left = parseAdd();
      while (true) {
        const tok = peek();
        if (!tok || tok.t !== "op" || ["==", "!=", ">", ">=", "<", "<="].indexOf(tok.v) < 0) break;
        const op = tok.v;
        pos++;
        const right = parseAdd();
        if (!cmp(op, left, right)) return false;
        left = right;
      }
      return left;
    }
    function parseAdd() {
      let left = parseMul();
      while (true) {
        const tok = peek();
        if (!tok || tok.t !== "op" || (tok.v !== "+" && tok.v !== "-")) break;
        const op = tok.v;
        pos++;
        const right = parseMul();
        if (op === "+") {
          if (typeof left === "string" || typeof right === "string") {
            if (!(typeof left === "string" && typeof right === "string")) {
              throw new Error("字符串只支持 + 拼接，且两边都必须是字符串（不能与数字混合运算）");
            }
            left = left + right;
          } else left = left + right;
        } else {
          if (typeof left !== "number" || typeof right !== "number") throw new Error("减号两边必须是数字");
          left = left - right;
        }
      }
      return left;
    }
    function parseMul() {
      let left = parseUnary();
      while (true) {
        const tok = peek();
        if (!tok || tok.t !== "op" || (tok.v !== "*" && tok.v !== "/")) break;
        const op = tok.v;
        pos++;
        const right = parseUnary();
        if (typeof left !== "number" || typeof right !== "number") throw new Error("乘除两边必须是数字");
        if (op === "/") {
          if (right === 0) throw new Error("除数不能为 0");
          left = left / right;
        } else left = left * right;
      }
      return left;
    }
    function parseUnary() {
      const tok = peek();
      if (tok && tok.t === "op" && (tok.v === "-" || tok.v === "+")) {
        pos++;
        const v = parseUnary();
        if (typeof v !== "number") throw new Error("正负号只能用于数字");
        return tok.v === "-" ? -v : v;
      }
      if (isName("not")) { pos++; return !parseUnary(); }
      return parsePrimary();
    }
    function parsePrimary() {
      const tok = peek();
      if (!tok) throw new Error("表达式不完整");
      if (tok.t === "num" || tok.t === "str") { pos++; return tok.v; }
      if (tok.t === "name") {
        if (tok.v === "and" || tok.v === "or" || tok.v === "not") throw new Error("逻辑词位置不对");
        pos++;
        return Object.prototype.hasOwnProperty.call(vars, tok.v) ? vars[tok.v] : 0;
      }
      if (tok.t === "op" && tok.v === "(") {
        pos++;
        const v = parseOr();
        eat(")");
        return v;
      }
      throw new Error('表达式里有不认识的符号 "' + tok.v + '"');
    }

    const value = parseOr();
    if (pos < toks.length) throw new Error("表达式多出了内容");
    return value;
  }

  const api = {evalExpr: evalExpr};
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.MYONLExpr = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
