#!/usr/bin/env python3
"""Backward-compatible wrapper entrypoint for the Layer 1 scout package.

Routes CLI invocations (including legacy flag-first arguments without a
subcommand) to scout.cli.main() and re-exports core helpers imported by
existing scripts and test suites.
"""

from __future__ import annotations

from pathlib import Path
import sys

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from scout.cli import main  # noqa: E402
from scout.commands import run_prescan  # noqa: E402
from scout.config_security import (  # noqa: E402
    is_noise_path,
    is_safe_repo_file,
    is_secret_path,
    validate_out_path,
)
from scout.git_manifests import collect_inventory, resolve_repo_root  # noqa: E402
from scout.render import render_digest_markdown  # noqa: E402

__all__ = [
    "collect_inventory",
    "is_noise_path",
    "is_safe_repo_file",
    "is_secret_path",
    "main",
    "render_digest_markdown",
    "resolve_repo_root",
    "run_prescan",
    "validate_out_path",
]

if __name__ == "__main__":
    raise SystemExit(main())
