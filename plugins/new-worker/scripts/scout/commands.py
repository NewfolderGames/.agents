"""Dataclasses and orchestration for prescan, doctor, sync, and check subcommands."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
import fnmatch
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import unquote

from scout import SCHEMA_VERSION, ensure_supported_python
from scout.config_security import (
    ScoutTimeoutError,
    ScoutUsageError,
    ensure_safe_subpath_no_symlinks,
    is_binary_or_asset,
    is_code_file,
    is_doc_ci_file,
    is_lockfile,
    is_test_file,
    load_docs_config,
    normalize_rel_path,
)
from scout.extractors import (
    Entrypoint,
    SharedSkeleton,
    extract_repository_entrypoints,
    extract_shared_skeletons,
)
from scout.git_manifests import (
    DriftResult,
    EnvTemplate,
    GitPatterns,
    GitState,
    ReferenceExcerpt,
    RunConfigEntry,
    collect_git_drift_since_docs,
    collect_git_patterns,
    collect_git_state,
    collect_inventory_with_stats,
    collect_recent_files,
    detect_languages,
    extract_env_templates,
    extract_references,
    extract_run_configs,
    run_git_bytes,
    summarize_tree,
)

WRAPPER_ROOTS = frozenset(
    {"apps", "packages", "services", "crates", "modules", "cmd", "internal", "libs"}
)

NON_SUBSYSTEM_TOP_DIRS = frozenset(
    {
        ".",
        "test",
        "tests",
        "__tests__",
        "spec",
        "specs",
        "docs",
        "doc",
        "scripts",
        "fixtures",
        "examples",
        ".github",
        ".idea",
    }
)

_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "file://", "tel:", "data:", "javascript:")

_RUNTIME_TOOL_COMMANDS: Dict[str, List[str]] = {
    "node": ["node", "--version"],
    "nodejs": ["node", "--version"],
    "python": ["python3", "--version"],
    "python3": ["python3", "--version"],
    "rust": ["rustc", "--version"],
    "rustc": ["rustc", "--version"],
    "go": ["go", "version"],
    "golang": ["go", "version"],
    "java": ["java", "-version"],
    "dotnet": ["dotnet", "--version"],
    "pnpm": ["pnpm", "--version"],
    "bun": ["bun", "--version"],
    "gradle": ["gradle", "--version"],
    "kotlin": ["kotlin", "-version"],
    "ruby": ["ruby", "--version"],
    "php": ["php", "--version"],
}


@dataclass
class RepoInfo:
    """Target repository identity and optional living-map config path."""

    name: str
    root: str
    opt_in_config: Optional[str] = None


@dataclass
class InventoryInfo:
    """Repository file counts, language distribution, directory tree, and workspaces."""

    total_files: int
    source_files: int
    test_files: int
    doc_ci_files: int
    languages: Dict[str, int] = field(default_factory=dict)
    tree_summary: List[str] = field(default_factory=list)
    lockfiles: List[str] = field(default_factory=list)
    workspace_globs: List[str] = field(default_factory=list)


@dataclass
class ManifestsInfo:
    """Grouped package manifests, runtime pins, CI commands, and formatters."""

    packages: List[ReferenceExcerpt] = field(default_factory=list)
    runtime_pins: List[ReferenceExcerpt] = field(default_factory=list)
    commands: List[ReferenceExcerpt] = field(default_factory=list)
    formatters: List[ReferenceExcerpt] = field(default_factory=list)


@dataclass
class SubsystemSummary:
    """Detected repository subsystem with ranked non-overlapping sample files."""

    name: str
    prefixes: List[str] = field(default_factory=list)
    file_count: int = 0
    representative_files: List[str] = field(default_factory=list)


@dataclass
class ProvenanceRecord:
    """Execution telemetry and safety counters for a Layer 1 scan."""

    parse_ms: int = 0
    files_parsed: int = 0
    files_with_errors: List[str] = field(default_factory=list)
    secrets_skipped_count: int = 0
    env_values_redacted_count: int = 0
    truncation_events: List[str] = field(default_factory=list)


@dataclass
class ProjectMapIR:
    """Versioned Layer 1 intermediate representation (schema_version = 2)."""

    schema_version: int
    repo: RepoInfo
    git: GitState
    inventory: InventoryInfo
    guides: List[ReferenceExcerpt]
    manifests: ManifestsInfo
    env_templates: List[EnvTemplate]
    run_configs: List[RunConfigEntry]
    subsystems: List[SubsystemSummary]
    entrypoints: List[Entrypoint]
    conventions: GitPatterns
    gaps: List[str]
    provenance: ProvenanceRecord
    shared_skeletons: List[SharedSkeleton] = field(default_factory=list)
    recent_files: List[str] = field(default_factory=list)
    bulk_commits: List[str] = field(default_factory=list)
    scope: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize ProjectMapIR into a JSON-ready dictionary matching schema_version 2."""
        return {
            "schema_version": self.schema_version,
            "repo": asdict(self.repo),
            "git": asdict(self.git),
            "inventory": asdict(self.inventory),
            "guides": [asdict(g) for g in self.guides],
            "manifests": asdict(self.manifests),
            "env_templates": [asdict(t) for t in self.env_templates],
            "run_configs": [asdict(rc) for rc in self.run_configs],
            "subsystems": [asdict(s) for s in self.subsystems],
            "entrypoints": [asdict(e) for e in self.entrypoints],
            "conventions": {
                "commit_subjects": list(self.conventions.commit_subjects),
                "commit_bodies": list(self.conventions.commit_bodies),
                "bulk_commits": list(self.bulk_commits),
                "tags": list(self.conventions.tags),
                "doc_cochange_summary": self.conventions.doc_cochange_summary,
            },
            "shared_skeletons": [asdict(s) for s in self.shared_skeletons],
            "gaps": list(self.gaps),
            "provenance": asdict(self.provenance),
        }


