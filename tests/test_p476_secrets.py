"""P476：签名材料不进版本库。

`editor/signkey.json` 里是完整私钥（APK v2 签名材料，前端 WebCrypto 要用）。
之前它随仓库走，等于把「能以本工程名义签 APK」的能力公开了 —— 任何拿到仓库的人
都能签出一个 Android 认得出是同一开发者的包。现在改成只在本机生成：
`py -3 tools/export_signkey.py` 写本地文件，`.gitignore` 挡住，体检脚本也兜一层。
"""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit]

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "tools" / "audit_leak.py"


def _load_audit():
    spec = importlib.util.spec_from_file_location("myonl_audit_leak", AUDIT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_signkey_is_not_tracked():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    tracked = [ln.strip() for ln in out.stdout.splitlines()]
    assert "editor/signkey.json" not in tracked, (
        "editor/signkey.json 又进版本库了：这里装的是完整私钥，只能本机生成"
    )


def test_audit_flags_private_key_field(tmp_path):
    """体检脚本必须能认出「私钥装进 json」这种形态，光扫 PEM 头会漏。"""
    src = AUDIT.read_text(encoding="utf-8")
    assert "privateKey" in src and "PRIVKEY_B64" in src, "体检脚本丢了私钥字段规则"

    mod = _load_audit()
    sample_key = '{"privateKey": "MIIEvgIBADANBgkqhkiG9w0BAQEFAASCBKgwggSk'
    assert mod.PRIVKEY_FIELD.search(sample_key)
    assert mod.PRIVKEY_B64.search('"' + "MIIEvgIBADAN" + "A" * 220 + '"')
    # 公钥/证书这类公开材料不该误报
    assert not mod.PRIVKEY_FIELD.search('{"publicKey": "MIIBIjANBgkq"}')