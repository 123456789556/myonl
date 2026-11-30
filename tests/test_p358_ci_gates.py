"""P358：CI 必须真的跑覆盖率和类型门禁，不能只在本地脚本里存在。"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")

pytestmark = [pytest.mark.unit]


def test_ci_runs_coverage_gate() -> None:
    assert "  coverage:" in WORKFLOW
    assert "--cov=engine" in WORKFLOW
    assert "--cov-fail-under=80" in WORKFLOW


def test_ci_runs_pyright_gate() -> None:
    assert "  pyright:" in WORKFLOW
    assert "python -m pyright engine" in WORKFLOW


def test_ci_still_runs_fast_matrix() -> None:
    assert "3.9" in WORKFLOW
    assert 'pytest -q -m "not slow"' in WORKFLOW


def test_pyright_job_uses_the_installed_interpreter() -> None:
    # 不传 --pythonpath 时 pyright 会挑别的环境，Pillow/pythonnet 全部报 missing imports
    assert "python -m pyright engine --pythonpath $pyexe" in WORKFLOW
