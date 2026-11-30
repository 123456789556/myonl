/* P360：卡片视图里 5 条演出指令的表单与回写。
 *
 * 卡片视图主文件只管卡片渲染和 13 条老指令；@voice/@cg/@fg/@camera/
 * @transition 的参数表单放这里，避免 editor_card_view.js 继续长。
 * 依赖仍由 editor_card_view 显式传入，本文件不碰 DOM 之外的状态。
 */
(() => {
  window.MyonlEditorCardOps = function (ctx) {
    const { fieldRow, mkInput, mkSelect } = ctx;

    function note(text) {
      const el = document.createElement("div");
      el.className = "card-note";
      el.textContent = text;
      return el;
    }

    // 返回 true 表示 op 归本文件管，调用方不再走 default。
    function build(op, ins, form) {
      switch (op) {
        case "voice":
          form.appendChild(fieldRow("配音文件", mkInput("sound", ins.sound)));
          form.appendChild(note("必须紧跟在一条台词之后；成品里由播放器按名字找音频。"));
          return true;
        case "cg":
          form.appendChild(fieldRow("CG 名称", mkInput("name", ins.name)));
          return true;
        case "fg":
          form.appendChild(fieldRow("前景素材", mkInput("name", ins.name || "无")));
          form.appendChild(fieldRow("x", mkInput("x", ins.x || 0, "number")));
          form.appendChild(fieldRow("y", mkInput("y", ins.y || 0, "number")));
          form.appendChild(fieldRow("透明度", mkInput("alpha", ins.alpha == null ? 1 : ins.alpha, "number")));
          return true;
        case "camera": {
          const kind = ins.kind || "pan";
          const args = Array.isArray(ins.args) ? ins.args : [];
          form.appendChild(fieldRow("子命令", mkSelect("camKind", kind,
            [["pan", "平移"], ["zoom", "缩放"], ["shake", "震动"], ["reset", "复位"]])));
          const dirRow = fieldRow("方向", mkSelect("camDir", args[0] || "左",
            [["左", "左"], ["右", "右"], ["上", "上"], ["下", "下"]]));
          const secsRow = fieldRow("秒数", mkInput("camSecs", kind === "pan" ? (args[1] || 0.6)
            : kind === "shake" ? (args[0] || 0.4) : kind === "reset" ? (args[0] || 0.4) : "", "number"));
          const fromRow = fieldRow("起始缩放", mkInput("camFrom", args[0] || 1, "number"));
          const toRow = fieldRow("结束缩放", mkInput("camTo", args[1] || 1.2, "number"));
          const ampRow = fieldRow("幅度", mkInput("camAmp", args[1] || 8, "number"));
          [dirRow, secsRow, fromRow, toRow, ampRow].forEach(r => form.appendChild(r));
          const sync = () => {
            const k = form.querySelector('[data-f="camKind"]').value;
            dirRow.style.display = k === "pan" ? "" : "none";
            secsRow.style.display = (k === "pan" || k === "shake" || k === "reset") ? "" : "none";
            fromRow.style.display = toRow.style.display = k === "zoom" ? "" : "none";
            ampRow.style.display = k === "shake" ? "" : "none";
          };
          form.querySelector('[data-f="camKind"]').addEventListener("change", sync);
          sync();
          return true;
        }
        case "transition": {
          const kind = ins.kind || "dissolve";
          const args = Array.isArray(ins.args) ? ins.args : [];
          form.appendChild(fieldRow("子命令", mkSelect("trKind", kind,
            [["dissolve", "溶解"], ["wipe", "擦除"], ["slide", "滑动"]])));
          const dirRow = fieldRow("方向", mkSelect("trDir", args[0] || "左",
            [["左", "左"], ["右", "右"], ["上", "上"], ["下", "下"]]));
          const secsRow = fieldRow("秒数", mkInput("trSecs", args[args.length - 1] || 0.5, "number"));
          form.appendChild(dirRow);
          form.appendChild(secsRow);
          const sync = () => {
            dirRow.style.display = form.querySelector('[data-f="trKind"]').value === "dissolve" ? "none" : "";
          };
          form.querySelector('[data-f="trKind"]').addEventListener("change", sync);
          sync();
          return true;
        }
        default: return false;
      }
    }

    function apply(op, ins, g, num) {
      switch (op) {
        case "voice": ins.sound = g("sound").value.trim(); return true;
        case "cg": ins.name = g("name").value.trim(); return true;
        case "fg":
          ins.name = g("name").value.trim() || "无";
          ins.x = num(g("x").value);
          ins.y = num(g("y").value);
          ins.alpha = num(g("alpha").value);
          return true;
        case "camera":
          ins.kind = g("camKind").value;
          if (ins.kind === "pan") ins.args = [g("camDir").value, num(g("camSecs").value)];
          else if (ins.kind === "zoom") ins.args = [num(g("camFrom").value), num(g("camTo").value)];
          else if (ins.kind === "shake") ins.args = [num(g("camSecs").value), num(g("camAmp").value)];
          else ins.args = [num(g("camSecs").value)];
          return true;
        case "transition":
          ins.kind = g("trKind").value;
          ins.args = ins.kind === "dissolve"
            ? [num(g("trSecs").value)]
            : [g("trDir").value, num(g("trSecs").value)];
          return true;
        default: return false;
      }
    }

    function defaultInstr(op) {
      switch (op) {
        case "voice": return {op: "voice", sound: "voice.mp3"};
        case "cg": return {op: "cg", name: "cg_01"};
        case "fg": return {op: "fg", name: "无", x: 0, y: 0, alpha: 1};
        case "camera": return {op: "camera", kind: "pan", args: ["左", 0.6]};
        case "transition": return {op: "transition", kind: "dissolve", args: [0.5]};
        default: return null;
      }
    }

    function insertAt(list, op) { const i = op === "voice" ? list.map((x) => x.op).lastIndexOf("say") : -2;
      return i === -1 ? -1 : (i < 0 ? list.length : i + 1);
    }
    return { build, apply, defaultInstr, insertAt };
  };
})();
