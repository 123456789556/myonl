/* 读 stdin 的 JSON 字符串数组，输出 stripRich 后的 JSON 数组（给 Python 对拍用）。 */
const path = require("path");
const CORE = require(path.resolve(__dirname, "..", "web", "myonl-core.js"));

let raw = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (c) => { raw += c; });
process.stdin.on("end", () => {
  const input = JSON.parse(raw || "[]");
  process.stdout.write(JSON.stringify(input.map((s) => CORE.stripRich(s))));
});