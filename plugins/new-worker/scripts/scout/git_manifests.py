"""Read-only Git state, drift baseline, manifests, .env templates, and run configs."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import fnmatch
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
import xml.etree.ElementTree as ET

from scout.config_security import (
    ALLOWED_ENV_TEMPLATES,
    LANGUAGE_BY_EXTENSION,
    ScoutTimeoutError,
    ScoutUsageError,
    has_dotnet_or_engine_markers,
    is_code_file,
    is_excluded_by_config,
    is_lockfile,
    is_noise_path,
    is_safe_repo_file,
    is_secret_path,
    normalize_rel_path,
    redact_run_config_args,
    redact_run_config_env,
    safe_read_text,
)

GUIDE_EXACT_PATHS = (
    "AGENTS.md",
    "rules/AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "README.md",
    "CONTRIBUTING.md",
    "ARCHITECTURE.md",
    ".github/copilot-instructions.md",
)

MANIFEST_EXACT_BASENAMES = frozenset(
    {
        "package.json",
        "pnpm-workspace.yaml",
        "Cargo.toml",
        "go.mod",
        "pyproject.toml",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "settings.gradle",
        "settings.gradle.kts",
        "plugin.json",
        "Makefile",
        "justfile",
        "Directory.Build.props",
        "global.json",
        "project.godot",
        "Dockerfile",
    }
)

MANIFEST_GLOB_PATTERNS = (
    "*.sln",
    "*.slnx",
    "*.csproj",
    "*.asmdef",
    "docker-compose*.yml",
    "docker-compose*.yaml",
    "Dockerfile.*",
)

MANIFEST_EXACT_SUFFIX_PATHS = (
    "Packages/manifest.json",
    "ProjectSettings/ProjectVersion.txt",
)

RUNTIME_PIN_BASENAMES = frozenset(
    {
        ".nvmrc",
        ".node-version",
        "rust-toolchain.toml",
        "global.json",
        ".go-version",
        ".java-version",
        ".python-version",
        ".tool-versions",
        ".sdkmanrc",
    }
)

FORMATTER_PATTERNS = (
    ".editorconfig",
    ".prettierrc",
    ".prettierrc.*",
    "prettier.config.*",
    "eslint.config.*",
    ".eslintrc",
    ".eslintrc.*",
    "biome.json",
    "biome.jsonc",
    "tsconfig.json",
    "rustfmt.toml",
    ".rustfmt.toml",
    "clippy.toml",
    ".clippy.toml",
    ".golangci.yml",
    ".golangci.yaml",
    "ruff.toml",
    ".ruff.toml",
    ".flake8",
    ".clang-format",
    "checkstyle.xml",
    ".pre-commit-config.yaml",
)

BULK_COMMIT_FILE_THRESHOLD = 40
_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_RUN_CONFIG_ARG_OPTION_NAMES = frozenset(
    {
        "PARAMETERS",
        "PROGRAM_PARAMETERS",
        "VM_PARAMETERS",
        "ARGS",
        "ARGUMENTS",
        "COMMAND",
        "SCRIPT_PARAMETERS",
    }
)
_RUN_CONFIG_TARGET_OPTION_NAMES = (
    "SCRIPT_NAME",
    "MAIN_CLASS_NAME",
    "SCRIPT_PATH",
    "PROGRAM",
    "command",
    "package",
    "tasks",
    "MODULE_NAME",
    "PROJECT_PATH",
)


@dataclass
class GitState:
    """Current Git branch, commit SHA, and working-tree cleanliness summary."""

    is_git: bool
    branch: str
    head_sha: str
    dirty_summary: str


@dataclass
class ReferenceExcerpt:
    """Path and bounded text excerpt for a guide, manifest, pin, CI, or formatter file."""

    path: str
    content: str


@dataclass
class ReferencesBundle:
    """Collected reference excerpts and workspace globs discovered from the repository."""

    guides: List[ReferenceExcerpt] = field(default_factory=list)
    manifests: List[ReferenceExcerpt] = field(default_factory=list)
    lockfiles: List[str] = field(default_factory=list)
    runtime_pins: List[ReferenceExcerpt] = field(default_factory=list)
    ci_commands: List[ReferenceExcerpt] = field(default_factory=list)
    formatters: List[ReferenceExcerpt] = field(default_factory=list)
    workspace_globs: List[str] = field(default_factory=list)


@dataclass
class EnvKey:
    """Environment variable key name and optional inline template comment."""

    name: str
    comment: str = ""


@dataclass
class EnvTemplate:
    """Parsed .env template file containing variable names without secret values."""

    path: str
    keys: List[EnvKey] = field(default_factory=list)


@dataclass
class RunConfigEntry:
    """Sanitized tracked IDE run configuration with env key names only."""

    name: str
    type: str
    target: str
    working_dir: str
    env_keys: List[str] = field(default_factory=list)
    source: str = ""


@dataclass
class RecentDiscovery:
    """Recency-ranked repository files with bulk-commit demotion metadata."""

    recent_files: List[str] = field(default_factory=list)
    bulk_commits: List[str] = field(default_factory=list)
    gaps: List[str] = field(default_factory=list)


@dataclass
class GitPatterns:
    """Recent commit subject/body conventions, tags, and documentation co-change rate."""

    commit_subjects: List[str] = field(default_factory=list)
    commit_bodies: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    doc_cochange_summary: str = "Not observed"


@dataclass
class DriftResult:
    """Non-doc Git drift derived from the most recent commit touching <docs_dir>."""

    status: str
    baseline_sha: Optional[str] = None
    commit_count: int = 0
    changed_files: List[str] = field(default_factory=list)
    warning: Optional[str] = None


def run_git(repo_path: Path, args: Sequence[str], timeout: float = 10.0) -> Tuple[int, str]:
    """Run a read-only git command and return (returncode, stdout)."""
    cmd = ["git", "-C", str(repo_path), "-c", "core.quotepath=false", *args]
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ScoutTimeoutError(f"Git command timed out after {timeout}s: {' '.join(args)}") from exc
    except OSError as exc:
        return 1, str(exc)
    return proc.returncode, proc.stdout


def run_git_bytes(
    repo_path: Path, args: Sequence[str], timeout: float = 10.0
) -> Tuple[int, bytes]:
    """Run a read-only git command and return (returncode, raw_stdout_bytes)."""
    cmd = ["git", "-C", str(repo_path), "-c", "core.quotepath=false", *args]
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ScoutTimeoutError(f"Git command timed out after {timeout}s: {' '.join(args)}") from exc
    except OSError:
        return 1, b""
    return proc.returncode, proc.stdout


def resolve_repo_root(raw_repo: str) -> Tuple[Path, bool]:
    """Resolve the repository root directory and detect whether it is a Git repository."""
    candidate = Path(raw_repo).resolve()
    if not candidate.is_dir():
        raise ScoutUsageError(
            f"Repository path does not exist or is not a directory: {candidate}"
        )

    code, out = run_git(candidate, ["rev-parse", "--show-toplevel"])
    if code == 0 and out.strip():
        top = Path(out.strip()).resolve()
        if top.is_dir():
            return top, True
    return candidate, False


def collect_git_state(repo_root: Path, is_git: bool) -> GitState:
    """Collect active Git branch, short SHA, and porcelain status summary."""
    if not is_git:
        return GitState(
            is_git=False,
            branch="N/A",
            head_sha="N/A",
            dirty_summary="Not a Git repository",
        )

    code_branch, out_branch = run_git(repo_root, ["rev-parse", "--abbrev-ref", "HEAD"])
    branch = out_branch.strip() if code_branch == 0 and out_branch.strip() else ""
    if not branch:
        code_sym, out_sym = run_git(repo_root, ["symbolic-ref", "--short", "HEAD"])
        branch = out_sym.strip() if code_sym == 0 and out_sym.strip() else "HEAD"

    code_sha, out_sha = run_git(repo_root, ["rev-parse", "--short", "HEAD"])
    head_sha = out_sha.strip() if code_sha == 0 and out_sha.strip() else "no-commits"

    code_st, out_st = run_git(repo_root, ["status", "--porcelain"])
    if code_st != 0:
        dirty_summary = "unknown"
    elif not out_st.strip():
        dirty_summary = "clean"
    else:
        staged = 0
        modified = 0
        untracked = 0
        for line in out_st.splitlines():
            if len(line) < 2:
                continue
            x_flag, y_flag = line[0], line[1]
            if x_flag == "?" and y_flag == "?":
                untracked += 1
                continue
            if x_flag not in (" ", "?"):
                staged += 1
            if y_flag not in (" ", "?"):
                modified += 1
        dirty_summary = f"{staged} staged, {modified} modified, {untracked} untracked"

    return GitState(
        is_git=True,
        branch=branch,
        head_sha=head_sha,
        dirty_summary=dirty_summary,
    )


def _quick_detect_engine_markers_fs(repo_root: Path) -> bool:
    """Check root and depth-1 entries for C#/.NET/Unity/Godot markers before os.walk."""
    try:
        for entry in repo_root.iterdir():
            name_lower = entry.name.lower()
            if name_lower.endswith((".csproj", ".sln", ".slnx")) or name_lower == "project.godot":
                return True
            if name_lower == "projectsettings" and (entry / "ProjectVersion.txt").is_file():
                return True
            if entry.is_dir() and not entry.is_symlink() and not is_noise_path(entry.name):
                try:
                    for child in entry.iterdir():
                        c_lower = child.name.lower()
                        if c_lower.endswith((".csproj", ".sln", ".slnx")) or c_lower == "project.godot":
                            return True
                except OSError:
                    continue
    except OSError:
        return False
    return False