@dataclass
class EnvCheckItem:
    """Secret-blind parity status for one environment variable key."""

    name: str
    status: str  # "SET" or "MISSING"


@dataclass
class EnvFileCheck:
    """Parity result pairing one .env template with its sibling .env file."""

    template_path: str
    env_path: str
    env_file_exists: bool
    keys: List[EnvCheckItem] = field(default_factory=list)


@dataclass
class RuntimeCheckItem:
    """Declared runtime version pin displayed beside local tool version output."""

    pin_path: str
    declared: str
    tool: str
    local_version: str
    found: bool


@dataclass
class DoctorReport:
    """Output of the secret-blind local readiness check."""

    repo_name: str
    env_checks: List[EnvFileCheck] = field(default_factory=list)
    runtime_checks: List[RuntimeCheckItem] = field(default_factory=list)
    missing_env_count: int = 0
    missing_runtime_count: int = 0


@dataclass
class SyncReport:
    """Summary of atomic machine-owned _generated/ updates."""

    config_path: str
    docs_dir: str
    written_files: List[str] = field(default_factory=list)
    provenance: ProvenanceRecord = field(default_factory=ProvenanceRecord)


@dataclass
class BrokenLink:
    """Broken relative Markdown link found under <docs_dir>."""

    source_file: str
    target: str
    resolved_path: str
    reason: str


@dataclass
class CheckReport:
    """Summary of relative Markdown link validation and Git-history drift check."""

    config_path: str
    docs_dir: str
    files_scanned: int
    links_checked: int
    broken_links: List[BrokenLink] = field(default_factory=list)
    drift: DriftResult = field(default_factory=lambda: DriftResult(status="non_git_repo"))


