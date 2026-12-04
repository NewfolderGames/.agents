"""Opt-in docs.toml loader, path/symlink containment, secret filters, and redaction."""

from __future__ import annotations

from dataclasses import dataclass
import fnmatch
from pathlib import Path
import re
from typing import Dict, List, Optional, Sequence, Tuple

from scout import CONFIG_SCHEMA_VERSION, ensure_supported_python

# Hard secret exclusion lists matching rules/AGENTS.md Section 1.2 item 1.
ALLOWED_ENV_TEMPLATES = frozenset({".env.example", ".env.sample", ".env.template"})
ALLOWED_APPSETTINGS_TEMPLATES = (".example.json", ".sample.json", ".template.json")
SECRET_EXTENSIONS = frozenset(
    {".key", ".pem", ".p12", ".pfx", ".jks", ".tfvars", ".keystore", ".p8"}
)
SECRET_KEY_PREFIXES = ("id_rsa", "id_ed25519", "id_ecdsa")
SECRET_BASENAMES = frozenset(
    {
        ".npmrc",
        ".pypirc",
        ".netrc",
        "credentials.json",
        "secrets.json",
        "local.properties",
        ".envrc",
    }
)
SECRET_PATH_SUFFIXES = (".aws/credentials", ".kube/config", ".docker/config.json")

NOISE_DIR_NAMES = frozenset(
    {
        "node_modules",
        "vendor",
        "target",
        "dist",
        "build",
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".next",
        ".nuxt",
        "out",
        "coverage",
        ".gemini",
        ".junie",
        ".claude",
        ".vs",
        ".godot",
        ".import",
        ".gradle",
    }
)

# Excluded only when C#, .NET, Unity, or Godot markers exist in the repository so
# Rust src/bin/*.rs and Node bin/*.js CLI entry points are never filtered out.
SCOPED_ENGINE_NOISE_DIRS = frozenset(
    {"bin", "obj", "Bin", "Obj", "Library", "Temp", "Logs", "UserSettings"}
)

LOCKFILE_NAMES = frozenset(
    {
        "pnpm-lock.yaml",
        "package-lock.json",
        "yarn.lock",
        "bun.lock",
        "bun.lockb",
        "Cargo.lock",
        "go.sum",
        "poetry.lock",
        "uv.lock",
        "Gemfile.lock",
        "composer.lock",
        "Pipfile.lock",
        "flake.lock",
    }
)

BINARY_OR_ASSET_EXTENSIONS = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".ico",
        ".svg",
        ".woff",
        ".woff2",
        ".ttf",
        ".eot",
        ".otf",
        ".pdf",
        ".zip",
        ".tar",
        ".gz",
        ".bz2",
        ".xz",
        ".7z",
        ".jar",
        ".war",
        ".class",
        ".pyc",
        ".pyo",
        ".so",
        ".dll",
        ".dylib",
        ".exe",
        ".bin",
        ".o",
        ".a",
        ".wasm",
        ".mp3",
        ".mp4",
        ".wav",
        ".mov",
        ".avi",
        ".sqlite",
        ".db",
        ".meta",
        ".prefab",
        ".unity",
        ".asset",
        ".tscn",
        ".tres",
    }
)

LANGUAGE_BY_EXTENSION: Dict[str, str] = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".rb": "Ruby",
    ".php": "PHP",
    ".cs": "C#",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".hh": "C++",
    ".c": "C",
    ".h": "C/C++",
    ".swift": "Swift",
    ".scala": "Scala",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".sql": "SQL",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".css": "CSS",
    ".scss": "SCSS",
    ".html": "HTML",
}

TEST_DIR_NAMES = frozenset(
    {"test", "tests", "__tests__", "spec", "specs", "e2e", "integration", "fixtures"}
)
DOC_EXTENSIONS = frozenset({".md", ".mdx", ".rst", ".txt", ".adoc"})

VALID_OPTIONAL_SLICES = frozenset({"decisions"})
FORBIDDEN_DOCS_ROOTS = frozenset({".git", ".github"})
DEFAULT_CONFIG_CANDIDATES = ("res/docs/docs.toml", "docs/docs.toml")
SECRET_FLAG_KEYWORDS = ("token", "secret", "key", "password", "auth", "dsn")
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")


class ScoutUsageError(ValueError):
    """Caller, configuration, or path-boundary error mapped to CLI exit code 2."""


class ScoutTimeoutError(RuntimeError):
    """Subprocess timeout error mapped to CLI exit code 5."""


