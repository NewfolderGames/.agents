#!/usr/bin/env python3
"""Backward-compatibility and security regression tests for scout_prescan.py."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import scout_prescan
from test_scout_helpers import _git, _init_git_repo, _write_files


class ScoutPrescanTests(unittest.TestCase):
    def test_secret_exclusion_keeps_templates_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "secret-repo"
            repo.mkdir()
            _init_git_repo(repo)
            _write_files(
                repo,
                {
                    "README.md": "# Secret Repo\n",
                    ".env.example": "PORT=3000\n",
                    ".env": "SECRET=do-not-leak\n",
                    ".env.local": "SECRET=local-leak\n",
                    ".envrc": "export SECRET=direnv-leak\n",
                    "appsettings.json": '{"Logging": {"LogLevel": {"Default": "Information"}}}\n',
                    "appsettings.example.json": '{"ConnectionStrings": {"Db": "example"}}\n',
                    "appsettings.Production.json": '{"ConnectionStrings": {"Db": "prod-secret"}}\n',
                    "secrets.json": '{"apiKey": "secret-val"}\n',
                    "local.properties": "sdk.dir=/secret/path\n",
                    "certs/tls.pem": "PRIVATE KEY DATA\n",
                    "certs/app.keystore": "KEYSTORE DATA\n",
                    "certs/key.p8": "APNS KEY DATA\n",
                    "keys/id_rsa": "RSA PRIVATE KEY\n",
                    ".npmrc": "//registry.npmjs.org/:_authToken=secret\n",
                    "config/service-account-prod.json": '{"private_key": "secret"}\n',
                    ".aws/credentials": "[default]\naws_secret_access_key=secret\n",
                    "src/app.py": "def run() -> int:\n    return 1\n",
                },
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "feat: add sample files")

            result = scout_prescan.run_prescan(repo, is_git=True)
            digest = scout_prescan.render_digest_markdown(result, 12000)

            inventory, _ = scout_prescan.collect_inventory(repo, is_git=True)
            self.assertIn(".env.example", inventory)
            self.assertIn("appsettings.json", inventory)
            self.assertIn("appsettings.example.json", inventory)
            self.assertIn("src/app.py", inventory)

            excluded = (
                ".env",
                ".env.local",
                ".envrc",
                "appsettings.Production.json",
                "secrets.json",
                "local.properties",
                "certs/tls.pem",
                "certs/app.keystore",
                "certs/key.p8",
                "keys/id_rsa",
                ".npmrc",
                "config/service-account-prod.json",
                ".aws/credentials",
            )
            assigned_all = [
                f for sub in result.subsystems for f in sub.representative_files
            ]
            digest_without_templates = digest.replace(".env.example", "")
            for secret_path in excluded:
                self.assertNotIn(secret_path, inventory)
                self.assertNotIn(secret_path, assigned_all)
                self.assertNotIn(secret_path, digest_without_templates)
            self.assertNotIn("do-not-leak", digest)
            self.assertNotIn("prod-secret", digest)
            self.assertNotIn("aws_secret_access_key", digest)
            self.assertGreaterEqual(result.provenance.secrets_skipped_count, len(excluded))

    def test_out_guard_rejects_in_repo_and_allows_external(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "repo"
            external_dir = base / "external"
            repo.mkdir()
            external_dir.mkdir()
            _init_git_repo(repo)
            _write_files(repo, {"src/main.py": "print('ok')\n"})
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            in_repo_out = repo / "scout-out.md"
            proc_fail = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_DIR / "scout_prescan.py"),
                    "--repo",
                    str(repo),
                    "--out",
                    str(in_repo_out),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(proc_fail.returncode, 2)
            self.assertFalse(in_repo_out.exists())

            ext_out = external_dir / "prescan.md"
            proc_ok = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_DIR / "scout_prescan.py"),
                    "--repo",
                    str(repo),
                    "--out",
                    str(ext_out),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(proc_ok.returncode, 0, proc_ok.stderr)
            self.assertTrue(ext_out.is_file())
            self.assertIn("## Shared Repo Digest", ext_out.read_text(encoding="utf-8"))

    def test_small_repo_builds_subsystem_samples(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "small-repo"
            repo.mkdir()
            _init_git_repo(repo)
            files = {
                "README.md": "# Small Repo\n\nSimple service.\n",
                "pyproject.toml": '[project]\nname = "small-repo"\nversion = "0.1.0"\n',
                "tests/test_core.py": "def test_ok():\n    assert True\n",
            }
            for idx in range(7):
                files[f"src/mod_{idx}.py"] = f"def fn_{idx}() -> int:\n    return {idx}\n"
            _write_files(repo, files)
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "feat: initialize small repo")

            result = scout_prescan.run_prescan(repo, is_git=True)
            self.assertEqual(result.schema_version, 2)
            self.assertEqual(len(result.subsystems), 1)
            self.assertTrue(result.subsystems[0].representative_files)
            self.assertTrue(result.git.is_git)
            self.assertTrue(result.conventions.commit_subjects)
            self.assertIn("feat: initialize small repo", result.conventions.commit_subjects[0])

    def test_monorepo_detects_workspaces_and_shared_skeletons(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "mono"
            repo.mkdir()
            _init_git_repo(repo)

            files = {
                "package.json": json.dumps(
                    {
                        "name": "mono",
                        "private": True,
                        "workspaces": ["apps/*", "services/*", "packages/*"],
                        "scripts": {"test": "pnpm -r test"},
                    }
                ),
            }
            for idx in range(18):
                files[f"apps/web/src/page_{idx}.ts"] = f"export function page{idx}() {{ return {idx}; }}\n"
                files[f"services/api/src/route_{idx}.ts"] = f"export function route{idx}() {{ return {idx}; }}\n"
                files[f"packages/shared/src/model_{idx}.ts"] = (
                    f"export interface SharedModel{idx} {{\n  id: string;\n}}\n"
                    f"export function buildModel{idx}(id: string) {{ return {{ id }}; }}\n"
                )
            files["apps/web/src/page_0.test.ts"] = "test('page0', () => {});\n"
            files["services/api/src/route_0.test.ts"] = "test('route0', () => {});\n"
            _write_files(repo, files)
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "chore: scaffold monorepo")

            result = scout_prescan.run_prescan(repo, is_git=True)
            self.assertGreaterEqual(len(result.subsystems), 3)

            skeleton_paths = [s.path for s in result.shared_skeletons]
            self.assertTrue(any(p.startswith("packages/shared/") for p in skeleton_paths))
            digest = scout_prescan.render_digest_markdown(result, 12000)
            self.assertIn("### Shared Symbol Index", digest)
            self.assertIn("export interface SharedModel", digest)

            seen_files: set[str] = set()
            seen_prefixes: set[str] = set()
            for sub in result.subsystems:
                for path in sub.representative_files:
                    self.assertNotIn(path, seen_files)
                    seen_files.add(path)
                for pref in sub.prefixes:
                    self.assertNotIn(pref, seen_prefixes)
                    seen_prefixes.add(pref)

    def test_large_single_package_selects_concern_fanout_without_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "single-pkg"
            repo.mkdir()
            _init_git_repo(repo)
            files = {"package.json": '{"name": "single-pkg", "version": "1.0.0"}'}
            for idx in range(95):
                files[f"src/module_{idx:03d}.ts"] = f"export const val{idx} = {idx};\n"
            for idx in range(35):
                files[f"tests/module_{idx:03d}.test.ts"] = f"test('m{idx}', () => {{}});\n"
            _write_files(repo, files)
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "feat: add core modules and tests")

            result = scout_prescan.run_prescan(repo, is_git=True)
            all_reps = [f for sub in result.subsystems for f in sub.representative_files]
            self.assertEqual(len(all_reps), len(set(all_reps)))
            self.assertTrue(any(p.startswith("src/") for p in all_reps))
            self.assertTrue(any(p.startswith("tests/") for p in all_reps))

            # Verify legacy CLI flags remain accepted cleanly.
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_DIR / "scout_prescan.py"),
                    "--repo",
                    str(repo),
                    "--fanout-threshold",
                    "100",
                    "--max-workers",
                    "3",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("## Subsystem Sample Plan", proc.stdout)

    def test_scope_narrowing_switches_monorepo_to_single_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "scoped-mono"
            repo.mkdir()
            _init_git_repo(repo)
            files = {"package.json": '{"workspaces": ["apps/*", "services/*", "packages/*"]}'}
            for idx in range(20):
                files[f"apps/web/src/view_{idx}.ts"] = f"export const view{idx} = {idx};\n"
                files[f"services/api/src/svc_{idx}.ts"] = f"export const svc{idx} = {idx};\n"
                files[f"packages/shared/src/lib_{idx}.ts"] = f"export const lib{idx} = {idx};\n"
            _write_files(repo, files)
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "feat: add workspaces")

            result = scout_prescan.run_prescan(repo, is_git=True, scope="apps/web")
            self.assertEqual(len(result.subsystems), 1)
            assigned = result.subsystems[0].representative_files
            self.assertTrue(assigned)
            self.assertTrue(all(p.startswith("apps/web/") for p in assigned))

    def test_bulk_commit_demotion_ranks_feature_commits_first(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "bulk-repo"
            repo.mkdir()
            _init_git_repo(repo)

            _write_files(
                repo,
                {
                    "src/feature_a.py": "def a() -> int:\n    return 1\n",
                    "src/feature_b.py": "def b() -> int:\n    return 2\n",
                },
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "feat: implement core feature")

            bulk_files = {
                f"src/bulk_{idx:02d}.py": f"VAL_{idx} = {idx}\n" for idx in range(45)
            }
            _write_files(repo, bulk_files)
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "style: bulk reformat 45 files")

            result = scout_prescan.run_prescan(repo, is_git=True, max_recent=60)
            self.assertEqual(result.recent_files[:2], ["src/feature_a.py", "src/feature_b.py"])
            self.assertTrue(result.bulk_commits)
            self.assertIn("bulk reformat 45 files", result.bulk_commits[0])

    def test_non_git_directory_uses_mtime_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "plain-dir"
            repo.mkdir()
            _write_files(
                repo,
                {
                    "src/old.py": "x = 1\n",
                    "src/newer.py": "x = 2\n",
                    "src/newest.py": "x = 3\n",
                },
            )
            os.utime(repo / "src/old.py", (1000, 1000))
            os.utime(repo / "src/newer.py", (2000, 2000))
            os.utime(repo / "src/newest.py", (3000, 3000))

            resolved_root, is_git = scout_prescan.resolve_repo_root(str(repo))
            self.assertFalse(is_git)
            result = scout_prescan.run_prescan(resolved_root, is_git=is_git)
            self.assertFalse(result.git.is_git)
            self.assertEqual(result.git.dirty_summary, "Not a Git repository")
            self.assertEqual(
                result.recent_files,
                ["src/newest.py", "src/newer.py", "src/old.py"],
            )
            self.assertTrue(any("mtime fallback" in g for g in result.gaps))

    def test_digest_byte_budget_caps_markdown_digest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "budget-repo"
            repo.mkdir()
            _init_git_repo(repo)
            _write_files(
                repo,
                {
                    "README.md": "\n".join(f"# Heading {i}\nDetail paragraph {i}." for i in range(40)),
                    "AGENTS.md": "\n".join(f"# Rule {i}\nMandatory rule {i}." for i in range(40)),
                    "CONTRIBUTING.md": "\n".join(f"# Contrib {i}\nStep {i}." for i in range(40)),
                    "ARCHITECTURE.md": "\n".join(f"# Arch {i}\nLayer {i}." for i in range(40)),
                    "package.json": json.dumps(
                        {
                            "name": "budget-repo",
                            "version": "1.0.0",
                            "scripts": {f"task-{i}": f"echo running task {i}" for i in range(20)},
                        }
                    ),
                    ".editorconfig": "\n".join(f"key_{i} = value_{i}" for i in range(30)),
                    "src/main.py": "def main():\n    pass\n",
                },
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "docs: add large guides and configs")
            for idx in range(10):
                _write_files(repo, {f"src/mod_{idx}.py": f"VALUE = {idx}\n"})
                _git(repo, "add", ".")
                _git(repo, "commit", "-m", f"feat: add module {idx} with detailed commit subject")

            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_DIR / "scout_prescan.py"),
                    "--repo",
                    str(repo),
                    "--max-digest-bytes",
                    "1500",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            digest_section, _, plan_section = proc.stdout.partition("\n\n## Subsystem Sample Plan")
            self.assertTrue(plan_section)
            self.assertLessEqual(len(digest_section.encode("utf-8")), 1500)
            self.assertIn("[digest truncated to byte budget]", digest_section)

    def test_symlink_escape_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            outside = base / "outside-secret.txt"
            outside.write_text("TOP_SECRET_EXTERNAL_DATA\n", encoding="utf-8")

            repo = base / "symlink-repo"
            repo.mkdir()
            _init_git_repo(repo)
            _write_files(repo, {"src/ok.py": "def ok() -> int:\n    return 1\n"})
            escape_link = repo / "src" / "escape.py"
            escape_link.symlink_to(outside)

            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "feat: add symlink")

            self.assertFalse(scout_prescan.is_safe_repo_file(repo, "src/escape.py"))
            inventory, _ = scout_prescan.collect_inventory(repo, is_git=True)
            self.assertIn("src/ok.py", inventory)
            self.assertNotIn("src/escape.py", inventory)


if __name__ == "__main__":
    unittest.main()