def collect_inventory_with_stats(
    repo_root: Path,
    is_git: bool,
    exclude_paths: Sequence[str] = (),
) -> Tuple[List[str], List[str], int, bool]:
    """Collect safe inventory, gaps, secrets-skipped count, and engine-marker flag."""
    gaps: List[str] = []
    secrets_skipped = 0

    if is_git:
        code, raw = run_git_bytes(repo_root, ["ls-files", "-z"])
        if code == 0:
            raw_paths = [
                normalize_rel_path(entry.decode("utf-8", errors="replace"))
                for entry in raw.split(b"\x00")
                if entry
            ]
            scoped_engine_noise = has_dotnet_or_engine_markers(raw_paths)
            paths: List[str] = []
            for rel in raw_paths:
                if is_secret_path(rel):
                    secrets_skipped += 1
                    continue
                if exclude_paths and is_excluded_by_config(rel, exclude_paths):
                    continue
                if is_safe_repo_file(repo_root, rel, scoped_engine_noise=scoped_engine_noise):
                    paths.append(rel)
            if not paths:
                gaps.append("Git repository contains zero tracked files.")
            return sorted(set(paths)), gaps, secrets_skipped, scoped_engine_noise
        gaps.append("git ls-files failed; fell back to directory walk.")

    scoped_engine_noise = _quick_detect_engine_markers_fs(repo_root)
    raw_walked: List[str] = []
    for root, dirnames, filenames in os.walk(repo_root, topdown=True, followlinks=False):
        rel_root = Path(root).relative_to(repo_root)
        kept_dirs: List[str] = []
        for dname in sorted(dirnames):
            rel_dir = normalize_rel_path(str(rel_root / dname))
            if is_noise_path(rel_dir, scoped_engine_noise=scoped_engine_noise):
                continue
            if is_secret_path(rel_dir):
                continue
            if exclude_paths and is_excluded_by_config(rel_dir, exclude_paths):
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            rel_file = normalize_rel_path(str(rel_root / fname))
            if is_secret_path(rel_file):
                secrets_skipped += 1
                continue
            if exclude_paths and is_excluded_by_config(rel_file, exclude_paths):
                continue
            raw_walked.append(rel_file)

    if not scoped_engine_noise and has_dotnet_or_engine_markers(raw_walked):
        scoped_engine_noise = True

    paths = [
        rel
        for rel in raw_walked
        if is_safe_repo_file(repo_root, rel, scoped_engine_noise=scoped_engine_noise)
    ]
    return sorted(set(paths)), gaps, secrets_skipped, scoped_engine_noise