@dataclass(frozen=True)
class DocsConfig:
    """Validated [project_scout] configuration discovered from <docs_dir>/docs.toml."""

    config_path: str
    docs_dir: str
    schema_version: int
    optional_slices: Tuple[str, ...]
    exclude_paths: Tuple[str, ...]

    @property
    def generated_dir(self) -> str:
        """Return repo-relative path to the machine-owned _generated directory."""
        return f"{self.docs_dir}/_generated"


def normalize_rel_path(rel_path: str) -> str:
    """Normalize a repository-relative path to POSIX forward slashes."""
    norm = rel_path.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    if norm == ".":
        return ""
    return norm


def has_dotnet_or_engine_markers(paths: Sequence[str]) -> bool:
    """Return True if paths contain C#, .NET, Unity, or Godot project markers."""
    for raw_path in paths:
        norm = normalize_rel_path(raw_path).lower()
        if not norm:
            continue
        basename = norm.rsplit("/", 1)[-1]
        if basename.endswith((".csproj", ".sln", ".slnx")):
            return True
        if basename == "project.godot":
            return True
        if norm == "projectsettings/projectversion.txt" or norm.endswith(
            "/projectsettings/projectversion.txt"
        ):
            return True
    return False


def is_secret_path(rel_path: str) -> bool:
    """Return True if rel_path matches any excluded secret or credential pattern."""
    norm = normalize_rel_path(rel_path).lower()
    if not norm:
        return False

    basename = norm.rsplit("/", 1)[-1]
    if basename in ALLOWED_ENV_TEMPLATES:
        return False

    if basename == ".env" or basename.startswith(".env."):
        return True

    if (
        basename.startswith("appsettings.")
        and basename.endswith(".json")
        and basename != "appsettings.json"
    ):
        if basename.endswith(ALLOWED_APPSETTINGS_TEMPLATES):
            return False
        return True

    if Path(basename).suffix in SECRET_EXTENSIONS:
        return True

    if basename.startswith(SECRET_KEY_PREFIXES):
        return True

    if basename in SECRET_BASENAMES:
        return True

    if fnmatch.fnmatch(basename, "service-account*.json"):
        return True

    return any(
        norm == suffix or norm.endswith("/" + suffix)
        for suffix in SECRET_PATH_SUFFIXES
    )


def is_noise_path(rel_path: str, *, scoped_engine_noise: bool = False) -> bool:
    """Return True if rel_path resides in build, cache, dependency, or IDE noise."""
    norm = normalize_rel_path(rel_path).strip("/")
    if not norm:
        return False

    parts = [part for part in norm.split("/") if part]
    if any(part in NOISE_DIR_NAMES for part in parts):
        return True

    if scoped_engine_noise and any(part in SCOPED_ENGINE_NOISE_DIRS for part in parts):
        return True

    if norm == ".idea/editor.xml" or norm.endswith("/.idea/editor.xml"):
        return True
    if (
        norm == ".idea/shelf"
        or norm.startswith(".idea/shelf/")
        or norm.endswith("/.idea/shelf")
        or "/.idea/shelf/" in norm
    ):
        return True
    if (
        norm == ".agents/sessions"
        or norm.startswith(".agents/sessions/")
        or norm.endswith("/.agents/sessions")
        or "/.agents/sessions/" in norm
    ):
        return True

    return False


def is_lockfile(rel_path: str) -> bool:
    """Return True if rel_path is a recognized dependency lockfile."""
    basename = normalize_rel_path(rel_path).rsplit("/", 1)[-1]
    return basename in LOCKFILE_NAMES


def is_binary_or_asset(rel_path: str) -> bool:
    """Return True if rel_path is a binary, minified bundle, or engine asset."""
    lower = normalize_rel_path(rel_path).lower()
    if lower.endswith((".min.js", ".min.css", ".map")):
        return True
    return Path(lower).suffix in BINARY_OR_ASSET_EXTENSIONS


def is_test_file(rel_path: str) -> bool:
    """Return True if rel_path belongs to tests, specs, or test fixtures."""
    norm = normalize_rel_path(rel_path).lower()
    parts = norm.split("/")
    if any(part in TEST_DIR_NAMES for part in parts[:-1]):
        return True

    basename = parts[-1]
    if basename.startswith("test_") or ".test." in basename or ".spec." in basename:
        return True

    stem = Path(basename).stem
    if stem.endswith(("_test", "_spec")):
        return True

    orig_base = normalize_rel_path(rel_path).rsplit("/", 1)[-1]
    orig_stem = Path(orig_base).stem
    return orig_stem.endswith(("Test", "Tests", "Spec", "Specs"))


