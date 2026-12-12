"""公开仓库泄露体检：扫当前树和全部历史，找本机路径、账户名、密钥、联系方式。

用法：
    py -3 tools/audit_leak.py            # 只扫当前版本
    py -3 tools/audit_leak.py --history  # 连历史一起扫（慢一些）

命中就以退出码 1 结束，可以挂进 CI 或 pre-push。
规则来源：制度区/总纲分册/第一章-总则-1.md「公开仓库」。
"""
import os
import pathlib
import re
import subprocess
import sys

# 用片段拼出来，免得本文件自己命中自己
WIN_ABS = re.compile(r"[A-Za-z]:\\\\?(?:Users|娱乐|项目|work|dev)", re.I)
HOME_DIR = re.compile(r"[A-Za-z]:\\\\?Users\\\\?([A-Za-z0-9_.-]+)", re.I)
# 文档里的示例占位，不算泄露
PLACEHOLDER_USERS = {"me", "user", "username", "name", "xxx", "someone", "yourname"}
LAN_IP = re.compile(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")
PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
TOKEN = re.compile(r"\b(?:ghp_|gho_|ghs_|github_pat_|AKIA|sk-)[A-Za-z0-9_\-]{12,}")
PRIVKEY = re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY")
# P476：PKCS#8 / PKCS#1 用 base64 存进 json 时没有「BEGIN PRIVATE KEY」头，只有字段名和 MII 开头
# 所以光扫 PEM 头会漏掉整把私钥 —— 之前 editor/signkey.json 就是这么进库的。
PRIVKEY_FIELD = re.compile(r"\"(?:privateKey|private_key|rsaPrivateKey)\"\s*:")
PRIVKEY_B64 = re.compile(r"\"MII[A-Za-z0-9+/]{200,}")
MAIL = re.compile(r"[\w.+-]+@(?:qq|163|126|gmail|outlook|hotmail)\.com", re.I)

# 本机账户名之类的定向词从本地文件读，不写进源码——写进来本身就是泄露。
# 用法：在仓库根放 tools/leak-names.local.txt（已 gitignore），一行一个；
#      或者设环境变量 MYONL_LEAK_NAMES=a,b。
LOCAL_NAMES = pathlib.Path(__file__).resolve().parents[1] / "tools" / "leak-names.local.txt"
NAMES = [n.strip() for n in os.environ.get("MYONL_LEAK_NAMES", "").split(",") if n.strip()]
if LOCAL_NAMES.exists():
    NAMES += [ln.strip() for ln in LOCAL_NAMES.read_text(encoding="utf-8").splitlines() if ln.strip()]

CHECKS = [
    ("本机绝对路径", WIN_ABS),
    ("用户目录路径", HOME_DIR),
    ("内网 IP", LAN_IP),
    ("手机号", PHONE),
    ("令牌前缀", TOKEN),
    ("私钥内容", PRIVKEY),
    ("私钥字段", PRIVKEY_FIELD),
    ("私钥 base64", PRIVKEY_B64),
    ("私人邮箱", MAIL),
]


def git(*args):
    p = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.stdout


def scan(cmd_desc, paths_only):
    hits = []
    for label, rx in CHECKS:
        out = git("grep", "-n", "-I", "-E", rx.pattern, *paths_only) if not cmd_desc else None
        if out is None:
            continue
        for line in out.splitlines():
            m = HOME_DIR.search(line)
            if m and m.group(1).lower() in PLACEHOLDER_USERS:
                continue
            hits.append((label, line.strip()[:200]))
    for name in NAMES:
        out = git("grep", "-n", "-I", "-F", name, *paths_only)
        for line in out.splitlines():
            hits.append(("账户名", line.strip()[:200]))
    return hits


def scan_zips():
    """P508：扫发行 zip 内部。

    以前只扫 git 工作树（`git grep -I` 跳过二进制），`dist/release/*.zip` 里的东西
    一份都看不见。2026-12-12 拆开 001.000.000.007 才发现 5 个 `*.dist-info/RECORD`
    里写着构建机的 `C:/Users/<用户名>/AppData/...` —— 树是干净的，包不干净。
    """
    import zipfile
    hits = []
    root = pathlib.Path(__file__).resolve().parents[1] / "dist" / "release"
    if not root.is_dir():
        return hits
    text_ext = (".md", ".txt", ".json", ".py", ".js", ".css", ".html", ".bat", ".spec",
                ".yml", ".yaml", ".cfg", ".ini", ".toml")
    for zp in sorted(root.glob("*.zip")):
        try:
            zf = zipfile.ZipFile(zp)
        except (OSError, zipfile.BadZipFile):
            hits.append(("发行包打不开", str(zp)))
            continue
        with zf:
            for info in zf.infolist():
                name = info.filename
                # _internal/ 是 PyInstaller 收进来的第三方运行时（numpy / pyreadline / pythonnet …），
                # 里面的 LICENSE、*.deps.json 带的是上游作者公开邮箱与示例内网地址，不是本机信息。
                # 发行包里我们的文字全在 _internal/ 之外，跳过它才不会把上游许可证当泄露。
                if "_internal/" in name.replace("\\", "/"):
                    continue
                if info.file_size > 8 * 1024 * 1024:
                    continue
                if not (name.lower().endswith(text_ext) or "dist-info" in name.lower()):
                    continue
                try:
                    body = zf.read(name).decode("utf-8", "ignore")
                except (OSError, zipfile.BadZipFile):
                    continue
                for label, rx in CHECKS:
                    for m in rx.finditer(body):
                        if label == "用户目录路径" and m.group(1).lower() in PLACEHOLDER_USERS:
                            continue
                        hits.append((f"发行包·{label}", f"{zp.name}:{name}"))
                        break
                for n in NAMES:
                    if n in body:
                        hits.append(("发行包·账户名", f"{zp.name}:{name}"))
                        break
    return hits


def main():
    history = "--history" in sys.argv
    hits = scan("", ["--", "."])
    hits += scan_zips()

    if history:
        seen = set()
        for name in NAMES:
            for line in git("log", "--all", "--oneline", "-S", name).splitlines():
                if line not in seen:
                    seen.add(line)
                    hits.append(("历史里出现过账户名", line.strip()[:200]))
        # 作者身份也算暴露：只认 GitHub 的 noreply 邮箱
        for line in git("log", "--all", "--format=%ae|%an").splitlines():
            mail, _, who = line.partition("|")
            if "users.noreply.github.com" in mail:
                continue
            if line in seen:
                continue
            seen.add(line)
            hits.append(("非 noreply 提交身份", line.strip()[:200]))

    if not hits:
        print("体检通过：当前树和发行包%s没有命中。" % ("（含历史）" if history else ""))
        return 0

    print("命中 %d 处：" % len(hits))
    for label, line in hits:
        print("  [%s] %s" % (label, line))
    print("\n公开仓库不许出现上面这些。改掉再提交；历史里的要改写历史才算真删。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