def collect_inventory(repo_root: Path, is_git: bool) -> Tuple[List[str], List[str]]:
    """Collect safe repository inventory and non-fatal gaps (legacy 2-tuple signature)."""
    paths, gaps, _, _ = collect_inventory_with_stats(repo_root, is_git)
    return paths, gaps


def summarize_tree(inventory: Sequence[str], max_lines: int = 35) -> List[str]:
    """Summarize file counts across root and top two directory levels."""
    if not inventory:
        return ["(empty repository)"]

    root_files = 0
    bucket_counts: Counter[str] = Counter()
    for rel in inventory:
        parts = rel.split("/")
        if len(parts) == 1:
            root_files += 1
        elif len(parts) == 2:
            bucket_counts[f"{parts[0]}/"] += 1
        else:
            bucket_counts[f"{parts[0]}/{parts[1]}/"] += 1

    lines: List[str] = []
    if root_files > 0:
        lines.append(f"./ ({root_files} root files)")

    sorted_buckets = sorted(bucket_counts.items(), key=lambda item: (-item[1], item[0]))
    remaining_slots = max(1, max_lines - len(lines))
    if len(sorted_buckets) <= remaining_slots:
        for folder, count in sorted_buckets:
            lines.append(f"{folder} ({count} files)")
    else:
        kept = sorted_buckets[: max(1, remaining_slots - 1)]
        for folder, count in kept:
            lines.append(f"{folder} ({count} files)")
        omitted = len(sorted_buckets) - len(kept)
        lines.append(f"... (+{omitted} more directories)")

    return lines


def detect_languages(inventory: Sequence[str]) -> Dict[str, int]:
    """Count source files by programming language sorted by frequency descending."""
    counts: Counter[str] = Counter()
    for rel in inventory:
        if not is_code_file(rel):
            continue
        ext = Path(rel.lower()).suffix
        lang = LANGUAGE_BY_EXTENSION.get(ext)
        if lang:
            counts[lang] += 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def normalize_numstat_path(raw_path: str) -> str:
    """Normalize git --numstat rename formats to the destination relative path."""
    path = raw_path.strip().strip('"')
    if " => " not in path:
        return normalize_rel_path(path)

    if "{" in path and "}" in path:
        resolved = re.sub(r"\{[^{}]*? => ([^{}]*)\}", r"\1", path)
        resolved = re.sub(r"/+", "/", resolved)
        return normalize_rel_path(resolved.strip("/"))

    return normalize_rel_path(path.split(" => ", 1)[1].strip())


def _is_under_prefix(rel_path: str, prefix: Optional[str]) -> bool:
    if not prefix:
        return False
    norm_prefix = normalize_rel_path(prefix).strip("/")
    if not norm_prefix:
        return False
    norm_path = normalize_rel_path(rel_path)
    return norm_path == norm_prefix or norm_path.startswith(norm_prefix + "/")


