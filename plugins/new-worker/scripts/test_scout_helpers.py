#!/usr/bin/env python3
"""Shared Git fixture and synthetic repository builders for scout unit tests."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Dict


def _git(repo: Path, *args: str) -> str:
    """Run git inside repo and return stdout, raising on failure."""
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )
    return proc.stdout


def _init_git_repo(repo: Path) -> None:
    """Initialize a Git repository with deterministic local test identity."""
    _git(repo, "init")
    _git(repo, "config", "user.name", "Test Author")
    _git(repo, "config", "user.email", "test@example.com")


def _write_files(repo: Path, files: Dict[str, str]) -> None:
    """Write a mapping of relative paths to UTF-8 text files inside repo."""
    for rel, content in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def build_synthetic_repo(root: Path, file_count: int = 500) -> Path:
    """Create a deterministic Git repository mixing TypeScript and C# source files.

    Includes an opted-in res/docs/docs.toml manifest, authored Markdown docs,
    manifests, and both HTTP routes and Unity/C# lifecycle symbols for
    performance and determinism benchmarks.
    """
    root.mkdir(parents=True, exist_ok=True)
    _init_git_repo(root)

    files: Dict[str, str] = {
        "README.md": "# Synthetic Benchmark Repo\n\nMixed TypeScript and C# workspace.\n",
        "package.json": json.dumps(
            {
                "name": "synthetic-bench",
                "version": "1.0.0",
                "scripts": {"build": "tsc", "test": "vitest"},
            }
        ),
        "Game.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"><PropertyGroup><TargetFramework>net8.0</TargetFramework></PropertyGroup></Project>\n",
        ".env.example": "API_BASE_URL=http://localhost:3000 # API host\n",
        "res/docs/docs.toml": "[project_scout]\nschema_version = 1\noptional_slices = [\"decisions\"]\nexclude_paths = []\n",
        "res/docs/README.md": (
            "# Synthetic Repo\n\n"
            "See [Runbook](./00-runbook.md) and [Snapshot](./_generated/snapshot.md).\n"
        ),
        "res/docs/00-runbook.md": "# Runbook\n\nSee [README](../../README.md).\n",
    }

    half = file_count // 2
    for idx in range(half):
        files[f"web/src/handlers/item_{idx:03d}.ts"] = (
            f"/** Handles store item {idx}. @param id Item id. */\n"
            f"export function handleItem{idx}(id: string) {{ return id; }}\n"
            + (
                f"router.get('/v1/items/{idx}', handleItem{idx});\n"
                if idx < 40
                else ""
            )
        )

    for idx in range(file_count - half):
        files[f"game/Scripts/Entity_{idx:03d}.cs"] = (
            f"/// <summary>Controls entity {idx} behavior.</summary>\n"
            f"public class Entity{idx}"
            + (" : MonoBehaviour" if idx < 40 else "")
            + f" {{\n    public void Tick{idx}() {{}}\n}}\n"
        )

    _write_files(root, files)
    _git(root, "add", ".")
    _git(root, "commit", "-m", "feat: initialize synthetic benchmark repository")
    return root
