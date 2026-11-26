"""Run dbt against this project using the CX_DB_* environment."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from pipeline.settings import DBT_DIR, ROOT


def dbt_executable() -> str:
    scripts = Path(sys.executable).with_name("Scripts") if sys.platform == "win32" else Path(sys.executable).parent
    # Windows installs scripts next to python.exe in some layouts and under Scripts in others.
    candidates = [
        Path(sys.executable).parent / "Scripts" / "dbt.exe",
        Path(sys.executable).parent / "dbt.exe",
        scripts / "dbt.exe",
        scripts / "dbt",
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    found = shutil.which("dbt")
    if found:
        return found
    raise RuntimeError("dbt is not installed. Install it with: pip install -r requirements.txt")


def invoke(*args: str) -> int:
    command = [
        dbt_executable(),
        *args,
        "--project-dir",
        str(DBT_DIR),
        "--profiles-dir",
        str(DBT_DIR),
        "--no-use-colors",
    ]
    completed = subprocess.run(command, cwd=ROOT, check=False)
    return completed.returncode


def build() -> None:
    code = invoke("build")
    if code != 0:
        raise RuntimeError(f"dbt build failed with exit code {code}")


def generate_docs() -> None:
    command = [
        dbt_executable(),
        "docs",
        "generate",
        "--project-dir",
        str(DBT_DIR),
        "--profiles-dir",
        str(DBT_DIR),
        "--no-use-colors",
    ]
    completed = subprocess.run(command, cwd=ROOT, check=False)
    if completed.returncode != 0:
        raise RuntimeError(f"dbt docs generate failed with exit code {completed.returncode}")