def is_doc_ci_file(rel_path: str) -> bool:
    """Return True if rel_path is a documentation, CI, or build-wrapper file."""
    norm = normalize_rel_path(rel_path)
    lower = norm.lower()
    ext = Path(lower).suffix
    basename = lower.rsplit("/", 1)[-1]

    if ext in DOC_EXTENSIONS:
        return True
    if lower.startswith(("docs/", "doc/", ".github/", "scripts/")):
        return True
    if basename in {".gitlab-ci.yml", "makefile", "justfile", "dockerfile"}:
        return True
    return basename.startswith(("dockerfile.", "docker-compose."))


def is_code_file(rel_path: str) -> bool:
    """Return True if rel_path is a recognized non-binary source file."""
    if is_lockfile(rel_path) or is_binary_or_asset(rel_path):
        return False
    ext = Path(normalize_rel_path(rel_path).lower()).suffix
    return ext in LANGUAGE_BY_EXTENSION


def is_excluded_by_config(rel_path: str, exclude_paths: Sequence[str]) -> bool:
    """Return True if rel_path matches any configured exclude_paths prefix or glob."""
    norm = normalize_rel_path(rel_path)
    for raw_pattern in exclude_paths:
        pat = normalize_rel_path(raw_pattern).strip("/")
        if not pat:
            continue
        if "*" in pat or "?" in pat or "[" in pat:
            if fnmatch.fnmatch(norm, pat):
                return True
        elif norm == pat or norm.startswith(pat + "/"):
            return True
    return False


def validate_out_path(raw_out: Optional[str], repo_root: Path) -> Optional[Path]:
    """Ensure read-only --out path resolves strictly outside repo_root."""
    if not raw_out:
        return None
    out_path = Path(raw_out).resolve()
    try:
        out_path.relative_to(repo_root.resolve())
    except ValueError:
        return out_path
    raise ScoutUsageError(
        f"--out path must be outside the target repository root: {out_path}"
    )


def ensure_safe_subpath_no_symlinks(repo_root: Path, rel_path: str) -> Path:
    """Validate rel_path stays inside repo_root with zero symlink components.

    Raises:
        ScoutUsageError: If rel_path is absolute, traverses parent directories,
            targets .git or .github, contains a symlink segment, or escapes repo_root.
    """
    raw = rel_path.strip()
    if not raw or raw.startswith("/") or _WINDOWS_DRIVE_RE.match(raw):
        raise ScoutUsageError(f"Path must be a non-empty repository-relative path: {rel_path!r}")

    norm = normalize_rel_path(raw).strip("/")
    if not norm or norm == ".":
        raise ScoutUsageError(f"Path must point inside a repository subdirectory: {rel_path!r}")

    parts = norm.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ScoutUsageError(f"Path contains forbidden traversal segments: {rel_path!r}")

    if parts[0].lower() in FORBIDDEN_DOCS_ROOTS:
        raise ScoutUsageError(f"Path cannot reside inside {parts[0]}/: {rel_path!r}")

    resolved_root = repo_root.resolve()
    current = resolved_root
    for part in parts:
        current = current / part
        if current.is_symlink():
            raise ScoutUsageError(f"Symlink component is not permitted in path: {rel_path!r}")

    try:
        current.resolve().relative_to(resolved_root)
    except (OSError, ValueError) as exc:
        raise ScoutUsageError(f"Path escapes repository root: {rel_path!r}") from exc

    return current


def is_safe_repo_file(
    repo_root: Path,
    rel_path: str,
    *,
    scoped_engine_noise: bool = False,
) -> bool:
    """Return True if rel_path is a non-secret, non-noise regular file inside repo_root."""
    if not rel_path or rel_path.startswith("/") or _WINDOWS_DRIVE_RE.match(rel_path):
        return False

    norm = normalize_rel_path(rel_path)
    if not norm or ".." in norm.split("/"):
        return False

    if is_secret_path(norm) or is_noise_path(norm, scoped_engine_noise=scoped_engine_noise):
        return False

    resolved_root = repo_root.resolve()
    full = resolved_root / norm
    if not full.is_file():
        return False
    try:
        full.resolve().relative_to(resolved_root)
    except (OSError, ValueError):
        return False
    return True


