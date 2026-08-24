#!/usr/bin/env python3
"""Cross-platform quality checks used by both local development and CI."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


@dataclass
class Check:
    name: str
    command: list[str]


BASELINE_FILE = Path("configs/quality_flake8_baseline.txt")
DEFAULT_QUALITY_SCOPE = ["scripts/diagnostics/run_quality_checks.py"]


def _env_flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def _read_flake8_baseline() -> list[str]:
    if not BASELINE_FILE.exists():
        return []

    entries: list[str] = []
    for line in BASELINE_FILE.read_text(encoding="utf-8").splitlines():
        candidate = line.strip()
        if not candidate or candidate.startswith("#"):
            continue
        entries.append(candidate)
    return entries


def _tool_exists(module_name: str) -> bool:
    return (
        shutil.which(sys.executable) is not None
        and subprocess.run(
            [sys.executable, "-m", module_name, "--version"],
            capture_output=True,
            text=True,
            check=False,
        ).returncode
        == 0
    )


def _run(command: Sequence[str]) -> int:
    completed = subprocess.run(command, check=False)
    return int(completed.returncode)


def main() -> int:
    scope_env = str(os.getenv("QUALITY_PATHS", "")).strip()
    quality_scope = [s.strip() for s in scope_env.split(",") if s.strip()] or DEFAULT_QUALITY_SCOPE

    use_baseline = _env_flag("QUALITY_USE_BASELINE", True)
    baseline_entries = _read_flake8_baseline() if use_baseline else []
    flake8_command = [
        sys.executable,
        "-m",
        "flake8",
        "--max-line-length",
        "100",
    ]
    if baseline_entries:
        flake8_command.extend(["--exclude", ",".join(baseline_entries)])
    flake8_command.extend(quality_scope)

    mypy_target = str(os.getenv("QUALITY_MYPY_PACKAGE", "")).strip()
    if mypy_target:
        mypy_command = [
            sys.executable,
            "-m",
            "mypy",
            "--config-file",
            "pyproject.toml",
            "-p",
            mypy_target,
        ]
    else:
        # Smoke check ensures mypy is installed and executable on all environments.
        mypy_command = [sys.executable, "-m", "mypy", "-m", "typing"]

    checks = [
        Check("black", [sys.executable, "-m", "black", "--check", *quality_scope]),
        Check("isort", [sys.executable, "-m", "isort", "--check", *quality_scope]),
        Check("flake8", flake8_command),
        Check("mypy", mypy_command),
    ]

    print("Running quality checks: black, isort, flake8, mypy")
    print("Quality scope: " + ", ".join(quality_scope))
    if use_baseline and baseline_entries:
        print("flake8 baseline active (excluded paths): " + ", ".join(baseline_entries))
    elif not use_baseline:
        print("flake8 baseline disabled (QUALITY_USE_BASELINE=false)")
    if mypy_target:
        print(f"mypy strict package target: {mypy_target}")
    else:
        print("mypy running in smoke-check mode (set QUALITY_MYPY_PACKAGE for strict checks)")

    missing = [c.name for c in checks if not _tool_exists(c.name)]
    if missing:
        missing_csv = ", ".join(missing)
        print(f"Missing tool(s): {missing_csv}")
        print("Install dev dependencies with: python -m pip install -e .[dev]")
        return 1

    overall_rc = 0
    for check in checks:
        print(f"\n[CHECK] {check.name}")
        rc = _run(check.command)
        if rc != 0:
            overall_rc = rc

    if overall_rc == 0:
        print("\nAll quality checks passed.")
    else:
        print("\nQuality checks failed.")

    return overall_rc


if __name__ == "__main__":
    raise SystemExit(main())
