"""Stateless Layer 1 orientation and living-map package for new::project-scout.

Provides deterministic repository scanning, secret-blind local readiness checks,
machine-owned documentation generation, and Git-history drift verification
using Python 3.11+ standard-library modules only.
"""

from __future__ import annotations

import sys

SCHEMA_VERSION = 2
CONFIG_SCHEMA_VERSION = 1


def ensure_supported_python() -> None:
    """Verify Python 3.11+ runtime availability for standard-library tomllib.

    Raises:
        RuntimeError: If the active interpreter is older than Python 3.11.
    """
    if sys.version_info < (3, 11):
        version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        raise RuntimeError(
            f"project-scout requires Python 3.11+ (stdlib tomllib); found Python {version}."
        )