def safe_read_text(
    repo_root: Path,
    rel_path: str,
    max_bytes: int = 32768,
    *,
    scoped_engine_noise: bool = False,
) -> str:
    """Safely read UTF-8 text from a validated repository file up to max_bytes."""
    if not is_safe_repo_file(repo_root, rel_path, scoped_engine_noise=scoped_engine_noise):
        return ""
    full = repo_root.resolve() / normalize_rel_path(rel_path)
    try:
        with full.open("rb") as handle:
            raw = handle.read(max_bytes)
    except OSError:
        return ""
    if b"\x00" in raw:
        return ""
    return raw.decode("utf-8", errors="replace")


def _validate_docs_config_file(
    repo_root: Path,
    rel_path: str,
    *,
    strict: bool,
) -> Optional[DocsConfig]:
    """Parse and validate one candidate docs.toml file for [project_scout]."""
    ensure_supported_python()
    import tomllib

    raw = rel_path.strip()
    if raw.startswith("/") or _WINDOWS_DRIVE_RE.match(raw):
        raise ScoutUsageError(f"Config path must be repository-relative: {rel_path!r}")

    norm = normalize_rel_path(raw).strip("/")
    parts = norm.split("/") if norm else []
    if not norm or any(part in ("", ".", "..") for part in parts):
        raise ScoutUsageError(f"Config path contains invalid traversal segments: {rel_path!r}")

    resolved_root = repo_root.resolve()
    current = resolved_root
    for part in parts:
        current = current / part
        if current.is_symlink():
            if strict:
                raise ScoutUsageError(f"Config path traverses a symlink: {rel_path!r}")
            # Reject symlinks even on auto-discovery if target resolves to a [project_scout] config.
            raise ScoutUsageError(f"Config path traverses a symlink: {rel_path!r}")

    if not current.is_file():
        if strict:
            raise ScoutUsageError(f"Config file does not exist: {rel_path!r}")
        return None

    try:
        current.resolve().relative_to(resolved_root)
    except (OSError, ValueError) as exc:
        raise ScoutUsageError(f"Config path escapes repository root: {rel_path!r}") from exc

    try:
        raw_text = current.read_text(encoding="utf-8")
    except OSError as exc:
        if strict:
            raise ScoutUsageError(f"Could not read config file {rel_path!r}: {exc}") from exc
        return None

    try:
        parsed = tomllib.loads(raw_text)
    except tomllib.TOMLDecodeError as exc:
        if strict or "[project_scout]" in raw_text:
            raise ScoutUsageError(f"Malformed TOML in {rel_path!r}: {exc}") from exc
        return None

    section = parsed.get("project_scout")
    if section is None:
        if strict:
            raise ScoutUsageError(f"Missing [project_scout] table in {rel_path!r}.")
        return None

    if not isinstance(section, dict):
        raise ScoutUsageError(f"[project_scout] in {rel_path!r} must be a TOML table.")

    if len(parts) < 2:
        raise ScoutUsageError(
            f"[project_scout] config {rel_path!r} cannot live at repository root; place it inside a docs subdirectory."
        )

    docs_dir = "/".join(parts[:-1])
    ensure_safe_subpath_no_symlinks(repo_root, docs_dir)

    schema_version = section.get("schema_version")
    if isinstance(schema_version, bool) or schema_version != CONFIG_SCHEMA_VERSION:
        raise ScoutUsageError(
            f"Unsupported [project_scout].schema_version in {rel_path!r}: "
            f"expected {CONFIG_SCHEMA_VERSION}, got {schema_version!r}."
        )

    raw_slices = section.get("optional_slices", [])
    if not isinstance(raw_slices, list) or not all(isinstance(s, str) for s in raw_slices):
        raise ScoutUsageError(f"[project_scout].optional_slices in {rel_path!r} must be a list of strings.")
    invalid_slices = [s for s in raw_slices if s not in VALID_OPTIONAL_SLICES]
    if invalid_slices:
        raise ScoutUsageError(
            f"Unsupported [project_scout].optional_slices in {rel_path!r}: {invalid_slices}. "
            f"Supported: {sorted(VALID_OPTIONAL_SLICES)}."
        )

    raw_excludes = section.get("exclude_paths", [])
    if not isinstance(raw_excludes, list) or not all(isinstance(p, str) for p in raw_excludes):
        raise ScoutUsageError(f"[project_scout].exclude_paths in {rel_path!r} must be a list of strings.")
    cleaned_excludes: List[str] = []
    for entry in raw_excludes:
        if entry.startswith("/") or _WINDOWS_DRIVE_RE.match(entry) or ".." in entry.replace("\\", "/").split("/"):
            raise ScoutUsageError(f"Invalid exclude_paths entry in {rel_path!r}: {entry!r}")
        cleaned = normalize_rel_path(entry).strip("/")
        if cleaned:
            cleaned_excludes.append(cleaned)

    return DocsConfig(
        config_path=norm,
        docs_dir=docs_dir,
        schema_version=CONFIG_SCHEMA_VERSION,
        optional_slices=tuple(dict.fromkeys(raw_slices)),
        exclude_paths=tuple(dict.fromkeys(cleaned_excludes)),
    )