def _expand_workspace_prefixes(
    workspace_globs: Sequence[str],
    code_files: Sequence[str],
) -> List[str]:
    prefixes: List[str] = []
    for raw_glob in workspace_globs:
        pat = normalize_rel_path(raw_glob).strip("/")
        if not pat:
            continue
        if "*" in pat or "?" in pat:
            pat_parts = pat.split("/")
            depth = len(pat_parts)
            for rel in code_files:
                rel_parts = rel.split("/")
                if len(rel_parts) <= depth:
                    continue
                candidate_dir = "/".join(rel_parts[:depth])
                if fnmatch.fnmatch(candidate_dir, pat):
                    if candidate_dir not in prefixes:
                        prefixes.append(candidate_dir)
        else:
            if any(rel == pat or rel.startswith(pat + "/") for rel in code_files):
                if pat not in prefixes:
                    prefixes.append(pat)

    sorted_prefixes = sorted(set(prefixes), key=lambda p: (-len(p), p))
    disjoint: List[str] = []
    for pref in sorted_prefixes:
        if any(other.startswith(pref + "/") for other in disjoint):
            continue
        disjoint.append(pref)
    return sorted(disjoint)


def _derive_subsystem_for_file(rel_path: str, declared_prefixes: Sequence[str]) -> str:
    for pref in declared_prefixes:
        if rel_path == pref or rel_path.startswith(pref + "/"):
            return pref

    parts = rel_path.split("/")
    if len(parts) == 1:
        return "."
    if parts[0] in WRAPPER_ROOTS and len(parts) >= 3:
        return f"{parts[0]}/{parts[1]}"
    return parts[0]


def _pick_disjoint_files(
    candidates: Sequence[str],
    recent_rank: Dict[str, int],
    already_used: Set[str],
    limit: int,
) -> List[str]:
    available = [p for p in candidates if p not in already_used]
    available.sort(key=lambda p: (recent_rank.get(p, 10**9), p))

    prod = [p for p in available if not is_test_file(p)]
    tests = [p for p in available if is_test_file(p)]

    picked: List[str] = []
    if prod and tests:
        prod_cap = max(1, limit - 2)
        picked.extend(prod[:prod_cap])
        test_cap = limit - len(picked)
        picked.extend(tests[:test_cap])
        if len(picked) < limit:
            remaining = [p for p in available if p not in picked]
            picked.extend(remaining[: limit - len(picked)])
    else:
        picked.extend(available[:limit])

    already_used.update(picked)
    return picked


def _matches_scope(rel_path: str, scope_norm: str) -> bool:
    if not scope_norm:
        return False
    lower_path = rel_path.lower()
    lower_scope = scope_norm.lower()
    return (
        rel_path == scope_norm
        or rel_path.startswith(scope_norm + "/")
        or lower_scope in lower_path
    )


