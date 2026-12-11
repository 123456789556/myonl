/* P484 台词解析自检：在 node 里跑编辑器那份纯函数，与引擎 parser.py 的规则对齐。
 * 由 tests/test_p484_say_parse.py 调起；任一断言失败退出码非 0。
 */
const assert = require("assert");
global.window = {};
require("../../editor/editor_say.js");
const S = global.window.MYONLSay;

const chars = new Set(["伊藤", "陈京", "小组长"]);
const isChar = (w) => chars.has(w);

// 1. 只有 `@ ` 开头和方括号才算台词行
assert.strictEqual(S.isSay("@ 嗨"), true);
assert.strictEqual(S.isSay("@[[整屏]]"), true);
assert.strictEqual(S.isSay("普通说明文字"), false);

// 2. 纯旁白：首词不是角色，整段都是正文（老实现会把它当角色名）
let r = S.parse("@ 她在雨里站着。", isChar);
assert.deepStrictEqual([r.who, r.text], ["", "她在雨里站着。"]);
assert.strictEqual(r.style, "plain");

// 3. 已登记角色 + 有正文 = 角色台词
r = S.parse("@ 伊藤 你好。", isChar);
assert.deepStrictEqual([r.who, r.text], ["伊藤", "你好。"]);

// 4. `@ 旁白 xxx` 吃掉前缀
r = S.parse("@ 旁白 雨停了。", isChar);
assert.deepStrictEqual([r.who, r.text], ["", "雨停了。"]);

// 5. 整屏旁白：@[[X]] 没有尾文就是正文
r = S.parse("@[[一口气把这段话说完。]]", isChar);
assert.deepStrictEqual([r.who, r.text, r.style], ["", "一口气把这段话说完。", "bracket2"]);

// 6. 整屏独白：@[[X]] 文本
r = S.parse("@[[陈京]] 其实……", isChar);
assert.deepStrictEqual([r.who, r.text, r.style], ["陈京", "其实……", "bracket2"]);

// 7. 普通方括号台词
r = S.parse("@[小组长] 恭喜你啊。", isChar);
assert.deepStrictEqual([r.who, r.text, r.style], ["小组长", "恭喜你啊。", "bracket"]);

// 8. lineOf 是 parse 的逆运算（空白归一）
for (const line of ["@ 她在雨里站着。", "@ 伊藤 你好。", "@ 旁白 雨停了。",
                    "@[[一口气把这段话说完。]]", "@[[陈京]] 其实……", "@[小组长] 恭喜你啊。"]) {
  const back = S.lineOf(S.parse(line, isChar));
  assert.strictEqual(back.replace(/\s+/g, " ").trim(), line.replace(/\s+/g, " ").trim(),
                     "逆运算不一致: " + line + " -> " + back);
}

// 9. 配音紧跟台词下一行才算
assert.strictEqual(S.voiceAt(["@ 伊藤 你好。", "@voice 伊藤_01.ogg"], 0), "伊藤_01.ogg");
assert.strictEqual(S.voiceAt(["@ 伊藤 你好。", "@ 旁白 嗯。"], 0), "");

console.log("ok 9 组");