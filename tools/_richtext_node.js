/* P465 自测：网页端富文本解析（node 直跑，pytest 会调它）。
 *
 * 跑法： node tools/_richtext_node.js
 * 退出码 0 = 全过；1 = 有用例失败（stderr 打差异）。
 */
const path = require("path");
const ROOT = path.resolve(__dirname, "..");
const CORE = require(path.join(ROOT, "web", "myonl-core.js"));

let failed = 0;
function eq(name, got, want) {
  const a = JSON.stringify(got), b = JSON.stringify(want);
  if (a !== b) {
    failed += 1;
    console.error(`FAIL ${name}\n  got  ${a}\n  want ${b}`);
  }
}

function styles(text) {
  return CORE.parseRich(text).map((s) => [s.text, !!s.bold, !!s.italic, s.color, s.size]);
}

// 1. 尖括号与花括号等价
eq("angle-bold", styles("<b>供电已恢复</b>"), [["供电已恢复", true, false, null, null]]);
eq("brace-bold", styles("{b}供电已恢复{/b}"), [["供电已恢复", true, false, null, null]]);
eq("strip-angle", CORE.stripRich("<b>供电已恢复</b>"), "供电已恢复");
eq("strip-mixed", CORE.stripRich("{b}甲{/b}<i>乙</i>"), "甲乙");

// 2. 颜色与字号
eq("angle-color", styles('<color=#ff6666>红</color>'),
   [["红", false, false, "#ff6666", null]]);
eq("angle-size", styles("<size=40>大</size>"), [["大", false, false, null, 40]]);

// 3. 非法值 / 未知名按原文保留，不吞字
eq("size-out-of-range", CORE.stripRich("<size=200>大</size>"), "<size=200>大</size>");
eq("unknown-tag", CORE.stripRich("<span>文字</span>"), "<span>文字</span>");
eq("less-than", CORE.stripRich("1 < 2 且 a<b"), "1 < 2 且 a<b");

// 4. 嵌套与自动闭合
eq("nested", styles("<b>甲<i>乙</i>丙</b>"),
   [["甲", true, false, null, null], ["乙", true, true, null, null],
    ["丙", true, false, null, null]]);
eq("unclosed", styles("<b>甲"), [["甲", true, false, null, null]]);

// 5. 折行映射：样式跟着可视字符走，不改变行数
const lines = ["供电已", "恢复"];
eq("richLines-text", CORE.richLines("<b>供电已恢复</b>", lines)
   .map((row) => row.map((c) => c.text).join("")), ["供电已", "恢复"]);
eq("richLines-bold", CORE.richLines("<b>供电已恢复</b>", lines)
   .map((row) => row.every((c) => c.bold)), [true, true]);
const mixed = CORE.richLines("甲<b>乙</b>丙", ["甲乙", "丙"]);
eq("richLines-mixed-bold", mixed.map((row) => row.map((c) => c.bold)),
   [[false, true], [false]]);

// 6. 零宽边界：空串、纯标签
eq("empty", CORE.parseRich(""), []);
eq("only-tag", CORE.stripRich("<b></b>"), "");

if (failed) {
  console.error(`\n${failed} 条用例失败`);
  process.exit(1);
}
console.log("富文本自测全过：14 条");