# Why + How: Bulk-commit demotion in recency-ordered file discovery
#
# Why:
#   Large formatting sweeps or initial imports touch dozens of files at once and
#   would displace recent feature code from the top sample if ranked purely by
#   latest commit timestamp.
#
# How:
#   Each commit from git log --numstat is placed into normal_queue (<= 40 files)
#   or bulk_queue (> 40 files). Final ordering emits deduplicated files from
#   normal_queue first, excludes generated_prefix, and fills remaining slots
#   from bulk_queue.
def collect_recent_files(
    repo_root: Path,
    inventory: Sequence[str],
    is_git: bool,
    max_recent: int = 60,
    generated_prefix: Optional[str] = None,
) -> RecentDiscovery:
    """Rank recently touched files with bulk-commit demotion and mtime fallback."""
    discovery = RecentDiscovery()
    eligible_inventory = [p for p in inventory if not _is_under_prefix(p, generated_prefix)]
    inv_set = set(eligible_inventory)

    if is_git:
        log_args = [
            "log",
            "-n",
            "40",
            "--no-merges",
            "--diff-filter=AMR",
            "--numstat",
            "--pretty=format:__COMMIT__\t%h\t%ad\t%s",
            "--date=short",
        ]
        code, out = run_git(repo_root, log_args)
        if code != 0 or not out.strip():
            fallback_args = [arg for arg in log_args if arg != "--no-merges"]
            code, out = run_git(repo_root, fallback_args)
            if code == 0 and out.strip():
                discovery.gaps.append(
                    "No non-merge commits in recent history; included merge commits for recency discovery."
                )

        if code == 0 and out.strip():
            commits: List[Tuple[str, List[str]]] = []
            current_header = ""
            current_files: List[str] = []

            for raw_line in out.splitlines():
                if raw_line.startswith("__COMMIT__\t"):
                    if current_header:
                        commits.append((current_header, current_files))
                    parts = raw_line.split("\t", 3)
                    sha = parts[1] if len(parts) > 1 else ""
                    date = parts[2] if len(parts) > 2 else ""
                    subj = parts[3] if len(parts) > 3 else ""
                    current_header = f"{sha} ({date}): {subj}"
                    current_files = []
                    continue

                if "\t" not in raw_line:
                    continue
                cols = raw_line.split("\t", 2)
                if len(cols) == 3:
                    current_files.append(normalize_numstat_path(cols[2]))

            if current_header:
                commits.append((current_header, current_files))

            normal_queue: List[str] = []
            bulk_queue: List[str] = []
            for header, files in commits:
                valid_files = [f for f in files if f in inv_set]
                if len(files) > BULK_COMMIT_FILE_THRESHOLD:
                    discovery.bulk_commits.append(f"{header} [{len(files)} files]")
                    bulk_queue.extend(valid_files)
                else:
                    normal_queue.extend(valid_files)

            seen: Set[str] = set()
            for candidate in normal_queue + bulk_queue:
                if candidate in seen:
                    continue
                seen.add(candidate)
                discovery.recent_files.append(candidate)
                if len(discovery.recent_files) >= max_recent:
                    return discovery

            if discovery.recent_files:
                return discovery

    scored: List[Tuple[float, str]] = []
    for rel in eligible_inventory:
        try:
            mtime = (repo_root / rel).stat().st_mtime
        except OSError:
            mtime = 0.0
        scored.append((mtime, rel))

    scored.sort(key=lambda item: (-item[0], item[1]))
    discovery.recent_files = [rel for _, rel in scored[:max_recent]]
    discovery.gaps.append("Used filesystem mtime fallback for recent file discovery.")
    return discovery


