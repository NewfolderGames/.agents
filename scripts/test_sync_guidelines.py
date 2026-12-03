#!/usr/bin/env python3
"""Unit tests for scripts/sync_guidelines.py."""

from __future__ import annotations

import io
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import sync_guidelines


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class SyncGuidelinesTests(unittest.TestCase):
    def test_sync_copies_missing_and_drifted_and_skips_ruleless_plugins(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root / "plugins/alpha/rules/AGENTS.md", "# Alpha rules\n")
            _write(root / "plugins/beta/rules/AGENTS.md", "# Beta v2\n")
            _write(root / "plugins/beta/guidelines/AGENTS.md", "# Beta v1\n")
            _write(root / "plugins/gamma/rules/AGENTS.md", "# Gamma\n")
            _write(root / "plugins/gamma/guidelines/AGENTS.md", "# Gamma\n")
            _write(root / "plugins/empty-plugin/plugin.json", '{"name": "empty-plugin"}\n')

            statuses = sync_guidelines.sync_or_check(root, check_only=False)
            by_name = {s.plugin_name: s.state for s in statuses}

            self.assertEqual(
                by_name,
                {"alpha": "synced", "beta": "synced", "gamma": "in_sync"},
            )
            self.assertEqual(
                (root / "plugins/alpha/guidelines/AGENTS.md").read_text(encoding="utf-8"),
                "# Alpha rules\n",
            )
            self.assertEqual(
                (root / "plugins/beta/guidelines/AGENTS.md").read_text(encoding="utf-8"),
                "# Beta v2\n",
            )
            self.assertFalse((root / "plugins/empty-plugin/guidelines").exists())

    def test_check_reports_missing_drifted_and_oversized_without_mutating(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root / "plugins/a-ok/rules/AGENTS.md", "ok\n")
            _write(root / "plugins/a-ok/guidelines/AGENTS.md", "ok\n")
            _write(root / "plugins/b-missing/rules/AGENTS.md", "new\n")
            _write(root / "plugins/c-drifted/rules/AGENTS.md", "new\n")
            _write(root / "plugins/c-drifted/guidelines/AGENTS.md", "old\n")
            _write(root / "plugins/d-huge/rules/AGENTS.md", "x" * 100)
            _write(root / "plugins/d-huge/guidelines/AGENTS.md", "x" * 100)

            statuses = sync_guidelines.sync_or_check(root, check_only=True, max_rule_bytes=50)
            by_name = {s.plugin_name: s.state for s in statuses}

            self.assertEqual(
                by_name,
                {
                    "a-ok": "in_sync",
                    "b-missing": "missing",
                    "c-drifted": "drifted",
                    "d-huge": "oversized",
                },
            )
            self.assertFalse((root / "plugins/b-missing/guidelines/AGENTS.md").exists())
            self.assertEqual(
                (root / "plugins/c-drifted/guidelines/AGENTS.md").read_text(encoding="utf-8"),
                "old\n",
            )

    def test_cli_exit_codes_for_check_and_sync(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root / "plugins/demo/rules/AGENTS.md", "# Demo\n")

            buf = io.StringIO()
            with redirect_stdout(buf):
                check_before = sync_guidelines.main(["--root", str(root), "--check"])
            self.assertEqual(check_before, 1)
            self.assertIn("missing", buf.getvalue())

            buf = io.StringIO()
            with redirect_stdout(buf):
                sync_rc = sync_guidelines.main(["--root", str(root)])
            self.assertEqual(sync_rc, 0)
            self.assertIn("SYNC", buf.getvalue())

            buf = io.StringIO()
            with redirect_stdout(buf):
                check_after = sync_guidelines.main(["--root", str(root), "--check"])
            self.assertEqual(check_after, 0)
            self.assertIn("OK", buf.getvalue())

    def test_cli_fails_when_plugins_dir_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            err = io.StringIO()
            with redirect_stderr(err):
                rc = sync_guidelines.main(["--root", tmp, "--check"])
            self.assertEqual(rc, 1)
            self.assertIn("plugins directory not found", err.getvalue())


if __name__ == "__main__":
    unittest.main()
