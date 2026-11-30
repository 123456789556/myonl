"""P353 最小真机矩阵的证据采集器。

它不是“自动点完就报绿”的机器人：抽屉手势、Android 返回键这类结果必须由人看截图判定。
它负责把真机上的客观证据固定下来——设备信息、每一步截图、meminfo、gfxinfo、
输入法可见状态、logcat 错误——并在 report 里把“未执行 / 人工通过 / 自动通过”分开写。

用法（仓库根目录，手机已开 USB 调试并授权）：
  py -3 tools\\android_matrix.py info
  py -3 tools\\android_matrix.py begin --slot low --mode apk --apk D:\\path\\myonl.apk
  py -3 tools\\android_matrix.py snap drawer-open
  py -3 tools\\android_matrix.py snap drawer-rebound
  py -3 tools\\android_matrix.py snap drawer-closed
  py -3 tools\\android_matrix.py verdict drawer pass --note "下拉超过阈值后关闭"
  py -3 tools\\android_matrix.py back
  py -3 tools\\android_matrix.py snap back-1
  py -3 tools\\android_matrix.py snap back-2
  py -3 tools\\android_matrix.py verdict back pass --note "逐层关闭，不退编辑器"
  py -3 tools\\android_matrix.py snap keyboard-open
  py -3 tools\\android_matrix.py snap keyboard-closed
  py -3 tools\\android_matrix.py snap scroll-start
  py -3 tools\\android_matrix.py snap scroll-end
  py -3 tools\\android_matrix.py snap memory-start
  py -3 tools\\android_matrix.py snap memory-end
  py -3 tools\\android_matrix.py verdict memory pass --note "PSS 增长 12MB"
  py -3 tools\\android_matrix.py report
  py -3 tools\\android_matrix.py matrix --low-run <low 目录> --main-run <main 目录>

  # 网页层预检才用 Chrome；Chrome 不能判返回键
  py -3 tools\\android_matrix.py begin --slot low --mode chrome --url http://localhost:8765/
  py -3 tools\\android_matrix.py tap 540 1600
  py -3 tools\\android_matrix.py swipe 540 1700 540 700 500
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

CASES = {
    "drawer": "抽屉手势（下拉关闭 / 小幅回弹 / 点空白关闭）",
    "back": "Android 返回键（逐层关闭，不退编辑器）",
    "keyboard": "软键盘避让（输入框不被键盘盖住）",
    "scroll": "低端机长列表滚动（无白屏 / 帧时间）",
    "memory": "内存（反复开关 + 长滚后 PSS 增长）",
}
REQUIRED_SNAPS = {
    "drawer": ("drawer-open", "drawer-rebound", "drawer-closed"),
    "back": ("back-1", "back-2"),
    "keyboard": ("keyboard-open", "keyboard-closed"),
    "scroll": ("scroll-start", "scroll-end"),
    "memory": ("memory-start", "memory-end"),
}
DEFAULT_PKG = "net.myonl.player"
DEFAULT_ACTIVITY = "net.myonl.player/.MainActivity"
DEFAULT_CHROME = "com.android.chrome"
DEFAULT_URL = "http://localhost:8765/"
DEFAULT_OUT = "screenshots/android-matrix"
DEFAULT_MEM_LIMIT_MB = 30
DEFAULT_JANKY_LIMIT = 30.0
DEFAULT_P90_LIMIT_MS = 32.0


def find_adb() -> str:
    env = os.environ.get("MYONL_ADB")
    if env and Path(env).is_file():
        return env
    found = shutil.which("adb")
    if found:
        return found
    for cand in (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk/platform-tools/adb.exe",
        Path("C:/Android/platform-tools/adb.exe"),
        Path("D:/platform-tools/adb.exe"),
        Path("/usr/bin/adb"),
        Path("/usr/local/bin/adb"),
    ):
        if cand.is_file():
            return str(cand)
    raise SystemExit(
        "找不到 adb。装 Android platform-tools 后把 adb 放进 PATH，"
        "或设 MYONL_ADB 指向 adb.exe 的完整路径。"
    )


ADB = os.environ.get("MYONL_ADB") or ""
TMP = Path(os.environ.get("MYONL_TMP") or Path(os.environ.get("TEMP", ".")) / "myonl-matrix")
ENV = dict(os.environ, TEMP=str(TMP), TMP=str(TMP))


def adb_bin() -> str:
    global ADB
    if ADB and Path(ADB).is_file():
        return ADB
    ADB = find_adb()
    return ADB


def adb(*args: str, timeout: int = 90, serial: str | None = None) -> str:
    TMP.mkdir(parents=True, exist_ok=True)
    cmd = [adb_bin()]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(args)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=ENV, timeout=timeout)
    out = (r.stdout or "").strip()
    err = (r.stderr or "").strip()
    if r.returncode != 0:
        raise SystemExit(f"adb {' '.join(args)} 失败：{err or out}")
    return out


def pick_device() -> str:
    subprocess.run([adb_bin(), "start-server"], capture_output=True, text=True, env=ENV, timeout=30)
    for _ in range(3):
        out = adb("devices", "-l")
        rows = [l for l in out.splitlines()[1:] if l.strip()]
        ready = [l.split()[0] for l in rows if "\tdevice" in l or " device " in l]
        if ready:
            return ready[0]
        time.sleep(2)
    rows = [l for l in adb("devices", "-l").splitlines()[1:] if l.strip()]
    if not rows:
        raise SystemExit("没有设备：手机没连 / 没开 USB 调试。模拟器不算真机。")
    raise SystemExit("设备 offline：亮屏解锁，点掉「允许 USB 调试」弹窗后重试。")


def device_info(serial: str) -> dict[str, Any]:
    props = adb("shell", "getprop ro.product.manufacturer; getprop ro.product.model; "
                         "getprop ro.build.version.release; getprop ro.build.version.sdk; "
                         "wm size; wm density; cat /proc/meminfo | head -1",
                serial=serial)
    lines = [l.strip() for l in props.splitlines() if l.strip()]
    size = ""
    density = ""
    mem_kb = 0
    for l in lines:
        if l.startswith("Physical size:"):
            size = l.split(":", 1)[1].strip()
        elif l.startswith("Physical density:"):
            density = l.split(":", 1)[1].strip()
        elif l.startswith("MemTotal:"):
            m = re.search(r"(\d+)", l)
            if m:
                mem_kb = int(m.group(1))
    out = {
        "manufacturer": lines[0] if len(lines) > 0 else "",
        "model": lines[1] if len(lines) > 1 else "",
        "android": lines[2] if len(lines) > 2 else "",
        "sdk": lines[3] if len(lines) > 3 else "",
        "screen": size,
        "density": density,
        "ram_gb": round(mem_kb / 1024 / 1024, 2) if mem_kb else 0,
    }
    try:
        out["webview"] = adb("shell", "dumpsys webviewupdate | grep -m1 -i 'current webview package'",
                            serial=serial)
    except SystemExit:
        out["webview"] = ""
    return out


def local_port(url: str) -> int | None:
    try:
        import urllib.parse
        p = urllib.parse.urlparse(url)
        if p.hostname in ("localhost", "127.0.0.1"):
            return p.port or 80
    except ValueError:
        pass
    return None


def launch(serial: str, mode: str, pkg: str, url: str, activity: str) -> None:
    if mode == "apk":
        adb("shell", f"am force-stop {pkg}", serial=serial)
        adb("shell", f"am start -n {activity}", serial=serial)
        return
    adb("shell", f"am start -a android.intent.action.VIEW -d '{url}' -p {pkg}", serial=serial)


def install_apk(serial: str, apk: str) -> None:
    if not Path(apk).is_file():
        raise SystemExit(f"APK 不存在：{apk}")
    adb("install", "-r", str(Path(apk).resolve()), serial=serial, timeout=180)



def run_dir_for(slot: str) -> Path:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    d = Path(DEFAULT_OUT) / f"{stamp}-{slot}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_session(d: Path, data: dict[str, Any]) -> None:
    (d / "session.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_session(d: Path) -> dict[str, Any]:
    p = d / "session.json"
    if not p.is_file():
        raise SystemExit(f"{d} 里没有 session.json；先跑 begin。")
    return json.loads(p.read_text(encoding="utf-8"))


def current_run(args: argparse.Namespace) -> Path:
    if args.run:
        return Path(args.run)
    latest = sorted(Path(DEFAULT_OUT).glob("*-*")) if Path(DEFAULT_OUT).is_dir() else []
    if not latest:
        raise SystemExit("还没有运行目录；先跑 begin。")
    return latest[-1]


def parse_meminfo(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    m = re.search(r"TOTAL(?:\s+PSS)?\s*:\s*(\d+)", text)
    if m:
        out["pss_kb"] = int(m.group(1))
    else:
        m = re.search(r"TOTAL\s+(\d+)", text)
        if m:
            out["pss_kb"] = int(m.group(1))
    for key in ("Java Heap", "Native Heap", "Code", "Stack", "Graphics"):
        m = re.search(rf"{key}\s*:\s*(\d+)", text)
        if m:
            out[key.lower().replace(" ", "_") + "_kb"] = int(m.group(1))
    return out


def parse_gfx(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    m = re.search(r"Janky frames:\s*(\d+)\s*\(([\d.]+)%\)", text)
    if m:
        out["janky_frames"] = int(m.group(1))
        out["janky_pct"] = float(m.group(2))
    m = re.search(r"90th percentile:\s*(\d+)ms", text)
    if m:
        out["p90_ms"] = int(m.group(1))
    m = re.search(r"Total frames rendered:\s*(\d+)", text)
    if m:
        out["total_frames"] = int(m.group(1))
    return out


def parse_ime(text: str) -> dict[str, Any]:
    shown = bool(re.search(r"mInputShown=true|mIsInputViewShown=true", text))
    return {"shown": shown}


def collect(serial: str, pkg: str, name: str, d: Path) -> dict[str, Any]:
    png = d / f"{name}.png"
    remote = "/sdcard/_matrix.png"
    adb("shell", f"screencap -p {remote}", serial=serial)
    staging = TMP / "_matrix.png"
    adb("pull", remote, str(staging), serial=serial)
    adb("shell", f"rm -f {remote}", serial=serial)
    shutil.copyfile(staging, png)

    mem = parse_meminfo(adb("shell", f"dumpsys meminfo {pkg}", serial=serial))
    gfx = parse_gfx(adb("shell", f"dumpsys gfxinfo {pkg}", serial=serial))
    ime = parse_ime(adb("shell", "dumpsys input_method", serial=serial))
    log_lines = adb("shell", "logcat -d -t 200", serial=serial).splitlines()
    bad = [l for l in log_lines
           if re.search(r"FATAL EXCEPTION|OutOfMemory|LowMemoryKiller|ANR in|Force finishing", l, re.I)]
    snap = {
        "name": name,
        "at": dt.datetime.now().isoformat(timespec="seconds"),
        "png": str(png),
        "mem": mem,
        "gfx": gfx,
        "ime": ime,
        "log_errors": bad[-20:],
    }
    snaps = d / "snapshots.jsonl"
    with snaps.open("a", encoding="utf-8") as f:
        f.write(json.dumps(snap, ensure_ascii=False) + "\n")
    return snap


def cmd_info(args: argparse.Namespace) -> int:
    serial = args.serial or pick_device()
    print(json.dumps(device_info(serial), ensure_ascii=False, indent=2))
    return 0


def cmd_begin(args: argparse.Namespace) -> int:
    serial = args.serial or pick_device()
    info = device_info(serial)
    pkg = args.pkg or (DEFAULT_PKG if args.mode == "apk" else DEFAULT_CHROME)
    activity = args.activity or (pkg + "/.MainActivity" if args.mode == "apk" else "")
    warnings: list[str] = []
    if args.slot == "low" and info.get("ram_gb", 0) > 4.5:
        warnings.append(f"低端槽 RAM {info['ram_gb']}GB，超过 4GB，报告会标注这一条")
    if args.slot == "main" and info.get("ram_gb", 0) < 6:
        warnings.append(f"主力槽 RAM {info['ram_gb']}GB，低于 6GB，报告会标注这一条")
    if args.apk:
        install_apk(serial, args.apk)
    d = Path(args.out) / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{args.slot}"
    d.mkdir(parents=True, exist_ok=True)
    session = {"slot": args.slot, "serial": serial, "pkg": pkg,
               "url": args.url if args.mode == "chrome" else "",
               "mode": args.mode, "activity": activity, "apk": args.apk or "",
               "device": info, "warnings": warnings,
               "started": dt.datetime.now().isoformat(timespec="seconds")}
    save_session(d, session)
    port = local_port(args.url) if args.mode == "chrome" else None
    if port:
        try:
            adb("reverse", f"tcp:{port}", f"tcp:{port}", serial=serial)
        except SystemExit as e:
            print(f"adb reverse 未建立：{e}")
    if not args.no_open:
        launch(serial, args.mode, pkg, args.url, activity)
        time.sleep(args.wait)
    try:
        adb("shell", f"dumpsys gfxinfo {pkg} reset", serial=serial)
    except SystemExit:
        pass
    collect(serial, pkg, "00-begin", d)
    print(f"运行目录：{d.resolve()}")
    print(f"模式：{args.mode} / 包：{pkg}")
    for w in warnings:
        print("注意：" + w)
    print("下一步：按清单操作，关键步骤用 snap <name> 留证。")
    return 0


def cmd_snap(args: argparse.Namespace) -> int:
    d = current_run(args)
    s = load_session(d)
    snap = collect(s["serial"], s["pkg"], args.name, d)
    print(json.dumps({"name": snap["name"], "png": snap["png"], "mem": snap["mem"],
                      "gfx": snap["gfx"], "ime": snap["ime"]}, ensure_ascii=False, indent=2))
    return 0


def evidence_missing(case: str, snaps: list[dict[str, Any]]) -> list[str]:
    names = {s["name"] for s in snaps}
    return [n for n in REQUIRED_SNAPS.get(case, ()) if n not in names]


def cmd_verdict(args: argparse.Namespace) -> int:
    if args.case not in CASES:
        raise SystemExit(f"未知用例：{args.case}；可选 {', '.join(CASES)}")
    if args.result not in ("pass", "fail", "blocked"):
        raise SystemExit("result 只能是 pass / fail / blocked")
    d = current_run(args)
    s = load_session(d)
    snaps = read_snaps(d)
    if args.result == "pass":
        missing = evidence_missing(args.case, snaps)
        if missing:
            raise SystemExit(f"{args.case} 缺证据快照：{', '.join(missing)}；先 snap 再 verdict pass。")
        if args.case == "back" and s.get("mode") != "apk":
            raise SystemExit("back 只能在 APK 壳里判：Chrome 的返回键是浏览器历史，不是 MainActivity。")
    p = d / "verdicts.json"
    data = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    data[args.case] = {"result": args.result, "note": args.note,
                      "at": dt.datetime.now().isoformat(timespec="seconds")}
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{args.case}: {args.result}")
    return 0


def read_snaps(d: Path) -> list[dict[str, Any]]:
    p = d / "snapshots.jsonl"
    if not p.is_file():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def auto_checks(snaps: list[dict[str, Any]], args: argparse.Namespace, mode: str) -> dict[str, Any]:
    by = {s["name"]: s for s in snaps}
    checks: dict[str, Any] = {}

    op = by.get("keyboard-open")
    cl = by.get("keyboard-closed")
    if op:
        checks["keyboard_ime_shown"] = {
            "ok": bool(op["ime"]["shown"]),
            "detail": "keyboard-open 时输入法可见" if op["ime"]["shown"] else "keyboard-open 时输入法不可见",
        }
        if cl:
            checks["keyboard_ime_hidden"] = {
                "ok": not cl["ime"]["shown"],
                "detail": "keyboard-closed 时输入法已收起" if not cl["ime"]["shown"] else "keyboard-closed 时输入法仍在",
            }

    if by.get("memory-start") and by.get("memory-end"):
        before = by["memory-start"]["mem"].get("pss_kb", 0)
        after = by["memory-end"]["mem"].get("pss_kb", 0)
        if before and after:
            delta_mb = round((after - before) / 1024, 1)
            checks["memory_growth"] = {
                "ok": delta_mb <= args.mem_limit_mb,
                "detail": f"PSS {before}KB → {after}KB，增长 {delta_mb}MB（上限 {args.mem_limit_mb}MB）",
                "delta_mb": delta_mb,
            }
        else:
            checks["memory_growth"] = {"ok": False, "detail": "meminfo 没解析到 PSS"}

    sc = by.get("scroll-end")
    if by.get("scroll-start") and sc:
        g = sc.get("gfx") or {}
        janky = g.get("janky_pct")
        p90 = g.get("p90_ms")
        ok = True
        details = []
        if janky is not None:
            ok = ok and janky <= args.janky_limit
            details.append(f"janky {janky}%（上限 {args.janky_limit}%）")
        else:
            ok = False
            details.append("gfxinfo 没有 janky 统计")
        if p90 is not None:
            ok = ok and p90 <= args.p90_limit_ms
            details.append(f"90th {p90}ms（上限 {args.p90_limit_ms}ms）")
        else:
            ok = False
            details.append("gfxinfo 没有 90th percentile")
        checks["scroll_frames"] = {"ok": ok, "detail": "；".join(details)}

    checks["back_uses_apk_shell"] = {
        "ok": mode == "apk",
        "detail": "APK 壳会调 window.myonlBack()" if mode == "apk"
                  else "Chrome 的返回键是浏览器历史，不能证明壳的逐层关闭",
    }


    oom = [s["name"] for s in snaps if s["log_errors"]]
    checks["no_oom_or_crash"] = {
        "ok": not oom,
        "detail": "log 无 OOM/崩溃" if not oom else "出现日志：" + ", ".join(oom),
    }
    return checks


def verdict_table(d: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    verdicts = {}
    vp = d / "verdicts.json"
    if vp.is_file():
        verdicts = json.loads(vp.read_text(encoding="utf-8"))
    session = load_session(d)
    snaps = read_snaps(d)
    return verdicts, session, {"snaps": snaps}


def cmd_report(args: argparse.Namespace) -> int:
    d = current_run(args)
    verdicts, session, data = verdict_table(d)
    checks = auto_checks(data["snaps"], args, session.get("mode", ""))
    auto_ok = all(v["ok"] for v in checks.values()) if checks else False
    manual: dict[str, dict[str, Any]] = {}
    for c in CASES:
        v = dict(verdicts.get(c, {"result": "未执行", "note": ""}))
        missing = evidence_missing(c, data["snaps"])
        if v["result"] == "pass" and missing:
            v = {"result": "证据缺失", "note": "缺：" + ", ".join(missing)}
        manual[c] = v
    all_manual = all(v["result"] == "pass" for v in manual.values())
    overall = "PASS" if all_manual and auto_ok else "未完成"
    if any(v["result"] in ("fail", "blocked") for v in manual.values()):
        overall = "FAIL"

    report = {
        "slot": session["slot"], "serial": session.get("serial", ""),
        "mode": session.get("mode", ""), "device": session["device"], "url": session["url"],
        "pkg": session["pkg"], "started": session["started"],
        "warnings": session.get("warnings", []),
        "overall": overall, "auto_checks": checks, "verdicts": manual,
        "snapshots": len(data["snaps"]), "matrix_ready": False,
    }
    (d / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"# P353 真机矩阵 · {session['slot']}",
        "",
        f"- 设备：{session['device'].get('manufacturer')} {session['device'].get('model')}",
        f"- Android：{session['device'].get('android')} / SDK {session['device'].get('sdk')}",
        f"- 内存：{session['device'].get('ram_gb')} GB / 屏幕：{session['device'].get('screen')}",
        f"- 模式：`{session.get('mode', '')}` / 包：`{session['pkg']}` / URL：`{session['url']}`",
        f"- 总结论：**{overall}**（自动检查 {'通过' if auto_ok else '未通过'}；人工用例 {'全通过' if all_manual else '未全通过'}）",
        "- 矩阵状态：**单槽报告，矩阵未完成**（必须 low + main 两槽都 PASS，再跑 `matrix`）",
    ]
    for w in session.get("warnings", []):
        lines.append(f"- 注意：{w}")
    lines += [
        "",
        "## 五个用例",
        "",
        "| 用例 | 结果 | 说明 | 截图 |",
        "|---|---|---|---|",
    ]
    for c, label in CASES.items():
        v = manual[c]
        pngs = [s["png"] for s in data["snaps"] if c.split("-")[0] in s["name"]]
        lines.append(f"| {label} | {v['result']} | {v.get('note') or '-'} | {', '.join(Path(x).name for x in pngs) or '-'} |")
    lines += ["", "## 自动检查", "", "| 检查 | 结果 | 证据 |", "|---|---|---|"]
    for k, v in checks.items():
        lines.append(f"| {k} | {'通过' if v['ok'] else '未通过'} | {v['detail']} |")
    if not checks:
        lines.append("| 无 | 未采集 | 至少需要 keyboard / memory / scroll 快照 |")
    lines += [
        "",
        "## 判定口径",
        "",
        "- 自动检查只对 IME 可见、PSS 增长、gfxinfo、logcat 负责。",
        "- 抽屉手势、返回键必须由人看截图判定；没有 `verdict` 就是未执行。",
        "- 单个设备 PASS 不等于矩阵完成；矩阵要求低端机 + 主力机两个槽位都 PASS。",
        "- 返回键只认 APK 壳；Chrome 的返回键是浏览器历史，本工具直接判未通过。",
        "",
        "## 证据",
        "",
        f"- 截图：`{d}`",
        "- `snapshots.jsonl`：每步 meminfo / gfxinfo / IME / logcat",
        "- `report.json`：本报告的机器可读版",
    ]
    (d / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n报告：{(d / 'report.md').resolve()}")
    return 0 if overall == "PASS" else 1


def cmd_matrix(args: argparse.Namespace) -> int:
    low = json.loads((Path(args.low_run) / "report.json").read_text(encoding="utf-8"))
    main = json.loads((Path(args.main_run) / "report.json").read_text(encoding="utf-8"))
    problems: list[str] = []
    if low.get("slot") != "low":
        problems.append("--low-run 不是 low 槽")
    if main.get("slot") != "main":
        problems.append("--main-run 不是 main 槽")
    if low.get("overall") != "PASS":
        problems.append("low 槽不是 PASS")
    if main.get("overall") != "PASS":
        problems.append("main 槽不是 PASS")
    if low.get("serial") == main.get("serial") and low.get("serial"):
        problems.append("low/main 是同一台设备（同一个 serial），矩阵不算数")
    if low.get("mode") != "apk" or main.get("mode") != "apk":
        problems.append("返回键只认 APK 壳；两个槽都必须是 apk 模式")

    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    report = {"matrix_ready": not problems, "problems": problems,
              "low": {"serial": low.get("serial"), "device": low.get("device"), "overall": low.get("overall")},
              "main": {"serial": main.get("serial"), "device": main.get("device"), "overall": main.get("overall")}}
    (out / "matrix-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# P353 最小真机矩阵 · 总结论", "",
             f"- 结论：**{'PASS' if not problems else '未完成'}**",
             f"- low：{low.get('device', {}).get('model')} / `{low.get('serial')}` / {low.get('overall')}",
             f"- main：{main.get('device', {}).get('model')} / `{main.get('serial')}` / {main.get('overall')}"]
    if problems:
        lines += ["", "## 未通过项", ""] + [f"- {p}" for p in problems]
    lines += ["", "## 门槛", "",
              "- 两台不同真机；低端 RAM ≤4GB，主力 RAM ≥8GB（超出会在单槽报告里标注）。",
              "- 五条用例全部人工 pass，自动检查全部通过。",
              "- 返回键必须在 APK 壳里跑；Chrome 历史不算。"]
    (out / "matrix-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if not problems else 1



    d = current_run(args); s = load_session(d)
    adb("shell", f"input tap {args.x} {args.y}", serial=s["serial"])
    print(f"tap {args.x},{args.y}")
    return 0


def cmd_tap(args: argparse.Namespace) -> int:
    d = current_run(args); s = load_session(d)
    adb("shell", f"input tap {args.x} {args.y}", serial=s["serial"])
    print(f"tap {args.x},{args.y}")
    return 0


def cmd_swipe(args: argparse.Namespace) -> int:
    d = current_run(args); s = load_session(d)
    adb("shell", f"input swipe {args.x1} {args.y1} {args.x2} {args.y2} {args.ms}", serial=s["serial"])
    print(f"swipe {args.x1},{args.y1} -> {args.x2},{args.y2} ({args.ms}ms)")
    return 0


def cmd_back(args: argparse.Namespace) -> int:
    d = current_run(args); s = load_session(d)
    adb("shell", "input keyevent 4", serial=s["serial"])
    print("KEYCODE_BACK")
    return 0


def cmd_open(args: argparse.Namespace) -> int:
    d = current_run(args); s = load_session(d)
    launch(s["serial"], s.get("mode", "apk"), s["pkg"], args.url or s.get("url", ""),
           s.get("activity", ""))
    print("打开 " + (args.url or s.get("url") or s["pkg"]))
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="P353 最小真机矩阵证据采集器")
    ap.add_argument("--run", help="指定已有运行目录")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("info"); p.add_argument("--serial"); p.set_defaults(func=cmd_info)
    p = sub.add_parser("begin")
    p.add_argument("--slot", choices=("low", "main"), required=True)
    p.add_argument("--mode", choices=("apk", "chrome"), default="apk")
    p.add_argument("--url", default=DEFAULT_URL)
    p.add_argument("--apk", default="", help="可选：先 adb install -r 这个 APK，再启动")
    p.add_argument("--pkg", default="")
    p.add_argument("--activity", default="")
    p.add_argument("--out", default=DEFAULT_OUT)
    p.add_argument("--serial")
    p.add_argument("--wait", type=float, default=3.0)
    p.add_argument("--no-open", action="store_true")
    p.set_defaults(func=cmd_begin)
    p = sub.add_parser("snap"); p.add_argument("name"); p.set_defaults(func=cmd_snap)
    p = sub.add_parser("verdict")
    p.add_argument("case", choices=tuple(CASES))
    p.add_argument("result", choices=("pass", "fail", "blocked"))
    p.add_argument("--note", default="")
    p.set_defaults(func=cmd_verdict)
    p = sub.add_parser("report")
    p.add_argument("--mem-limit-mb", type=float, default=DEFAULT_MEM_LIMIT_MB)
    p.add_argument("--janky-limit", type=float, default=DEFAULT_JANKY_LIMIT)
    p.add_argument("--p90-limit-ms", type=float, default=DEFAULT_P90_LIMIT_MS)
    p.set_defaults(func=cmd_report)
    p = sub.add_parser("matrix", help="两台真机的单槽报告都 PASS 后才算矩阵完成")
    p.add_argument("--low-run", required=True)
    p.add_argument("--main-run", required=True)
    p.add_argument("--out", default=DEFAULT_OUT)
    p.set_defaults(func=cmd_matrix)
    p = sub.add_parser("tap"); p.add_argument("x", type=int); p.add_argument("y", type=int); p.set_defaults(func=cmd_tap)
    p = sub.add_parser("swipe")
    for n in ("x1", "y1", "x2", "y2", "ms"):
        p.add_argument(n, type=int)
    p.set_defaults(func=cmd_swipe)
    p = sub.add_parser("back"); p.set_defaults(func=cmd_back)
    p = sub.add_parser("open"); p.add_argument("url", nargs="?"); p.set_defaults(func=cmd_open)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