def collect_git_patterns(
    repo_root: Path,
    is_git: bool,
    docs_dir: Optional[str] = None,
    generated_prefix: Optional[str] = None,
) -> GitPatterns:
    """Extract recent commit subjects, bodies, version tags, and doc co-change rate."""
    patterns = GitPatterns()
    if not is_git:
        patterns.doc_cochange_summary = "Not a Git repository"
        return patterns

    code_subj, out_subj = run_git(
        repo_root,
        ["log", "-n", "20", "--no-merges", "--pretty=format:%h %ad %s", "--date=short"],
    )
    if code_subj != 0 or not out_subj.strip():
        code_subj, out_subj = run_git(
            repo_root,
            ["log", "-n", "20", "--pretty=format:%h %ad %s", "--date=short"],
        )
    if code_subj == 0 and out_subj.strip():
        patterns.commit_subjects = [line.strip() for line in out_subj.splitlines() if line.strip()]

    code_body, out_body = run_git(
        repo_root,
        ["log", "-n", "10", "--no-merges", "--format=__BODY_START__%n%h %s%n%b__BODY_END__"],
    )
    if code_body == 0 and out_body.strip():
        for block in out_body.split("__BODY_START__"):
            if "__BODY_END__" not in block:
                continue
            inner = block.split("__BODY_END__", 1)[0].strip()
            lines = [line.rstrip() for line in inner.splitlines() if line.strip()]
            if len(lines) >= 2:
                header = lines[0]
                body = " | ".join(lines[1:5])
                patterns.commit_bodies.append(f"{header} -> {body}")
            if len(patterns.commit_bodies) >= 5:
                break

    code_tags, out_tags = run_git(repo_root, ["tag", "--sort=-v:refname"])
    if code_tags == 0 and out_tags.strip():
        patterns.tags = [line.strip() for line in out_tags.splitlines() if line.strip()][:10]

    code_doc, out_doc = run_git(
        repo_root,
        ["log", "-n", "15", "--no-merges", "--name-only", "--pretty=format:__C__%h"],
    )
    if code_doc != 0 or not out_doc.strip():
        code_doc, out_doc = run_git(
            repo_root,
            ["log", "-n", "15", "--name-only", "--pretty=format:__C__%h"],
        )
    if code_doc == 0 and out_doc.strip():
        commit_blocks = [b for b in out_doc.split("__C__") if b.strip()]
        doc_hits = 0
        norm_docs_dir = normalize_rel_path(docs_dir).strip("/") if docs_dir else ""
        for block in commit_blocks:
            files = [
                normalize_rel_path(line.strip())
                for line in block.splitlines()[1:]
                if line.strip()
            ]
            has_authored_doc = False
            for f in files:
                if _is_under_prefix(f, generated_prefix):
                    continue
                if norm_docs_dir and f.startswith(norm_docs_dir + "/") and f.lower().endswith(".md"):
                    has_authored_doc = True
                    break
                if f.startswith("docs/") or f.rsplit("/", 1)[-1].upper().startswith(
                    ("README", "CHANGELOG", "AGENTS.MD")
                ):
                    has_authored_doc = True
                    break
            if has_authored_doc:
                doc_hits += 1
        patterns.doc_cochange_summary = (
            f"{doc_hits} of {len(commit_blocks)} recent commits updated documentation"
        )

    return patterns


def collect_git_drift_since_docs(
    repo_root: Path,
    is_git: bool,
    docs_dir: str,
) -> DriftResult:
    """Compute non-doc code drift since the latest commit touching <docs_dir>/."""
    if not is_git:
        return DriftResult(
            status="non_git_repo",
            warning="non_git_repo: Git history is unavailable; skipped commit drift check.",
        )

    code_shallow, out_shallow = run_git(repo_root, ["rev-parse", "--is-shallow-repository"])
    if code_shallow == 0 and out_shallow.strip().lower() == "true":
        return DriftResult(
            status="shallow_history",
            warning="shallow_history: Shallow Git clone detected; skipped commit drift check.",
        )

    norm_docs_dir = normalize_rel_path(docs_dir).strip("/")
    code_log, out_log = run_git(
        repo_root, ["log", "-1", "--format=%H", "--", f"{norm_docs_dir}/"]
    )
    baseline_sha = out_log.strip() if code_log == 0 else ""
    if not baseline_sha:
        return DriftResult(
            status="no_doc_baseline",
            warning=f"no_doc_baseline: No committed history found under {norm_docs_dir}/ yet.",
        )

    code_cat, _ = run_git(repo_root, ["cat-file", "-e", f"{baseline_sha}^{{commit}}"])
    if code_cat != 0:
        return DriftResult(
            status="shallow_history",
            baseline_sha=baseline_sha,
            warning=f"shallow_history: Baseline commit {baseline_sha[:8]} is unreachable.",
        )

    exclude_spec = f":(exclude){norm_docs_dir}"
    code_diff, out_diff = run_git(
        repo_root,
        ["diff", "--name-status", f"{baseline_sha}..HEAD", "--", ".", exclude_spec],
    )
    if code_diff != 0:
        return DriftResult(
            status="shallow_history",
            baseline_sha=baseline_sha,
            warning=f"shallow_history: Could not diff from baseline {baseline_sha[:8]}.",
        )

    changed_files: List[str] = []
    for raw_line in out_diff.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            status_code = parts[0]
            target_path = normalize_rel_path(parts[-1])
            changed_files.append(f"{status_code} {target_path}")

    code_cnt, out_cnt = run_git(
        repo_root,
        ["rev-list", "--count", f"{baseline_sha}..HEAD", "--", ".", exclude_spec],
    )
    commit_count = int(out_cnt.strip()) if code_cnt == 0 and out_cnt.strip().isdigit() else 0

    return DriftResult(
        status="ok",
        baseline_sha=baseline_sha,
        commit_count=commit_count,
        changed_files=changed_files,
    )


