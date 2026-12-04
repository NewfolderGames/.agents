#!/usr/bin/env python3
"""End-to-end tests for docs.toml discovery, doctor, sync, check, security, and benchmarks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from scout import cli
from scout.commands import run_check, run_doctor, run_prescan, run_sync
from scout.config_security import ScoutTimeoutError, ScoutUsageError, load_docs_config
from scout.render import render_entrypoints_markdown, sanitize_untrusted_text
from test_scout_helpers import _git, _init_git_repo, _write_files, build_synthetic_repo


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "scout_prescan.py"), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )


class ScoutCommandsTests(unittest.TestCase):
    def test_docs_toml_discovery_collisions_and_security_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "cfg-repo"
            repo.mkdir()
            _init_git_repo(repo)
            _write_files(
                repo,
                {
                    "vendor_docs/docs.toml": "[book]\ntitle = \"Unrelated\"\n",
                    "docs/docs.toml": "[project_scout]\nschema_version = 1\n",
                    "src/main.py": "def main():\n    pass\n",
                },
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            # Unrelated docs.toml ignored; docs/docs.toml discovered.
            cfg = load_docs_config(repo, ["vendor_docs/docs.toml", "docs/docs.toml", "src/main.py"])
            self.assertIsNotNone(cfg)
            assert cfg is not None
            self.assertEqual(cfg.config_path, "docs/docs.toml")
            self.assertEqual(cfg.docs_dir, "docs")

            # Multiple [project_scout] manifests fail with exit 2 unless --config is passed.
            _write_files(repo, {"res/docs/docs.toml": "[project_scout]\nschema_version = 1\n"})
            with self.assertRaises(ScoutUsageError):
                load_docs_config(
                    repo,
                    ["vendor_docs/docs.toml", "docs/docs.toml", "res/docs/docs.toml"],
                )
            proc_ambig = _run_cli("sync", "--repo", str(repo))
            self.assertEqual(proc_ambig.returncode, 2)

            # Explicit --config resolves ambiguity cleanly.
            proc_override = _run_cli(
                "sync", "--repo", str(repo), "--config", "res/docs/docs.toml"
            )
            self.assertEqual(proc_override.returncode, 0, proc_override.stderr)
            self.assertTrue((repo / "res/docs/_generated/snapshot.md").is_file())

            # Repo-root docs.toml with [project_scout] is rejected (exit 2).
            _write_files(repo, {"docs.toml": "[project_scout]\nschema_version = 1\n"})
            proc_root = _run_cli("sync", "--repo", str(repo), "--config", "docs.toml")
            self.assertEqual(proc_root.returncode, 2)

            # Symlinked docs directory is rejected (exit 2).
            outside_dir = Path(tmp) / "outside_docs"
            outside_dir.mkdir()
            (outside_dir / "docs.toml").write_text(
                "[project_scout]\nschema_version = 1\n", encoding="utf-8"
            )
            (repo / "linked_docs").symlink_to(outside_dir)
            proc_sym = _run_cli(
                "sync", "--repo", str(repo), "--config", "linked_docs/docs.toml"
            )
            self.assertEqual(proc_sym.returncode, 2)

    def test_zero_git_writes_including_git_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            origin = base / "origin-repo"
            origin.mkdir()
            _init_git_repo(origin)
            _write_files(
                origin,
                {
                    "res/docs/docs.toml": "[project_scout]\nschema_version = 1\n",
                    "res/docs/README.md": "# Worktree Test\n",
                    "src/app.ts": "export function main() {}\n",
                },
            )
            _git(origin, "add", ".")
            _git(origin, "commit", "-m", "feat: init")

            worktree = base / "wt-branch"
            _git(origin, "worktree", "add", "-b", "feature/wt", str(worktree))
            self.assertTrue((worktree / ".git").is_file())
            git_file_before = (worktree / ".git").read_bytes()

            proc_sync = _run_cli("sync", "--repo", str(worktree))
            self.assertEqual(proc_sync.returncode, 0, proc_sync.stderr)
            proc_check = _run_cli("check", "--repo", str(worktree))
            self.assertEqual(proc_check.returncode, 0, proc_check.stderr)
            self.assertEqual((worktree / ".git").read_bytes(), git_file_before)
            self.assertFalse((origin / ".git" / "scout").exists())

    def test_doctor_secret_blindness_nested_env_and_strict_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "doctor-repo"
            repo.mkdir()
            _init_git_repo(repo)
            sentinel = "ULTRA_SECRET_SENTINEL_99887766"
            malformed = "MALFORMED_LINE_SECRET_TOKEN_XYZ"
            _write_files(
                repo,
                {
                    ".env.example": "DATABASE_URL=postgres://example\nAPI_KEY=placeholder\n",
                    "services/api/.env.example": "SERVICE_TOKEN=placeholder\n",
                    ".python-version": "3.12\n",
                    ".java-version": "21\n",
                },
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "chore: add env templates and pins")

            # Write untracked local .env files with sentinel secrets and malformed lines.
            _write_files(
                repo,
                {
                    ".env": f"export DATABASE_URL={sentinel}\n{malformed}\n",
                    "services/api/.env": f"SERVICE_TOKEN={sentinel}\n",
                },
            )

            proc = _run_cli("doctor", "--repo", str(repo))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            combined = proc.stdout + proc.stderr
            self.assertNotIn(sentinel, combined)
            self.assertNotIn(malformed, combined)
            self.assertIn("`DATABASE_URL`: SET", proc.stdout)
            self.assertIn("`API_KEY`: MISSING", proc.stdout)
            self.assertIn("`SERVICE_TOKEN`: SET", proc.stdout)

            # Strict mode returns exit 4 when API_KEY is MISSING.
            proc_strict = _run_cli("doctor", "--repo", str(repo), "--strict")
            self.assertEqual(proc_strict.returncode, 4)
            self.assertNotIn(sentinel, proc_strict.stdout + proc_strict.stderr)

            # Verify stderr version parsing (e.g. java -version writing to stderr).
            real_run = subprocess.run

            def _selective_run(cmd, *args, **kwargs):
                if cmd and cmd[0] == "java":
                    return subprocess.CompletedProcess(
                        args=cmd,
                        returncode=0,
                        stdout="",
                        stderr='openjdk version "21.0.2" 2024-01-16\n',
                    )
                return real_run(cmd, *args, **kwargs)

            with mock.patch("scout.commands.subprocess.run", side_effect=_selective_run):
                report, _ = run_doctor(repo, is_git=True, strict=False)
                java_items = [r for r in report.runtime_checks if r.tool == "java"]
                self.assertEqual(len(java_items), 1)
                self.assertTrue(java_items[0].found)
                self.assertIn('openjdk version "21.0.2"', java_items[0].local_version)

    def test_sync_determinism_caps_sanitization_and_run_config_redaction(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "sync-repo"
            repo.mkdir()
            _init_git_repo(repo)
            run_xml = (
                '<component name="ProjectRunConfigurationManager">\n'
                '  <configuration name="API Dev" type="NodeJSConfigurationType">\n'
                '    <option name="WORKING_DIRECTORY" value="$PROJECT_DIR$/api" />\n'
                '    <option name="SCRIPT_NAME" value="server.ts" />\n'
                '    <option name="PROGRAM_PARAMETERS" value="--port 3000 --api-token=SECRET_ARG_1 '
                '--db-password SECRET_ARG_2 -Dauth.secret=SECRET_ARG_3" />\n'
                "    <envs>\n"
                '      <env name="PORT" value="3000" />\n'
                '      <env name="JWT_SECRET" value="SUPER_SECRET_ENV_VALUE" />\n'
                "    </envs>\n"
                "  </configuration>\n"
                "</component>\n"
            )
            files = {
                "res/docs/docs.toml": "[project_scout]\nschema_version = 1\n",
                "res/docs/README.md": "# Sync Repo\n",
                ".idea/runConfigurations/API_Dev.xml": run_xml,
                "src/routes.ts": (
                    "/** Handles ```injected fence``` safely. */\n"
                    + "\n".join(
                        f"router.get('/v1/r{idx}', h{idx});" for idx in range(265)
                    )
                    + "\n"
                ),
            }
            _write_files(repo, files)
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "feat: add routes and run config")

            report1, code1 = run_sync(repo, is_git=True)
            self.assertEqual(code1, 0)
            self.assertGreaterEqual(report1.provenance.env_values_redacted_count, 5)

            snap_path = repo / "res/docs/_generated/snapshot.md"
            ep_path = repo / "res/docs/_generated/entrypoints.md"
            snap_1 = snap_path.read_bytes()
            ep_1 = ep_path.read_bytes()

            # Repeat sync must be byte-identical (SHA-256).
            report2, code2 = run_sync(repo, is_git=True)
            self.assertEqual(code2, 0)
            self.assertEqual(
                hashlib.sha256(snap_1).hexdigest(),
                hashlib.sha256(snap_path.read_bytes()).hexdigest(),
            )
            self.assertEqual(
                hashlib.sha256(ep_1).hexdigest(),
                hashlib.sha256(ep_path.read_bytes()).hexdigest(),
            )

            snap_text = snap_1.decode("utf-8")
            ep_text = ep_1.decode("utf-8")
            self.assertIn("<!-- AUTO-GENERATED — DO NOT EDIT -->", snap_text)
            self.assertIn("JWT_SECRET", snap_text)
            self.assertNotIn("SUPER_SECRET_ENV_VALUE", snap_text)
            self.assertNotIn("SECRET_ARG_1", snap_text)
            self.assertNotIn("SECRET_ARG_2", snap_text)
            self.assertNotIn("SECRET_ARG_3", snap_text)

            # Verify 250-row and 32 KB caps plus fence sanitization.
            self.assertLessEqual(len(ep_1), 32 * 1024)
            self.assertIn("Truncated to 250 of 265", ep_text)
            self.assertNotIn("```", sanitize_untrusted_text("test ```fence``` value"))

    def test_check_links_git_drift_shallow_warning_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "check-repo"
            repo.mkdir()
            _init_git_repo(repo)
            _write_files(
                repo,
                {
                    "res/docs/docs.toml": "[project_scout]\nschema_version = 1\n",
                    "res/docs/README.md": (
                        "# Repo\n"
                        "- [Subpage](./capabilities/items.md#heading)\n"
                        "- [Source](../../src/app.py)\n"
                        "```md\n[Ignored](./does-not-exist-in-code-block.md)\n```\n"
                    ),
                    "res/docs/capabilities/items.md": "# Items\nSee [README](../README.md).\n",
                    "src/app.py": "def run():\n    return 1\n",
                },
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "docs: initial living map")

            # Immediately after committing docs: zero drift, zero broken links -> exit 0.
            report_clean, code_clean = run_check(repo, is_git=True)
            self.assertEqual(code_clean, 0)
            self.assertEqual(report_clean.broken_links, [])
            self.assertEqual(report_clean.drift.changed_files, [])

            # Untracked link target passes on-disk check, fails --tracked-only check.
            _write_files(repo, {"res/docs/draft.md": "# Draft\n"})
            _write_files(
                repo,
                {
                    "res/docs/capabilities/items.md": (
                        "# Items\nSee [README](../README.md) and [Draft](../draft.md).\n"
                    )
                },
            )
            _, code_disk = run_check(repo, is_git=True, tracked_only=False)
            self.assertEqual(code_disk, 0)
            report_tracked, code_tracked = run_check(repo, is_git=True, tracked_only=True)
            self.assertEqual(code_tracked, 4)
            self.assertEqual(len(report_tracked.broken_links), 1)

            # Fix items.md and commit code-only change -> Git drift triggers exit 4, --warn-only -> exit 0.
            _write_files(repo, {"res/docs/capabilities/items.md": "# Items\nSee [README](../README.md).\n"})
            _write_files(repo, {"src/app.py": "def run():\n    return 2\n"})
            _git(repo, "add", "src/app.py")
            _git(repo, "commit", "-m", "feat: update app behavior")

            report_drift, code_drift = run_check(repo, is_git=True)
            self.assertEqual(code_drift, 4)
            self.assertEqual(report_drift.drift.changed_files, ["M src/app.py"])

            _, code_warn = run_check(repo, is_git=True, warn_only=True)
            self.assertEqual(code_warn, 0)

            # Verify _generated/ excluded from recency ranking.
            run_sync(repo, is_git=True)
            _git(repo, "add", "res/docs/_generated")
            _git(repo, "commit", "-m", "chore: sync generated docs")
            ir_after = run_prescan(repo, is_git=True)
            self.assertFalse(
                any(p.startswith("res/docs/_generated/") for p in ir_after.recent_files)
            )

            # Shallow clone warning (exit 0 when links valid).
            shallow = base / "shallow-clone"
            _git(base, "clone", "--depth=1", f"file://{repo}", str(shallow))
            report_shallow, code_shallow = run_check(shallow, is_git=True)
            self.assertEqual(code_shallow, 0)
            self.assertEqual(report_shallow.drift.status, "shallow_history")

            # Exit code 3 on malformed XML run config.
            _write_files(repo, {".idea/runConfigurations/Broken.xml": "<configuration><unclosed>"})
            _git(repo, "add", ".idea/runConfigurations/Broken.xml")
            _git(repo, "commit", "-m", "test: broken xml")
            proc_xml = _run_cli("prescan", "--repo", str(repo))
            self.assertEqual(proc_xml.returncode, 3)

            # Exit code 5 on subprocess timeout.
            with mock.patch(
                "scout.cli.resolve_repo_root",
                side_effect=ScoutTimeoutError("simulated timeout"),
            ):
                self.assertEqual(cli.main(["prescan", "--repo", str(repo)]), 5)

    def test_500_file_synthetic_performance_benchmark(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = build_synthetic_repo(Path(tmp) / "bench-500", file_count=500)

            t0 = time.perf_counter()
            ir = run_prescan(repo, is_git=True)
            prescan_ms = (time.perf_counter() - t0) * 1000
            self.assertGreaterEqual(ir.inventory.total_files, 500)
            self.assertLess(prescan_ms, 3000.0, f"prescan took {prescan_ms:.1f}ms")

            t1 = time.perf_counter()
            _, sync_code = run_sync(repo, is_git=True)
            sync_ms = (time.perf_counter() - t1) * 1000
            self.assertEqual(sync_code, 0)
            self.assertLess(sync_ms, 3000.0, f"sync took {sync_ms:.1f}ms")

            t2 = time.perf_counter()
            _, check_code = run_check(repo, is_git=True)
            check_ms = (time.perf_counter() - t2) * 1000
            self.assertEqual(check_code, 0)
            self.assertLess(check_ms, 1000.0, f"check took {check_ms:.1f}ms")


if __name__ == "__main__":
    unittest.main()