def build_subsystem_samples(
    inventory: Sequence[str],
    recent_files: Sequence[str],
    workspace_globs: Sequence[str],
    scope: Optional[str],
    gaps: List[str],
) -> Tuple[List[SubsystemSummary], int, int, int]:
    """Group source/test files into subsystems with non-overlapping representative files."""
    source_files: List[str] = []
    test_files: List[str] = []
    doc_ci_files: List[str] = []

    for rel in inventory:
        if is_lockfile(rel) or is_binary_or_asset(rel):
            continue
        if is_test_file(rel):
            test_files.append(rel)
        elif is_code_file(rel):
            source_files.append(rel)
        elif is_doc_ci_file(rel):
            doc_ci_files.append(rel)

    all_code = source_files + test_files
    recent_rank = {path: idx for idx, path in enumerate(recent_files)}
    scope_norm = normalize_rel_path(scope).strip("/") if scope else ""

    active_code = all_code
    if scope_norm:
        scoped_code = [p for p in all_code if _matches_scope(p, scope_norm)]
        if not scoped_code:
            gaps.append(
                f"Scope '{scope_norm}' matched 0 code files; falling back to repository-wide scan."
            )
        else:
            used: Set[str] = set()
            rep = _pick_disjoint_files(scoped_code, recent_rank, used, limit=10)
            return (
                [
                    SubsystemSummary(
                        name=scope_norm,
                        prefixes=[scope_norm],
                        file_count=len(scoped_code),
                        representative_files=rep,
                    )
                ],
                len(source_files),
                len(test_files),
                len(doc_ci_files),
            )

    declared_prefixes = _expand_workspace_prefixes(workspace_globs, active_code)
    subsystem_source_counts: Counter[str] = Counter()
    subsystem_files: Dict[str, List[str]] = defaultdict(list)

    for rel in active_code:
        sub = _derive_subsystem_for_file(rel, declared_prefixes)
        subsystem_files[sub].append(rel)
        if not is_test_file(rel):
            subsystem_source_counts[sub] += 1

    product_subs = [
        sub
        for sub, count in subsystem_source_counts.items()
        if sub not in NON_SUBSYSTEM_TOP_DIRS and count > 0
    ]

    def sub_score(sub_name: str) -> Tuple[int, int, str]:
        recent_hits = sum(1 for f in subsystem_files[sub_name] if f in recent_rank)
        return (-recent_hits, -subsystem_source_counts.get(sub_name, 0), sub_name)

    product_subs.sort(key=sub_score)
    used_files: Set[str] = set()
    summaries: List[SubsystemSummary] = []

    if len(product_subs) >= 2:
        for sub_name in product_subs[:12]:
            pool = subsystem_files[sub_name]
            rep = _pick_disjoint_files(pool, recent_rank, used_files, limit=6)
            if rep:
                summaries.append(
                    SubsystemSummary(
                        name=sub_name,
                        prefixes=[sub_name],
                        file_count=len(pool),
                        representative_files=rep,
                    )
                )
        return summaries, len(source_files), len(test_files), len(doc_ci_files)

    # Single-package or minimal repository: combine production and test files in one sample.
    pool = active_code if active_code else list(inventory)
    rep = _pick_disjoint_files(pool, recent_rank, used_files, limit=10)
    primary_prefix = product_subs[0] if product_subs else "."
    summaries.append(
        SubsystemSummary(
            name=primary_prefix if primary_prefix != "." else "root",
            prefixes=[primary_prefix],
            file_count=len(pool),
            representative_files=rep,
        )
    )
    return summaries, len(source_files), len(test_files), len(doc_ci_files)


