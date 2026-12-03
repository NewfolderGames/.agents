#!/usr/bin/env python3
"""Sync and verify plugin guidelines/AGENTS.md mirrors from rules/AGENTS.md.

Each plugin keeps rules/AGENTS.md as the source of truth for Antigravity,
Claude Code, and generic AGENTS.md hosts, and mirrors it byte-for-byte into
guidelines/AGENTS.md for JetBrains Junie marketplace installs.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Literal, Sequence

MAX_RULE_BYTES = 24_000
MirrorState = Literal["in_sync", "synced", "drifted", "missing", "oversized"]


@dataclass(frozen=True)
class PluginMirrorStatus:
    """Outcome of syncing or checking one plugin's AGENTS.md mirror."""

    plugin_name: str
    source: Path
    mirror: Path
    source_bytes: int
    state: MirrorState


def discover_rule_sources(repo_root: Path) -> list[Path]:
    """Return sorted plugins/*/rules/AGENTS.md paths under repo_root."""
    plugins_dir = repo_root / "plugins"
    if not plugins_dir.is_dir():
        return []

    return sorted(plugins_dir.glob("*/rules/AGENTS.md"))


def sync_or_check(
    repo_root: Path,
    *,
    check_only: bool,
    max_rule_bytes: int = MAX_RULE_BYTES,
) -> list[PluginMirrorStatus]:
    """Sync or verify every plugin's guidelines/AGENTS.md mirror.

    Args:
        repo_root: Repository root containing the plugins/ directory.
        check_only: When True, report missing or drifted mirrors without
            modifying any files.
        max_rule_bytes: Maximum permitted byte length for each rules/AGENTS.md
            file (Antigravity enforces a 24,000-byte cap).

    Returns:
        One PluginMirrorStatus entry per discovered plugins/*/rules/AGENTS.md.
    """
    results: list[PluginMirrorStatus] = []

    for source in discover_rule_sources(repo_root):
        plugin_dir = source.parent.parent
        mirror = plugin_dir / "guidelines" / "AGENTS.md"
        source_bytes = source.read_bytes()
        size = len(source_bytes)

        if size > max_rule_bytes:
            results.append(
                PluginMirrorStatus(
                    plugin_name=plugin_dir.name,
                    source=source,
                    mirror=mirror,
                    source_bytes=size,
                    state="oversized",
                )
            )
            continue

        mirror_exists = mirror.is_file()
        mirror_matches = mirror_exists and mirror.read_bytes() == source_bytes

        if mirror_matches:
            results.append(
                PluginMirrorStatus(
                    plugin_name=plugin_dir.name,
                    source=source,
                    mirror=mirror,
                    source_bytes=size,
                    state="in_sync",
                )
            )
            continue

        if check_only:
            state: MirrorState = "drifted" if mirror_exists else "missing"
            results.append(
                PluginMirrorStatus(
                    plugin_name=plugin_dir.name,
                    source=source,
                    mirror=mirror,
                    source_bytes=size,
                    state=state,
                )
            )
            continue

        mirror.parent.mkdir(parents=True, exist_ok=True)
        mirror.write_bytes(source_bytes)
        results.append(
            PluginMirrorStatus(
                plugin_name=plugin_dir.name,
                source=source,
                mirror=mirror,
                source_bytes=size,
                state="synced",
            )
        )

    return results


def _build_parser() -> argparse.ArgumentParser:
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description=(
            "Copy plugins/*/rules/AGENTS.md to plugins/*/guidelines/AGENTS.md "
            "or verify mirror parity with --check."
        )
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify mirror parity and byte caps without modifying files.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=default_root,
        help="Repository root containing plugins/ (default: auto-detected).",
    )
    parser.add_argument(
        "--max-bytes",
        type=int,
        default=MAX_RULE_BYTES,
        help=f"Maximum allowed byte size for rules/AGENTS.md (default: {MAX_RULE_BYTES}).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the guidelines sync or parity check CLI."""
    args = _build_parser().parse_args(argv)
    repo_root = args.root.resolve()

    if not (repo_root / "plugins").is_dir():
        print(f"error: plugins directory not found under {repo_root}", file=sys.stderr)
        return 1

    statuses = sync_or_check(
        repo_root,
        check_only=args.check,
        max_rule_bytes=args.max_bytes,
    )

    if not statuses:
        print(f"error: no plugins/*/rules/AGENTS.md files found under {repo_root}", file=sys.stderr)
        return 1

    has_failure = False
    for item in statuses:
        rel_mirror = item.mirror.relative_to(repo_root)
        if item.state == "oversized":
            has_failure = True
            print(
                f"FAIL  {item.plugin_name}: rules/AGENTS.md is {item.source_bytes} bytes "
                f"(cap {args.max_bytes})"
            )
        elif item.state in ("missing", "drifted"):
            has_failure = True
            print(
                f"FAIL  {item.plugin_name}: {rel_mirror} is {item.state} "
                "(run python3 scripts/sync_guidelines.py)"
            )
        else:
            label = "SYNC " if item.state == "synced" else "OK   "
            print(f"{label} {item.plugin_name}: {rel_mirror} ({item.source_bytes} bytes)")

    return 1 if has_failure else 0


if __name__ == "__main__":
    raise SystemExit(main())
