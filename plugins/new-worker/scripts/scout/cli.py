"""CLI argument parser, legacy flag-first router, and exit-code controller."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import sys
from typing import List, Optional, Sequence

from scout import ensure_supported_python
from scout.commands import run_check, run_doctor, run_prescan, run_sync
from scout.config_security import ScoutTimeoutError, ScoutUsageError, validate_out_path
from scout.git_manifests import resolve_repo_root
from scout.render import (
    render_check_json,
    render_check_markdown,
    render_doctor_json,
    render_doctor_markdown,
    render_ir_json,
    render_prescan_markdown,
    render_sync_markdown,
)

SUBCOMMANDS = ("prescan", "doctor", "sync", "check")


def normalize_argv(argv: Optional[Sequence[str]] = None) -> List[str]:
    """Prepend 'prescan' when invoked with legacy flag-first arguments."""
    args_list = list(sys.argv[1:] if argv is None else argv)
    if not args_list:
        return ["prescan"]
    first = args_list[0]
    if first in SUBCOMMANDS or first in ("-h", "--help"):
        return args_list
    return ["prescan", *args_list]


def build_parser() -> argparse.ArgumentParser:
    """Build argument parser with prescan, doctor, sync, and check subcommands."""
    parser = argparse.ArgumentParser(
        prog="scout_prescan.py",
        description=(
            "Stateless Layer 1 orientation, readiness check, living-map sync, "
            "and drift verification for new::project-scout."
        ),
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    # prescan (default)
    p_prescan = subparsers.add_parser(
        "prescan",
        help="Collect bounded repository digest, JSON IR, and subsystem samples (default).",
    )
    p_prescan.add_argument("--repo", default=".", help="Path inside the target repository (default: .)")
    p_prescan.add_argument("--scope", default=None, help="Optional subsystem path or query to focus on")
    p_prescan.add_argument("--out", default=None, help="External output path outside the target repository")
    p_prescan.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown)",
    )
    p_prescan.add_argument(
        "--max-recent",
        type=int,
        default=60,
        help="Maximum recency-ranked files to retain (default: 60)",
    )
    p_prescan.add_argument(
        "--max-digest-bytes",
        type=int,
        default=12000,
        help="UTF-8 byte cap for Shared Repo Digest in markdown mode (default: 12000)",
    )
    p_prescan.add_argument("--config", default=None, help="Explicit repo-relative path to docs.toml")
    p_prescan.add_argument(
        "--diagnostics-json",
        action="store_true",
        help="Emit provenance diagnostics as JSON to stderr",
    )
    # Ignored legacy compatibility flags from earlier fan-out versions.
    p_prescan.add_argument("--fanout-threshold", type=int, default=120, help=argparse.SUPPRESS)
    p_prescan.add_argument("--max-workers", type=int, default=4, help=argparse.SUPPRESS)

    # doctor
    p_doctor = subparsers.add_parser(
        "doctor",
        help="Secret-blind .env key parity and declared vs. local runtime version check.",
    )
    p_doctor.add_argument("--repo", default=".", help="Path inside the target repository (default: .)")
    p_doctor.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown)",
    )
    p_doctor.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 4 if any .env key or declared runtime tool is missing",
    )
    p_doctor.add_argument("--config", default=None, help="Explicit repo-relative path to docs.toml")
    p_doctor.add_argument(
        "--diagnostics-json",
        action="store_true",
        help="Emit summary diagnostics as JSON to stderr",
    )

    # sync
    p_sync = subparsers.add_parser(
        "sync",
        help="Atomically regenerate <docs_dir>/_generated/snapshot.md and entrypoints.md.",
    )
    p_sync.add_argument("--repo", default=".", help="Path inside the target repository (default: .)")
    p_sync.add_argument("--config", default=None, help="Explicit repo-relative path to docs.toml")
    p_sync.add_argument(
        "--diagnostics-json",
        action="store_true",
        help="Emit provenance diagnostics as JSON to stderr",
    )

    # check
    p_check = subparsers.add_parser(
        "check",
        help="Validate relative Markdown links under <docs_dir> and Git-history drift.",
    )
    p_check.add_argument("--repo", default=".", help="Path inside the target repository (default: .)")
    p_check.add_argument("--config", default=None, help="Explicit repo-relative path to docs.toml")
    p_check.add_argument(
        "--tracked-only",
        action="store_true",
        help="Require relative link targets to be tracked in git ls-files (for CI)",
    )
    p_check.add_argument(
        "--warn-only",
        action="store_true",
        help="Exit 0 even when broken links or Git drift are detected",
    )
    p_check.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown)",
    )
    p_check.add_argument(
        "--diagnostics-json",
        action="store_true",
        help="Emit check diagnostics as JSON to stderr",
    )

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Execute the scout CLI and return defined exit codes (0, 2, 3, 4, 5)."""
    try:
        ensure_supported_python()
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    parser = build_parser()
    args = parser.parse_args(normalize_argv(argv))

    try:
        repo_root, is_git = resolve_repo_root(args.repo)

        if args.subcommand == "prescan":
            out_path = validate_out_path(args.out, repo_root)
            ir = run_prescan(
                repo_root=repo_root,
                is_git=is_git,
                scope=args.scope,
                max_recent=args.max_recent,
                config_override=args.config,
                fanout_threshold=args.fanout_threshold,
                max_workers=args.max_workers,
            )
            if args.format == "json":
                output_text = render_ir_json(ir, max_digest_bytes=args.max_digest_bytes)
            else:
                output_text = render_prescan_markdown(ir, max_digest_bytes=args.max_digest_bytes)

            if out_path is not None:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(output_text, encoding="utf-8")
            else:
                sys.stdout.write(output_text)

            if args.diagnostics_json:
                sys.stderr.write(json.dumps(asdict(ir.provenance), sort_keys=True) + "\n")
            return 3 if ir.provenance.files_with_errors else 0

        if args.subcommand == "doctor":
            report, code = run_doctor(
                repo_root=repo_root,
                is_git=is_git,
                strict=args.strict,
                config_override=args.config,
            )
            if args.format == "json":
                sys.stdout.write(render_doctor_json(report))
            else:
                sys.stdout.write(render_doctor_markdown(report))
            if args.diagnostics_json:
                diag = {
                    "missing_env_count": report.missing_env_count,
                    "missing_runtime_count": report.missing_runtime_count,
                    "exit_code": code,
                }
                sys.stderr.write(json.dumps(diag, sort_keys=True) + "\n")
            return code

        if args.subcommand == "sync":
            report, code = run_sync(
                repo_root=repo_root,
                is_git=is_git,
                config_override=args.config,
            )
            sys.stdout.write(render_sync_markdown(report))
            if args.diagnostics_json:
                sys.stderr.write(json.dumps(asdict(report.provenance), sort_keys=True) + "\n")
            return code

        if args.subcommand == "check":
            report, code = run_check(
                repo_root=repo_root,
                is_git=is_git,
                tracked_only=args.tracked_only,
                warn_only=args.warn_only,
                config_override=args.config,
            )
            if args.format == "json":
                sys.stdout.write(render_check_json(report))
            else:
                sys.stdout.write(render_check_markdown(report))
            if args.diagnostics_json:
                diag = {
                    "broken_links": len(report.broken_links),
                    "drift_status": report.drift.status,
                    "drift_files": len(report.drift.changed_files),
                    "exit_code": code,
                }
                sys.stderr.write(json.dumps(diag, sort_keys=True) + "\n")
            return code

        raise ScoutUsageError(f"Unsupported subcommand: {args.subcommand}")

    except (ScoutUsageError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except ScoutTimeoutError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 5