def run_prescan(
    repo_root: Path,
    is_git: bool,
    scope: Optional[str] = None,
    max_recent: int = 60,
    config_override: Optional[str] = None,
    fanout_threshold: int = 120,
    max_workers: int = 4,
) -> ProjectMapIR:
    """Run stateless Layer 1 prescan and return ProjectMapIR (schema_version = 2)."""
    del fanout_threshold, max_workers  # Retained as accepted legacy kwargs.
    started = time.perf_counter()

    base_inventory, inv_gaps, secrets_skipped, scoped_engine_noise = (
        collect_inventory_with_stats(repo_root, is_git)
    )
    docs_config = load_docs_config(repo_root, base_inventory, config_override=config_override)

    if docs_config and docs_config.exclude_paths:
        inventory, inv_gaps, secrets_skipped, scoped_engine_noise = (
            collect_inventory_with_stats(
                repo_root, is_git, exclude_paths=docs_config.exclude_paths
            )
        )
    else:
        inventory = base_inventory

    docs_dir = docs_config.docs_dir if docs_config else None
    generated_prefix = docs_config.generated_dir if docs_config else None

    git_state = collect_git_state(repo_root, is_git)
    tree_summary = summarize_tree(inventory)
    languages = detect_languages(inventory)
    references = extract_references(
        repo_root, inventory, scoped_engine_noise=scoped_engine_noise
    )
    env_templates = extract_env_templates(
        repo_root, inventory, scoped_engine_noise=scoped_engine_noise
    )
    run_configs, env_redacted_count, xml_errors = extract_run_configs(
        repo_root, inventory, scoped_engine_noise=scoped_engine_noise
    )
    recent = collect_recent_files(
        repo_root,
        inventory,
        is_git,
        max_recent=max_recent,
        generated_prefix=generated_prefix,
    )
    git_patterns = collect_git_patterns(
        repo_root,
        is_git,
        docs_dir=docs_dir,
        generated_prefix=generated_prefix,
    )
    shared_skeletons = extract_shared_skeletons(
        repo_root, inventory, scoped_engine_noise=scoped_engine_noise
    )

    truncation_events: List[str] = []
    entrypoints, files_parsed = extract_repository_entrypoints(
        repo_root,
        inventory,
        truncation_events,
        scoped_engine_noise=scoped_engine_noise,
    )

    all_gaps = list(inv_gaps) + list(recent.gaps)
    subsystems, source_cnt, test_cnt, doc_ci_cnt = build_subsystem_samples(
        inventory=inventory,
        recent_files=recent.recent_files,
        workspace_globs=references.workspace_globs,
        scope=scope,
        gaps=all_gaps,
    )

    parse_ms = int((time.perf_counter() - started) * 1000)
    provenance = ProvenanceRecord(
        parse_ms=parse_ms,
        files_parsed=files_parsed,
        files_with_errors=xml_errors,
        secrets_skipped_count=secrets_skipped,
        env_values_redacted_count=env_redacted_count,
        truncation_events=truncation_events,
    )

    return ProjectMapIR(
        schema_version=SCHEMA_VERSION,
        repo=RepoInfo(
            name=repo_root.name,
            root=str(repo_root),
            opt_in_config=docs_config.config_path if docs_config else None,
        ),
        git=git_state,
        inventory=InventoryInfo(
            total_files=len(inventory),
            source_files=source_cnt,
            test_files=test_cnt,
            doc_ci_files=doc_ci_cnt,
            languages=languages,
            tree_summary=tree_summary,
            lockfiles=references.lockfiles,
            workspace_globs=references.workspace_globs,
        ),
        guides=references.guides,
        manifests=ManifestsInfo(
            packages=references.manifests,
            runtime_pins=references.runtime_pins,
            commands=references.ci_commands,
            formatters=references.formatters,
        ),
        env_templates=env_templates,
        run_configs=run_configs,
        subsystems=subsystems,
        entrypoints=entrypoints,
        conventions=git_patterns,
        gaps=all_gaps,
        provenance=provenance,
        shared_skeletons=shared_skeletons,
        recent_files=recent.recent_files,
        bulk_commits=recent.bulk_commits,
        scope=scope,
    )


def _read_env_key_names_blind(env_path: Path) -> Tuple[bool, Set[str]]:
    """Read local .env file strictly in-process and return (exists, key_names_only).

    Never returns, stores, or logs any value on the right of '=' or malformed lines.
    """
    if not env_path.is_file() or env_path.is_symlink():
        return False, set()
    try:
        raw = env_path.read_bytes()[:131072]
    except OSError:
        return False, set()

    text = raw.decode("utf-8", errors="replace")
    keys: Set[str] = set()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        left, _ = line.split("=", 1)
        key = left.strip()
        if _ENV_KEY_RE.match(key):
            keys.add(key)
    return True, keys


def _parse_runtime_pin_entries(pin: ReferenceExcerpt) -> List[Tuple[str, str]]:
    """Return list of (tool_name, declared_value) extracted from one runtime pin file."""
    base = pin.path.rsplit("/", 1)[-1]
    content = pin.content.strip()

    if base in (".nvmrc", ".node-version"):
        return [("node", content.splitlines()[0].strip())]
    if base == ".go-version":
        return [("go", content.splitlines()[0].strip())]
    if base == ".java-version":
        return [("java", content.splitlines()[0].strip())]
    if base == ".python-version":
        return [("python3", content.splitlines()[0].strip())]
    if base == "global.json":
        try:
            data = json.loads(content)
            ver = str(data.get("sdk", {}).get("version", "")).strip()
            if ver:
                return [("dotnet", ver)]
        except json.JSONDecodeError:
            pass
        return [("dotnet", content.splitlines()[0].strip())]
    if base == "rust-toolchain.toml":
        try:
            ensure_supported_python()
            import tomllib

            data = tomllib.loads(content)
            channel = str(data.get("toolchain", {}).get("channel", "")).strip()
            if channel:
                return [("rustc", channel)]
        except Exception:
            pass
        return [("rustc", content.splitlines()[0].strip())]
    if base == ".tool-versions":
        entries: List[Tuple[str, str]] = []
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                entries.append((parts[0].lower(), " ".join(parts[1:])))
        return entries
    if base == ".sdkmanrc":
        entries = []
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() and v.strip():
                entries.append((k.strip().lower(), v.strip()))
        return entries
    return []


