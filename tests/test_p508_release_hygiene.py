"""P508：发行包干净度。

2026-12-12 拆开 `dist/release/MYONL引擎-v001.000.000.007.zip` 才发现：
平常用 `tools/audit_leak.py` 扫的是 git 树，`git grep -I` 跳过 zip，包里装了什么没人看过。
一看就三条：

1. 5 个 `*.dist-info/RECORD` 里写着构建机的 `C:/Users/<用户名>/AppData/...`；
2. `_internal/editor/signkey.json` —— 一把完整私钥，随包发给任何人；
3. `*.pdb` 调试符号、`sboms/*.json` 第三方清单，没人用得上。

这里锁住「这批文件不进包」，并且锁 `licenses/` 要留着（合规）。
"""
import importlib.util
import zipfile

import pytest

pytestmark = [pytest.mark.unit]

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def _mod():
    spec = importlib.util.spec_from_file_location("myonl_brz", ROOT / "tools" / "build_release_zip.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _write(p, body="x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")


def test_发行包不带私钥与本机元数据(tmp_path):
    m = _mod()
    src = tmp_path / "editor"
    _write(src / "signkey.json", '{"privateKey": "..."}')
    _write(src / "editor.js", "ok")
    _write(src / "_internal" / "crypto-1.0.dist-info" / "RECORD", "C:/Users/someone/AppData/x.pyc,,")
    _write(src / "_internal" / "crypto-1.0.dist-info" / "METADATA", "Name: crypto")
    _write(src / "_internal" / "crypto-1.0.dist-info" / "WHEEL", "Wheel-Version: 1.0")
    _write(src / "_internal" / "crypto-1.0.dist-info" / "DELVEWHEEL", "Arguments: ['C:\\\\Users\\\\x']")
    _write(src / "_internal" / "crypto-1.0.dist-info" / "sboms" / "sbom.json", "{}")
    _write(src / "_internal" / "crypto-1.0.dist-info" / "licenses" / "LICENSE", "Apache")
    _write(src / "_internal" / "clr" / "ClrLoader.pdb", "sym")

    out = tmp_path / "pkg.zip"
    with zipfile.ZipFile(out, "w") as zf:
        m._add_tree(zf, src, "pkg")
    names = set(zipfile.ZipFile(out).namelist())

    assert "pkg/editor.js" in names                 # 正常文件照带
    assert "pkg/_internal/crypto-1.0.dist-info/licenses/LICENSE" in names   # 合规许可保留
    for bad in ("pkg/signkey.json", "pkg/_internal/crypto-1.0.dist-info/RECORD",
                "pkg/_internal/crypto-1.0.dist-info/METADATA",
                "pkg/_internal/crypto-1.0.dist-info/WHEEL",
                "pkg/_internal/crypto-1.0.dist-info/DELVEWHEEL",
                "pkg/_internal/crypto-1.0.dist-info/sboms/sbom.json",
                "pkg/_internal/clr/ClrLoader.pdb"):
        assert bad not in names, bad


def test_文档闭包带上被引用的那几篇():
    """包内 md 的相对链接必须能解析：以前手写清单，漏一篇就是死链。"""
    m = _mod()
    closure = m._doc_closure(ROOT / "docs")
    assert "产品说明书.md" in closure          # 由 desktop/开发者使用指南.md 引用
    assert "版本规则.md" in closure
    for rel in closure:
        assert (ROOT / "docs" / rel).is_file(), rel