def load_docs_config(
    repo_root: Path,
    inventory: Sequence[str],
    config_override: Optional[str] = None,
) -> Optional[DocsConfig]:
    """Discover and validate <docs_dir>/docs.toml containing [project_scout].

    Discovery order:
      1. Explicit config_override (--config <path>).
      2. res/docs/docs.toml, then docs/docs.toml.
      3. Any tracked **/docs.toml in inventory (and root docs.toml to catch forbidden placement).

    Unrelated docs.toml files lacking [project_scout] are ignored. Multiple files
    containing [project_scout] raise ScoutUsageError (exit code 2).
    """
    if config_override is not None:
        return _validate_docs_config_file(repo_root, config_override, strict=True)

    candidates: List[str] = []
    for default_path in DEFAULT_CONFIG_CANDIDATES:
        candidates.append(default_path)

    for rel in inventory:
        norm = normalize_rel_path(rel)
        if norm.rsplit("/", 1)[-1] == "docs.toml" and norm not in candidates:
            candidates.append(norm)

    if "docs.toml" not in candidates and (repo_root.resolve() / "docs.toml").exists():
        candidates.append("docs.toml")

    matches: List[DocsConfig] = []
    for candidate in candidates:
        full = repo_root.resolve() / candidate
        if not full.exists() and not full.is_symlink():
            continue
        cfg = _validate_docs_config_file(repo_root, candidate, strict=False)
        if cfg is not None:
            matches.append(cfg)

    if not matches:
        return None

    if len(matches) > 1:
        found = ", ".join(cfg.config_path for cfg in matches)
        raise ScoutUsageError(
            f"Multiple docs.toml files contain [project_scout] ({found}); specify --config <path>."
        )

    return matches[0]


def redact_run_config_env(env_map: Dict[str, str]) -> Tuple[List[str], int]:
    """Strip env values and return sorted env key names plus redaction count."""
    keys = sorted(k for k in env_map if k.strip())
    redacted_count = sum(1 for k, v in env_map.items() if k.strip() and v != "")
    return keys, redacted_count


def _is_secret_flag_name(flag_name: str) -> bool:
    lower = flag_name.lower()
    return any(keyword in lower for keyword in SECRET_FLAG_KEYWORDS)


def redact_run_config_args(args_list: Sequence[str]) -> Tuple[List[str], int]:
    """Redact secret-like CLI flags (--flag=val, --flag val, -Dkey=val) in-process.

    Returns:
        A tuple of (sanitized_args, redacted_count).
    """
    sanitized: List[str] = []
    redacted_count = 0
    idx = 0
    total = len(args_list)

    while idx < total:
        token = args_list[idx]

        # Handle -Dkey=value JVM system properties.
        if token.startswith("-D") and "=" in token:
            prop_key, prop_val = token[2:].split("=", 1)
            if _is_secret_flag_name(prop_key) and prop_val != "":
                sanitized.append(f"-D{prop_key}=<REDACTED>")
                redacted_count += 1
            else:
                sanitized.append(token)
            idx += 1
            continue

        # Handle --flag=value or -flag=value or KEY=value.
        if "=" in token:
            left, right = token.split("=", 1)
            flag_key = left.lstrip("-")
            if _is_secret_flag_name(flag_key) and right != "":
                sanitized.append(f"{left}=<REDACTED>")
                redacted_count += 1
            else:
                sanitized.append(token)
            idx += 1
            continue

        # Handle two-token --flag value form.
        if token.startswith("-") and _is_secret_flag_name(token.lstrip("-")):
            sanitized.append(token)
            if idx + 1 < total:
                sanitized.append("<REDACTED>")
                redacted_count += 1
                idx += 2
                continue

        sanitized.append(token)
        idx += 1

    return sanitized, redacted_count