def _probe_local_tool_version(tool: str, timeout: float = 2.0) -> Tuple[str, bool]:
    """Run local <tool> --version capturing both stdout and stderr with 2s timeout."""
    cmd = _RUNTIME_TOOL_COMMANDS.get(tool.lower(), [tool, "--version"])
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
    except FileNotFoundError:
        return "not found", False
    except subprocess.TimeoutExpired as exc:
        raise ScoutTimeoutError(
            f"Runtime version check timed out after {timeout}s: {' '.join(cmd)}"
        ) from exc
    except OSError:
        return "not found", False

    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    for line in combined.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:120], True
    return ("unknown", True) if proc.returncode == 0 else ("not found", False)


def run_doctor(
    repo_root: Path,
    is_git: bool,
    strict: bool = False,
    config_override: Optional[str] = None,
) -> Tuple[DoctorReport, int]:
    """Run secret-blind .env parity and local runtime version readiness check."""
    inventory, _, _, scoped_engine_noise = collect_inventory_with_stats(repo_root, is_git)
    docs_config = load_docs_config(repo_root, inventory, config_override=config_override)
    if docs_config and docs_config.exclude_paths:
        inventory, _, _, scoped_engine_noise = collect_inventory_with_stats(
            repo_root, is_git, exclude_paths=docs_config.exclude_paths
        )

    templates = extract_env_templates(
        repo_root, inventory, scoped_engine_noise=scoped_engine_noise
    )
    refs = extract_references(
        repo_root, inventory, scoped_engine_noise=scoped_engine_noise
    )

    env_checks: List[EnvFileCheck] = []
    missing_env_count = 0
    resolved_root = repo_root.resolve()

    for tmpl in templates:
        parent_rel = Path(tmpl.path).parent
        sibling_rel = normalize_rel_path(str(parent_rel / ".env"))
        sibling_path = resolved_root / sibling_rel
        env_exists, present_keys = _read_env_key_names_blind(sibling_path)

        key_items: List[EnvCheckItem] = []
        for env_key in tmpl.keys:
            if env_key.name in present_keys:
                key_items.append(EnvCheckItem(name=env_key.name, status="SET"))
            else:
                key_items.append(EnvCheckItem(name=env_key.name, status="MISSING"))
                missing_env_count += 1

        env_checks.append(
            EnvFileCheck(
                template_path=tmpl.path,
                env_path=sibling_rel,
                env_file_exists=env_exists,
                keys=key_items,
            )
        )

    runtime_checks: List[RuntimeCheckItem] = []
    missing_runtime_count = 0
    probe_cache: Dict[str, Tuple[str, bool]] = {}

    for pin in refs.runtime_pins:
        for tool, declared in _parse_runtime_pin_entries(pin):
            if tool not in probe_cache:
                probe_cache[tool] = _probe_local_tool_version(tool)
            local_ver, found = probe_cache[tool]
            if not found:
                missing_runtime_count += 1
            runtime_checks.append(
                RuntimeCheckItem(
                    pin_path=pin.path,
                    declared=declared,
                    tool=tool,
                    local_version=local_ver,
                    found=found,
                )
            )

    report = DoctorReport(
        repo_name=repo_root.name,
        env_checks=env_checks,
        runtime_checks=runtime_checks,
        missing_env_count=missing_env_count,
        missing_runtime_count=missing_runtime_count,
    )
    exit_code = 4 if (strict and (missing_env_count > 0 or missing_runtime_count > 0)) else 0
    return report, exit_code


