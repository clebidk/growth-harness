"""Locate the repository root and packaged data files."""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    env = os.environ.get("GROWTH_HARNESS_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(__file__).resolve()
    for candidate in [here.parent, *here.parents]:
        if (candidate / "pyproject.toml").exists() and (candidate / "schemas").is_dir():
            return candidate
    cwd = Path.cwd()
    if (cwd / "pyproject.toml").exists() and (cwd / "schemas").is_dir():
        return cwd
    raise FileNotFoundError(
        "Could not find the growth-harness repository root. "
        "Set GROWTH_HARNESS_ROOT or run from the repository."
    )


def schemas_dir() -> Path:
    return repo_root() / "schemas"


def contracts_dir() -> Path:
    return repo_root() / "specs" / "contracts"


def fixtures_dir() -> Path:
    return repo_root() / "fixtures"


def golden_dir() -> Path:
    return repo_root() / "evals" / "golden"