def _compact_guide_excerpt(text: str, max_chars: int = 500) -> str:
    kept: List[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#") or len(kept) < 6:
            kept.append(raw_line.rstrip())
        if sum(len(item) + 1 for item in kept) >= max_chars:
            break
    joined = "\n".join(kept).strip()
    if len(joined) > max_chars:
        return joined[: max_chars - 3].rstrip() + "..."
    return joined


def _compact_nonempty_lines(text: str, max_lines: int = 25, max_chars: int = 450) -> str:
    kept: List[str] = []
    for raw_line in text.splitlines():
        if not raw_line.strip():
            continue
        kept.append(raw_line.rstrip())
        if len(kept) >= max_lines or sum(len(x) + 1 for x in kept) >= max_chars:
            break
    joined = "\n".join(kept).strip()
    if len(joined) > max_chars:
        return joined[: max_chars - 3].rstrip() + "..."
    return joined


def _extract_package_json(text: str, workspace_globs: List[str]) -> str:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text[:450].strip()

    if not isinstance(data, dict):
        return text[:450].strip()

    summary: Dict[str, Any] = {}
    for key in ("name", "version", "type", "packageManager", "engines"):
        if key in data:
            summary[key] = data[key]

    workspaces = data.get("workspaces")
    if isinstance(workspaces, list):
        ws_list = [str(w) for w in workspaces if isinstance(w, str)]
        summary["workspaces"] = ws_list
        workspace_globs.extend(ws_list)
    elif isinstance(workspaces, dict) and isinstance(workspaces.get("packages"), list):
        ws_list = [str(w) for w in workspaces["packages"] if isinstance(w, str)]
        summary["workspaces"] = ws_list
        workspace_globs.extend(ws_list)

    scripts = data.get("scripts")
    if isinstance(scripts, dict) and scripts:
        summary["scripts"] = dict(list(scripts.items())[:15])

    rendered = json.dumps(summary, indent=2, ensure_ascii=False)
    if len(rendered) > 500:
        return rendered[:497].rstrip() + "..."
    return rendered


def _extract_pnpm_workspaces(text: str, workspace_globs: List[str]) -> None:
    in_packages = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("packages:"):
            in_packages = True
            continue
        if in_packages:
            if not raw_line.startswith((" ", "\t", "-")):
                break
            if stripped.startswith("-"):
                pattern = stripped[1:].strip().strip("\"'")
                if pattern and not pattern.startswith("!"):
                    workspace_globs.append(pattern)


def _extract_cargo_workspaces(text: str, workspace_globs: List[str]) -> None:
    match = re.search(r"(?ms)^\[workspace\].*?^members\s*=\s*\[(.*?)\]", text)
    if not match:
        return
    for item in re.findall(r'["\']([^"\']+)["\']', match.group(1)):
        workspace_globs.append(item)


def _extract_gradle_workspaces(text: str, workspace_globs: List[str]) -> None:
    for match in re.finditer(r"include\s*\(([^)]+)\)|include\s+([^\n]+)", text):
        raw_items = match.group(1) or match.group(2) or ""
        for item in re.findall(r'["\']:?([^"\']+)["\']', raw_items):
            workspace_globs.append(item.replace(":", "/").strip("/"))


def _extract_makefile_targets(text: str, is_just: bool = False) -> str:
    targets: List[str] = []
    pattern = re.compile(r"^([A-Za-z0-9_.-]+)\s*(?:\([^)]*\))?\s*:")
    for raw_line in text.splitlines():
        if raw_line.startswith((" ", "\t", "#", ".")):
            continue
        match = pattern.match(raw_line)
        if not match:
            continue
        name = match.group(1)
        if not is_just and "=" in raw_line.split(":", 1)[0]:
            continue
        if name not in targets:
            targets.append(name)
        if len(targets) >= 20:
            break
    return "targets: " + ", ".join(targets) if targets else "(no targets parsed)"


def _extract_ci_excerpt(text: str) -> str:
    lines: List[str] = []
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if (
            re.match(r"^(name|on|jobs|[A-Za-z0-9_-]+):\s*$", stripped)
            or "run:" in stripped
            or stripped.startswith("script:")
        ):
            lines.append(raw_line.rstrip())
        if sum(len(x) + 1 for x in lines) >= 400:
            break
    return "\n".join(lines).strip() or _compact_nonempty_lines(text, max_lines=15, max_chars=400)


def _is_manifest_path(rel_path: str) -> bool:
    norm = normalize_rel_path(rel_path)
    base = norm.rsplit("/", 1)[-1]
    if base in MANIFEST_EXACT_BASENAMES:
        return True
    if any(norm == suffix or norm.endswith("/" + suffix) for suffix in MANIFEST_EXACT_SUFFIX_PATHS):
        return True
    return any(fnmatch.fnmatch(base, pat) for pat in MANIFEST_GLOB_PATTERNS)


def extract_references(
    repo_root: Path,
    inventory: Sequence[str],
    *,
    scoped_engine_noise: bool = False,
) -> ReferencesBundle:
    """Extract guides, manifests, runtime pins, CI excerpts, and formatter configs."""
    bundle = ReferencesBundle()
    inv_set = set(inventory)

    # 1. Existing guides
    guide_paths: List[str] = [p for p in GUIDE_EXACT_PATHS if p in inv_set]
    for rel in inventory:
        if rel.startswith(".github/PULL_REQUEST_TEMPLATE") and rel not in guide_paths:
            guide_paths.append(rel)

    guide_chars = 0
    for rel in guide_paths:
        if guide_chars >= 2000:
            break
        text = safe_read_text(repo_root, rel, scoped_engine_noise=scoped_engine_noise)
        if not text:
            continue
        excerpt = _compact_guide_excerpt(text, max_chars=500)
        if not excerpt:
            continue
        bundle.guides.append(ReferenceExcerpt(path=rel, content=excerpt))
        guide_chars += len(excerpt)

    # 2. Lockfiles
    for rel in inventory:
        if is_lockfile(rel):
            bundle.lockfiles.append(rel)

    # 3. Manifests (glob/suffix matched across inventory, shallower paths prioritized)
    manifest_candidates = [rel for rel in inventory if _is_manifest_path(rel)]
    manifest_candidates.sort(key=lambda p: (p.count("/"), p))

    for rel in manifest_candidates[:25]:
        text = safe_read_text(repo_root, rel, scoped_engine_noise=scoped_engine_noise)
        if not text:
            continue
        base = rel.rsplit("/", 1)[-1]
        if base == "package.json":
            excerpt = _extract_package_json(text, bundle.workspace_globs)
        elif base == "pnpm-workspace.yaml":
            _extract_pnpm_workspaces(text, bundle.workspace_globs)
            excerpt = _compact_nonempty_lines(text, max_lines=20, max_chars=500)
        elif base == "Cargo.toml":
            _extract_cargo_workspaces(text, bundle.workspace_globs)
            excerpt = _compact_nonempty_lines(text, max_lines=25, max_chars=500)
        elif base in ("settings.gradle", "settings.gradle.kts"):
            _extract_gradle_workspaces(text, bundle.workspace_globs)
            excerpt = _compact_nonempty_lines(text, max_lines=25, max_chars=500)
        elif base in ("Makefile", "justfile"):
            excerpt = _extract_makefile_targets(text, is_just=(base == "justfile"))
        else:
            excerpt = _compact_nonempty_lines(text, max_lines=25, max_chars=500)
        bundle.manifests.append(ReferenceExcerpt(path=rel, content=excerpt))

    # 4. Runtime pins (root and nested, sorted shallowest first)
    pin_candidates = [
        rel for rel in inventory if rel.rsplit("/", 1)[-1] in RUNTIME_PIN_BASENAMES
    ]
    pin_candidates.sort(key=lambda p: (p.count("/"), p))
    for pin in pin_candidates[:15]:
        content = safe_read_text(
            repo_root, pin, max_bytes=1024, scoped_engine_noise=scoped_engine_noise
        ).strip()[:200]
        if content:
            bundle.runtime_pins.append(ReferenceExcerpt(path=pin, content=content))

    # 5. CI workflows
    ci_paths = [
        rel
        for rel in inventory
        if rel == ".gitlab-ci.yml"
        or (rel.startswith(".github/workflows/") and rel.endswith((".yml", ".yaml")))
    ]
    ci_chars = 0
    for rel in ci_paths:
        if ci_chars >= 800:
            break
        text = safe_read_text(repo_root, rel, scoped_engine_noise=scoped_engine_noise)
        if not text:
            continue
        excerpt = _extract_ci_excerpt(text)
        if excerpt:
            bundle.ci_commands.append(ReferenceExcerpt(path=rel, content=excerpt))
            ci_chars += len(excerpt)

    # 6. Formatter and linter configs
    formatter_paths: List[str] = []
    for rel in inventory:
        base = rel.rsplit("/", 1)[-1]
        if any(
            fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(base, pat)
            for pat in FORMATTER_PATTERNS
        ):
            formatter_paths.append(rel)
        elif rel.startswith(".idea/codeStyles/"):
            formatter_paths.append(rel)

    fmt_chars = 0
    for rel in formatter_paths:
        if fmt_chars >= 2000:
            break
        text = safe_read_text(repo_root, rel, scoped_engine_noise=scoped_engine_noise)
        if not text:
            continue
        excerpt = _compact_nonempty_lines(text, max_lines=25, max_chars=450)
        if excerpt:
            bundle.formatters.append(ReferenceExcerpt(path=rel, content=excerpt))
            fmt_chars += len(excerpt)

    bundle.workspace_globs = list(dict.fromkeys(bundle.workspace_globs))
    return bundle


def extract_env_templates(
    repo_root: Path,
    inventory: Sequence[str],
    *,
    scoped_engine_noise: bool = False,
) -> List[EnvTemplate]:
    """Extract variable names and comments from tracked .env template files.

    Values on the right of '=' are always stripped so template defaults never
    leak credential-like strings.
    """
    template_paths = sorted(
        rel
        for rel in inventory
        if rel.rsplit("/", 1)[-1].lower() in ALLOWED_ENV_TEMPLATES
    )

    templates: List[EnvTemplate] = []
    for rel in template_paths:
        text = safe_read_text(
            repo_root, rel, max_bytes=32768, scoped_engine_noise=scoped_engine_noise
        )
        if not text:
            continue

        keys: List[EnvKey] = []
        seen_keys: Set[str] = set()
        pending_comment = ""

        for raw_line in text.splitlines():
            stripped = raw_line.strip()
            if not stripped:
                pending_comment = ""
                continue
            if stripped.startswith("#"):
                pending_comment = stripped.lstrip("#").strip()[:120]
                continue

            line_body = stripped
            if line_body.startswith("export "):
                line_body = line_body[7:].strip()

            if "=" not in line_body:
                pending_comment = ""
                continue

            key_part, val_part = line_body.split("=", 1)
            key_name = key_part.strip()
            if not _ENV_KEY_RE.match(key_name) or key_name in seen_keys:
                pending_comment = ""
                continue

            inline_comment = ""
            if " #" in val_part:
                inline_comment = val_part.split(" #", 1)[1].strip()[:120]

            comment = inline_comment or pending_comment
            keys.append(EnvKey(name=key_name, comment=comment))
            seen_keys.add(key_name)
            pending_comment = ""

        templates.append(EnvTemplate(path=rel, keys=keys))

    return templates


def _split_shell_tokens(raw_args: str) -> List[str]:
    try:
        return shlex.split(raw_args)
    except ValueError:
        return raw_args.split()


def extract_run_configs(
    repo_root: Path,
    inventory: Sequence[str],
    *,
    scoped_engine_noise: bool = False,
) -> Tuple[List[RunConfigEntry], int, List[str]]:
    """Parse tracked JetBrains run-configuration XML files with in-process redaction."""
    xml_paths = sorted(
        rel
        for rel in inventory
        if (rel.startswith(".idea/runConfigurations/") and rel.endswith(".xml"))
        or (rel.startswith(".run/") and rel.endswith(".run.xml"))
    )

    configs: List[RunConfigEntry] = []
    total_redacted = 0
    parse_errors: List[str] = []

    for rel in xml_paths:
        text = safe_read_text(
            repo_root, rel, max_bytes=65536, scoped_engine_noise=scoped_engine_noise
        )
        if not text:
            continue

        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            parse_errors.append(rel)
            continue

        config_nodes = list(root.iter("configuration"))
        if not config_nodes:
            continue

        for node in config_nodes:
            name = (node.attrib.get("name") or Path(rel).stem).strip()
            cfg_type = (node.attrib.get("type") or "unknown").strip()
            options: Dict[str, str] = {}

            for opt in node.findall("option"):
                opt_name = opt.attrib.get("name", "").strip()
                opt_val = opt.attrib.get("value", "")
                if opt_name:
                    options[opt_name] = opt_val

            working_dir = (
                options.get("WORKING_DIRECTORY")
                or options.get("workingDirectory")
                or node.attrib.get("working-dir")
                or "."
            ).strip()
            working_dir = working_dir.replace("$PROJECT_DIR$", ".").replace("$MODULE_WORKING_DIR$", ".")

            # Collect and redact env vars in-process.
            env_map: Dict[str, str] = {}
            for env_el in node.findall(".//envs/env"):
                ekey = env_el.attrib.get("name", "").strip()
                eval_str = env_el.attrib.get("value", "")
                if ekey:
                    env_map[ekey] = eval_str
            env_keys, env_redacted = redact_run_config_env(env_map)
            total_redacted += env_redacted

            # Collect target and redact secret-like CLI parameters.
            target_parts: List[str] = []
            for key in _RUN_CONFIG_TARGET_OPTION_NAMES:
                val = options.get(key, "").strip()
                if val:
                    sanitized_tokens, cnt = redact_run_config_args(_split_shell_tokens(val))
                    total_redacted += cnt
                    target_parts.append(" ".join(sanitized_tokens))
                    break

            for script_el in node.findall(".//scripts/script"):
                if script_el.text and script_el.text.strip():
                    target_parts.append(script_el.text.strip())
                    break

            for opt_name, opt_val in options.items():
                if opt_name.upper() in _RUN_CONFIG_ARG_OPTION_NAMES and opt_val.strip():
                    sanitized_tokens, cnt = redact_run_config_args(_split_shell_tokens(opt_val))
                    total_redacted += cnt
                    if sanitized_tokens:
                        target_parts.append(" ".join(sanitized_tokens))

            # Redact raw command attributes if present (for example, Cargo/Go/npm).
            for attr_key in ("command", "args", "parameters"):
                attr_val = node.attrib.get(attr_key, "").strip()
                if attr_val:
                    sanitized_tokens, cnt = redact_run_config_args(_split_shell_tokens(attr_val))
                    total_redacted += cnt
                    if sanitized_tokens:
                        target_parts.append(" ".join(sanitized_tokens))

            target = " ".join(part for part in target_parts if part).strip() or "(configured in XML)"
            configs.append(
                RunConfigEntry(
                    name=name,
                    type=cfg_type,
                    target=target[:200],
                    working_dir=working_dir or ".",
                    env_keys=env_keys,
                    source=rel,
                )
            )

    configs.sort(key=lambda rc: (rc.name.lower(), rc.source))
    return configs, total_redacted, parse_errors