def _atomic_write_text(target: Path, content: str) -> None:
    """Write UTF-8 text atomically via sibling temporary file and os.replace."""
    if target.is_symlink():
        raise ScoutUsageError(f"Refusing to overwrite symlink target: {target}")
    fd, tmp_name = tempfile.mkstemp(prefix=".scout-", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(tmp_path, target)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def run_sync(
    repo_root: Path,
    is_git: bool,
    config_override: Optional[str] = None,
) -> Tuple[SyncReport, int]:
    """Atomically regenerate <docs_dir>/_generated/snapshot.md and entrypoints.md."""
    from scout.render import render_entrypoints_markdown, render_snapshot_markdown

    base_inventory, _, _, _ = collect_inventory_with_stats(repo_root, is_git)
    docs_config = load_docs_config(repo_root, base_inventory, config_override=config_override)
    if docs_config is None:
        raise ScoutUsageError(
            "No [project_scout] docs.toml manifest found. Opt in by creating <docs_dir>/docs.toml "
            "with [project_scout] and schema_version = 1 before running sync."
        )

    ensure_safe_subpath_no_symlinks(repo_root, docs_config.docs_dir)
    gen_dir_path = ensure_safe_subpath_no_symlinks(repo_root, docs_config.generated_dir)
    gen_dir_path.mkdir(parents=True, exist_ok=True)

    snapshot_rel = f"{docs_config.generated_dir}/snapshot.md"
    entrypoints_rel = f"{docs_config.generated_dir}/entrypoints.md"
    snapshot_path = ensure_safe_subpath_no_symlinks(repo_root, snapshot_rel)
    entrypoints_path = ensure_safe_subpath_no_symlinks(repo_root, entrypoints_rel)

    ir = run_prescan(repo_root, is_git, config_override=docs_config.config_path)
    snapshot_md = render_snapshot_markdown(ir)
    entrypoints_md = render_entrypoints_markdown(ir)

    _atomic_write_text(snapshot_path, snapshot_md)
    _atomic_write_text(entrypoints_path, entrypoints_md)

    report = SyncReport(
        config_path=docs_config.config_path,
        docs_dir=docs_config.docs_dir,
        written_files=[snapshot_rel, entrypoints_rel],
        provenance=ir.provenance,
    )
    exit_code = 3 if ir.provenance.files_with_errors else 0
    return report, exit_code


def _extract_markdown_links(markdown_text: str) -> List[str]:
    """Extract Markdown link targets while ignoring fenced code blocks and inline code."""
    targets: List[str] = []
    in_fence = False
    fence_marker = ""

    for raw_line in markdown_text.splitlines():
        stripped = raw_line.lstrip()
        if stripped.startswith(("```", "~~~")):
            marker = stripped[:3]
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif stripped.startswith(fence_marker):
                in_fence = False
                fence_marker = ""
            continue
        if in_fence:
            continue

        line_no_code = _INLINE_CODE_RE.sub("", raw_line)
        for match in _MD_LINK_RE.finditer(line_no_code):
            targets.append(match.group(1).strip())

    return targets


def _clean_link_target(raw_target: str) -> Optional[str]:
    target = raw_target.strip()
    if not target:
        return None
    if target.startswith("<") and ">" in target:
        target = target[1 : target.index(">")].strip()
    else:
        # Strip optional title after whitespace (e.g. path.md "Title").
        target = target.split()[0].strip()

    lower = target.lower()
    if not target or target.startswith("#") or lower.startswith(_EXTERNAL_SCHEMES):
        return None

    target = target.split("#", 1)[0].split("?", 1)[0].strip()
    if not target:
        return None
    return unquote(target)


def run_check(
    repo_root: Path,
    is_git: bool,
    tracked_only: bool = False,
    warn_only: bool = False,
    config_override: Optional[str] = None,
) -> Tuple[CheckReport, int]:
    """Validate relative Markdown links under <docs_dir> and non-doc Git drift."""
    base_inventory, _, _, _ = collect_inventory_with_stats(repo_root, is_git)
    docs_config = load_docs_config(repo_root, base_inventory, config_override=config_override)
    if docs_config is None:
        raise ScoutUsageError(
            "No [project_scout] docs.toml manifest found. Opt in by creating <docs_dir>/docs.toml "
            "before running check."
        )

    docs_dir_path = ensure_safe_subpath_no_symlinks(repo_root, docs_config.docs_dir)
    resolved_root = repo_root.resolve()
    gen_prefix = docs_config.generated_dir

    tracked_files: Set[str] = set()
    tracked_dirs: Set[str] = set()
    if tracked_only:
        if not is_git:
            raise ScoutUsageError("--tracked-only requires a Git repository.")
        code, raw = run_git_bytes(repo_root, ["ls-files", "-z"])
        if code == 0:
            for entry in raw.split(b"\x00"):
                if not entry:
                    continue
                norm = normalize_rel_path(entry.decode("utf-8", errors="replace"))
                tracked_files.add(norm)
                parts = norm.split("/")
                for idx in range(1, len(parts)):
                    tracked_dirs.add("/".join(parts[:idx]))

    md_files: List[Path] = []
    if docs_dir_path.is_dir():
        for root, dirnames, filenames in os.walk(docs_dir_path, topdown=True, followlinks=False):
            rel_root = normalize_rel_path(str(Path(root).relative_to(resolved_root)))
            kept_dirs: List[str] = []
            for dname in sorted(dirnames):
                child_rel = normalize_rel_path(f"{rel_root}/{dname}")
                child_path = Path(root) / dname
                if child_path.is_symlink():
                    continue
                if child_rel == gen_prefix or child_rel.startswith(gen_prefix + "/"):
                    continue
                kept_dirs.append(dname)
            dirnames[:] = kept_dirs

            for fname in sorted(filenames):
                if not fname.lower().endswith(".md"):
                    continue
                fpath = Path(root) / fname
                if fpath.is_symlink():
                    continue
                md_files.append(fpath)

    broken_links: List[BrokenLink] = []
    links_checked = 0

    for md_path in md_files:
        source_rel = normalize_rel_path(str(md_path.relative_to(resolved_root)))
        try:
            text = md_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        for raw_target in _extract_markdown_links(text):
            cleaned = _clean_link_target(raw_target)
            if cleaned is None:
                continue
            links_checked += 1

            if cleaned.startswith("/"):
                candidate = (resolved_root / cleaned.lstrip("/")).resolve()
            else:
                candidate = (md_path.parent / cleaned).resolve()

            try:
                rel_target = normalize_rel_path(str(candidate.relative_to(resolved_root)))
            except ValueError:
                broken_links.append(
                    BrokenLink(
                        source_file=source_rel,
                        target=raw_target,
                        resolved_path=str(candidate),
                        reason="escapes_repo_root",
                    )
                )
                continue

            if tracked_only:
                if rel_target not in tracked_files and rel_target not in tracked_dirs:
                    broken_links.append(
                        BrokenLink(
                            source_file=source_rel,
                            target=raw_target,
                            resolved_path=rel_target,
                            reason="not_tracked",
                        )
                    )
            else:
                if not candidate.exists():
                    broken_links.append(
                        BrokenLink(
                            source_file=source_rel,
                            target=raw_target,
                            resolved_path=rel_target,
                            reason="missing_file",
                        )
                    )

    drift = collect_git_drift_since_docs(repo_root, is_git, docs_config.docs_dir)
    report = CheckReport(
        config_path=docs_config.config_path,
        docs_dir=docs_config.docs_dir,
        files_scanned=len(md_files),
        links_checked=links_checked,
        broken_links=broken_links,
        drift=drift,
    )

    has_drift = drift.status == "ok" and len(drift.changed_files) > 0
    exit_code = 4 if ((broken_links or has_drift) and not warn_only) else 0
    return report, exit_code
