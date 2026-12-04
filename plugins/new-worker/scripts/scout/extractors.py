"""Data-driven symbol, entry-point, and first-sentence doc-comment extractors."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Dict, List, Optional, Sequence, Tuple

from scout.config_security import (
    is_code_file,
    is_safe_repo_file,
    is_test_file,
    normalize_rel_path,
    safe_read_text,
)

MAX_EXTRACT_FILE_BYTES = 256 * 1024
MAX_SUMMARY_CHARS = 120
VALID_ENTRYPOINT_KINDS = frozenset({"http_route", "cli", "main", "lifecycle"})

SHARED_CODE_PREFIXES = (
    "shared/",
    "common/",
    "core/",
    "types/",
    "pkg/",
    "lib/",
    "internal/domain/",
    "src/types/",
    "src/shared/",
    "src/core/",
    "packages/shared/",
    "packages/common/",
    "packages/types/",
)

SYMBOL_FAMILY_BY_EXTENSION: Dict[str, str] = {
    ".ts": "ts_js",
    ".tsx": "ts_js",
    ".js": "ts_js",
    ".jsx": "ts_js",
    ".mjs": "ts_js",
    ".cjs": "ts_js",
    ".rs": "rs",
    ".cs": "cs",
    ".go": "go",
    ".java": "jvm",
    ".kt": "jvm",
    ".kts": "jvm",
    ".py": "py",
    ".php": "php",
    ".c": "c_cpp",
    ".h": "c_cpp",
    ".cpp": "c_cpp",
    ".hpp": "c_cpp",
    ".cc": "c_cpp",
    ".hh": "c_cpp",
    ".cxx": "c_cpp",
}

# Why + How: Unified declarative symbol-extraction pattern table
#
# Why:
#   One line-anchored regex table per language family keeps symbol extraction
#   fast (zero external AST dependencies) and shared between Shared Symbol Index
#   and per-file extraction across TS/JS, Rust, C#, Go, JVM, Python, PHP, and C++.
#
# How:
#   Each pattern captures the declaration name in group("name") when available
#   and matches only exported/public declarations so internal helpers stay out.
#
# Example:
#   Input (cs): "public sealed class InventoryController : MonoBehaviour {"
#   Output:     SymbolSummary(signature="public sealed class InventoryController : MonoBehaviour", name="InventoryController")
SYMBOL_PATTERNS: Dict[str, Tuple[re.Pattern[str], ...]] = {
    "ts_js": (
        re.compile(
            r"^\s*export\s+(?:default\s+)?(?:async\s+)?"
            r"(?:function\*?|class|interface|type|enum|const|let|abstract\s+class)"
            r"\s+(?P<name>[A-Za-z_$][\w$]*)"
        ),
        re.compile(r"^\s*export\s*\{(?P<name>[^}]+)\}"),
    ),
    "rs": (
        re.compile(
            r"^\s*pub(?:\(crate\))?\s+(?:async\s+|unsafe\s+)?"
            r"(?:fn|struct|enum|trait|type|mod|const|static)\s+(?P<name>[A-Za-z_]\w*)"
        ),
    ),
    "cs": (
        re.compile(
            r"^\s*(?:public|internal)\s+"
            r"(?:(?:static|sealed|abstract|partial|readonly|ref|unsafe|new)\s+)*"
            r"(?:class|record(?:\s+struct|\s+class)?|struct|interface|enum|delegate)\s+"
            r"(?P<name>[A-Za-z_]\w*)"
        ),
        re.compile(
            r"^\s*(?:public|internal)\s+"
            r"(?:(?:static|async|virtual|override|sealed|abstract|extern|new)\s+)*"
            r"[A-Za-z_][\w<>,\.\?\s\[\]]*\s+(?P<name>[A-Za-z_]\w*)\s*(?:<[^>]+>)?\s*\("
        ),
    ),
    "go": (
        re.compile(r"^func\s+(?:\([^)]+\)\s+)?(?P<name>[A-Z]\w*)\s*\("),
        re.compile(r"^type\s+(?P<name>[A-Z]\w*)\b"),
    ),
    "jvm": (
        re.compile(
            r"^\s*(?:public\s+|sealed\s+|data\s+|abstract\s+|final\s+|open\s+)*"
            r"(?:class|interface|record|enum|object)\s+(?P<name>[A-Za-z_]\w*)"
        ),
        re.compile(r"^\s*(?:public\s+|suspend\s+|inline\s+)*fun\s+(?P<name>[A-Za-z_]\w*)\s*\("),
    ),
    "py": (
        re.compile(r"^(?:async\s+)?(?:def|class)\s+(?P<name>(?!_)[A-Za-z_]\w*)\s*[\(:]"),
    ),
    "php": (
        re.compile(
            r"^\s*(?:final\s+|abstract\s+|readonly\s+)*"
            r"(?:class|interface|trait|enum|function)\s+(?P<name>[A-Za-z_]\w*)"
        ),
    ),
    "c_cpp": (
        re.compile(
            r"^\s*(?:template\s*<[^>]+>\s*)?"
            r"(?:class|struct|enum(?:\s+class)?)\s+(?P<name>[A-Za-z_]\w*)"
        ),
    ),
}

# Attribute / decorator lines that may sit between a doc comment and a declaration.
_DECORATOR_LINE_RE = re.compile(r"^\s*(?:@[\w.]+|\[[^\]]+\]|#\[[^\]]+\])")

# Doc-comment cleanup regexes.
_DOC_TAG_LINE_RE = re.compile(
    r"^(?:@(?:param|throws|throw|exception|example|return|returns|see|deprecated|since|author)\b|"
    r"(?:Args|Arguments|Parameters|Returns|Raises|Yields|Examples?)\s*:)",
    re.IGNORECASE,
)
_XML_PARAM_BLOCK_RE = re.compile(
    r"<(?:param|typeparam|returns|exception|remarks|example)[^>]*>.*?</(?:param|typeparam|returns|exception|remarks|example)>",
    re.IGNORECASE | re.DOTALL,
)
_XML_TAG_RE = re.compile(r"<[^>]+>")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

# Entry-point patterns grouped by language family.
_TS_HTTP_CALL_RE = re.compile(
    r"\b(?:app|router|server|fastify|api|hono)\.(get|post|put|patch|delete|options|head)\s*\(\s*['\"]([^'\"]+)['\"]",
    re.IGNORECASE,
)
_TS_NEST_DECORATOR_RE = re.compile(
    r"^\s*@(Get|Post|Put|Patch|Delete|Options|Head)\s*\(\s*(?:['\"]([^'\"]*)['\"])?\s*\)"
)
_TS_NEXT_ROUTE_RE = re.compile(
    r"^\s*export\s+(?:async\s+)?function\s+(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s*\("
)
_TS_CLI_CMD_RE = re.compile(r"\.command\s*\(\s*['\"]([^'\"]+)['\"]")
_TS_MAIN_RE = re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+(main)\s*\(")

_RS_MAIN_RE = re.compile(r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+(main)\s*\(")
_RS_HTTP_ATTR_RE = re.compile(
    r"^\s*#\[\s*(?:actix_web::|rocket::)?(get|post|put|patch|delete)\s*\(\s*\"([^\"]+)\"",
    re.IGNORECASE,
)
_RS_AXUM_ROUTE_RE = re.compile(
    r"\.route\s*\(\s*\"([^\"]+)\"\s*,\s*(?:[\w:]+::)?(get|post|put|patch|delete)\s*\(",
    re.IGNORECASE,
)
_RS_CLAP_RE = re.compile(r"^\s*#\[(?:derive\([^)]*\bParser\b|command\()")

_CS_HTTP_ATTR_RE = re.compile(
    r"^\s*\[Http(Get|Post|Put|Patch|Delete)(?:\(\s*\"([^\"]*)\"\s*\))?\]"
)
_CS_MINIMAL_API_RE = re.compile(
    r"\.Map(Get|Post|Put|Patch|Delete)\s*\(\s*\"([^\"]+)\""
)
_CS_MAIN_RE = re.compile(
    r"^\s*(?:public\s+|private\s+|internal\s+)?static\s+(?:async\s+)?(?:Task(?:<int>)?|void|int)\s+(Main)\s*\("
)
_CS_UNITY_CLASS_RE = re.compile(
    r"^\s*(?:public|internal)?\s*(?:sealed\s+|abstract\s+|partial\s+)*class\s+([A-Za-z_]\w*)\s*:\s*[^\{]*\b(MonoBehaviour|ScriptableObject)\b"
)
_CS_GODOT_CLASS_RE = re.compile(
    r"^\s*(?:public|internal)?\s*(?:sealed\s+|abstract\s+|partial\s+)*class\s+([A-Za-z_]\w*)\s*:\s*[^\{]*\b(Node|Node2D|Node3D|Control|CharacterBody2D|CharacterBody3D|Area2D|Area3D|Resource)\b"
)
_CS_GODOT_LIFECYCLE_RE = re.compile(
    r"^\s*(?:public|protected)\s+override\s+void\s+(_Ready|_Process|_PhysicsProcess|_EnterTree)\s*\("
)
_CS_METHOD_NAME_RE = re.compile(
    r"^\s*(?:public|internal|private|protected)\s+[\w<>,\.\?\s\[\]]+\s+([A-Za-z_]\w*)\s*\("
)

_GO_MAIN_RE = re.compile(r"^func\s+(main)\s*\(\s*\)")
_GO_HTTP_HANDLE_RE = re.compile(
    r'\.Handle(?:Func)?\s*\(\s*"((?:(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+)?/[^"]*)"\s*,'
)
_GO_ROUTER_METHOD_RE = re.compile(
    r'\.(GET|POST|PUT|PATCH|DELETE|Get|Post|Put|Patch|Delete)\s*\(\s*"(/[^"]*)"\s*,'
)
_GO_COBRA_RE = re.compile(r'Use:\s*"([^"]+)"')

_JVM_MAIN_RE = re.compile(
    r"^\s*(?:public\s+static\s+void\s+(main)\s*\(|(?:suspend\s+)?fun\s+(main)\s*\()"
)
_JVM_SPRING_MAP_RE = re.compile(
    r"^\s*@(GetMapping|PostMapping|PutMapping|PatchMapping|DeleteMapping|RequestMapping)\s*(?:\(([^)]*)\))?"
)
_JVM_JAXRS_PATH_RE = re.compile(r"^\s*@Path\s*\(\s*\"([^\"]+)\"\s*\)")
_JVM_PICOCLI_RE = re.compile(r"^\s*@Command\s*\([^)]*name\s*=\s*\"([^\"]+)\"")
_JVM_DECL_NAME_RE = re.compile(
    r"^\s*(?:public\s+|protected\s+|private\s+|override\s+|suspend\s+|final\s+|static\s+)*"
    r"(?:(?:class|interface|object|fun)\s+([A-Za-z_]\w*)|[\w<>,\.\?\[\]]+\s+([A-Za-z_]\w*)\s*\()"
)

_PY_MAIN_DEF_RE = re.compile(r"^(?:async\s+)?def\s+(main)\s*\(")
_PY_MAIN_GUARD_RE = re.compile(r"""^if\s+__name__\s*==\s*['"]__main__['"]\s*:""")
_PY_ROUTE_RE = re.compile(
    r"""^\s*@\w+\.(get|post|put|patch|delete|route)\s*\(\s*['"]([^'"]+)['"]""",
    re.IGNORECASE,
)
_PY_CLICK_CMD_RE = re.compile(r"^\s*@(?:click|cli|app)\.command\b")
_PY_DEF_NAME_RE = re.compile(r"^(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(")

_CCPP_MAIN_RE = re.compile(r"^\s*int\s+(main)\s*\(")


@dataclass(frozen=True)
class Entrypoint:
    """Executable, route, CLI, or engine lifecycle entry point extracted from source."""

    kind: str
    label: str
    path: str
    symbol: str
    summary: str = ""


@dataclass(frozen=True)
class SymbolSummary:
    """Public or exported declaration signature paired with its leading doc summary."""

    signature: str
    name: str
    summary: str = ""


@dataclass
class FileExtraction:
    """Unified static extraction result for one source file."""

    rel_path: str
    module_doc: str = ""
    symbols: List[SymbolSummary] = field(default_factory=list)
    entrypoints: List[Entrypoint] = field(default_factory=list)


@dataclass
class SharedSkeleton:
    """Compact exported symbol signatures for a shared or core module."""

    path: str
    symbols: List[str] = field(default_factory=list)


def summarize_doc_comment(raw_comment: str, max_chars: int = MAX_SUMMARY_CHARS) -> str:
    """Extract the first summary sentence of a doc comment, capped at max_chars.

    Strips comment delimiters, XML doc tags, and parameter/throws/example tags so
    summaries remain concise single-sentence descriptions.
    """
    if not raw_comment or not raw_comment.strip():
        return ""

    # Remove XML parameter/throws/remarks blocks before stripping tags.
    cleaned_raw = _XML_PARAM_BLOCK_RE.sub(" ", raw_comment)
    cleaned_raw = _XML_TAG_RE.sub(" ", cleaned_raw)

    kept_lines: List[str] = []
    for raw_line in cleaned_raw.splitlines():
        line = raw_line.strip()
        line = re.sub(r"^/\*\*+", "", line)
        line = re.sub(r"\*+/$", "", line)
        line = re.sub(r"^///+!?|^//+|^#+\s*|^\*\s?", "", line)
        line = line.strip().strip('"""').strip("'''").strip()
        if not line:
            if kept_lines:
                break
            continue
        if _DOC_TAG_LINE_RE.match(line):
            break
        kept_lines.append(line)

    if not kept_lines:
        return ""

    collapsed = re.sub(r"\s+", " ", " ".join(kept_lines)).strip()
    if not collapsed:
        return ""

    first_sentence = _SENTENCE_SPLIT_RE.split(collapsed, maxsplit=1)[0].strip()
    if len(first_sentence) > max_chars:
        return first_sentence[: max_chars - 3].rstrip() + "..."
    return first_sentence


def _extract_leading_doc_comment(lines: Sequence[str], target_idx: int) -> str:
    """Walk upward from target_idx (skipping decorators/attributes) to collect a doc comment."""
    idx = target_idx - 1
    while idx >= 0 and (not lines[idx].strip() or _DECORATOR_LINE_RE.match(lines[idx])):
        if not lines[idx].strip():
            # Allow at most one blank line only if immediately above a decorator; stop otherwise.
            if idx == target_idx - 1:
                return ""
            break
        idx -= 1

    if idx < 0:
        return ""

    stripped = lines[idx].strip()

    # Case 1: Block comment ending on idx (/** ... */)
    if stripped.endswith("*/"):
        block: List[str] = []
        while idx >= 0:
            block.append(lines[idx])
            if "/**" in lines[idx] or "/*" in lines[idx]:
                break
            idx -= 1
        block.reverse()
        raw = "\n".join(block)
        if "/**" in raw or "/*!" in raw:
            return summarize_doc_comment(raw)
        return ""

    # Case 2: Consecutive /// or // lines (Rust, C#, Go, JS/TS)
    if stripped.startswith(("///", "//")):
        prefix = "///" if stripped.startswith("///") else "//"
        block = []
        while idx >= 0 and lines[idx].strip().startswith(prefix):
            block.append(lines[idx])
            idx -= 1
        block.reverse()
        return summarize_doc_comment("\n".join(block))

    return ""


def _extract_python_docstring(lines: Sequence[str], start_idx: int) -> str:
    """Extract a Python triple-quoted docstring starting at or right after start_idx."""
    idx = start_idx
    total = len(lines)
    while idx < total and not lines[idx].strip():
        idx += 1
    if idx >= total:
        return ""

    first = lines[idx].strip()
    quote = '"""' if first.startswith('"""') else ("'''" if first.startswith("'''") else "")
    if not quote:
        return ""

    if first.count(quote) >= 2 and len(first) >= 6:
        return summarize_doc_comment(first)

    collected = [first]
    idx += 1
    while idx < total and len(collected) < 12:
        collected.append(lines[idx])
        if quote in lines[idx]:
            break
        idx += 1
    return summarize_doc_comment("\n".join(collected))


def _extract_module_doc(lines: Sequence[str], family: str) -> str:
    """Extract top-of-file module doc comment or docstring."""
    if not lines:
        return ""
    idx = 0
    if lines[0].startswith("#!"):
        idx = 1
    while idx < len(lines) and not lines[idx].strip():
        idx += 1
    if idx >= len(lines):
        return ""

    if family == "py":
        return _extract_python_docstring(lines, idx)

    first = lines[idx].strip()
    if first.startswith(("/**", "/*!")):
        block: List[str] = []
        while idx < len(lines) and len(block) < 15:
            block.append(lines[idx])
            if "*/" in lines[idx]:
                break
            idx += 1
        return summarize_doc_comment("\n".join(block))

    if first.startswith(("//!", "///")):
        prefix = "//!" if first.startswith("//!") else "///"
        block = []
        while idx < len(lines) and lines[idx].strip().startswith(prefix) and len(block) < 12:
            block.append(lines[idx])
            idx += 1
        return summarize_doc_comment("\n".join(block))

    return ""


def _next_decl_name(lines: Sequence[str], start_idx: int, pattern: re.Pattern[str]) -> str:
    """Look ahead up to 4 lines for a method/function/class symbol name."""
    for offset in range(1, 5):
        pos = start_idx + offset
        if pos >= len(lines):
            break
        m = pattern.match(lines[pos])
        if m:
            for grp in m.groups():
                if grp:
                    return grp
    return ""


def _extract_entrypoints(
    rel_path: str,
    family: str,
    lines: Sequence[str],
    module_doc: str,
) -> List[Entrypoint]:
    """Extract coarse executable, route, CLI, and lifecycle entry points."""
    found: List[Entrypoint] = []
    seen_keys: set[Tuple[str, str, str]] = set()

    def add_ep(kind: str, label: str, symbol: str, summary: str) -> None:
        if kind not in VALID_ENTRYPOINT_KINDS:
            return
        clean_label = re.sub(r"\s+", " ", label).strip()[:120]
        clean_sym = symbol.strip()[:80] or Path(rel_path).stem
        key = (kind, clean_label, clean_sym)
        if key in seen_keys:
            return
        seen_keys.add(key)
        found.append(
            Entrypoint(
                kind=kind,
                label=clean_label,
                path=rel_path,
                symbol=clean_sym,
                summary=summary or module_doc,
            )
        )

    basename = rel_path.rsplit("/", 1)[-1]
    lower_base = basename.lower()

    # C# Program.cs top-level entry point detection.
    if family == "cs" and lower_base == "program.cs":
        has_explicit_main = any(_CS_MAIN_RE.match(ln) for ln in lines)
        if not has_explicit_main and any(ln.strip() and not ln.strip().startswith("//") for ln in lines):
            add_ep("main", "Program.cs (top-level)", "Program", module_doc)

    # Node/CLI bin entry point with shebang.
    if family == "ts_js" and lines and lines[0].startswith("#!/usr/bin/env node"):
        add_ep("cli", f"CLI {basename}", Path(rel_path).stem, module_doc)

    for idx, line in enumerate(lines):
        if family == "ts_js":
            m_http = _TS_HTTP_CALL_RE.search(line)
            if m_http:
                method, route = m_http.group(1).upper(), m_http.group(2)
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("http_route", f"{method} {route}", Path(rel_path).stem, doc)
                continue

            m_nest = _TS_NEST_DECORATOR_RE.match(line)
            if m_nest:
                method = m_nest.group(1).upper()
                route = m_nest.group(2) or "/"
                sym = _next_decl_name(
                    lines, idx, re.compile(r"^\s*(?:public\s+)?(?:async\s+)?([A-Za-z_$][\w$]*)\s*\(")
                )
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("http_route", f"{method} {route}", sym, doc)
                continue

            if lower_base in ("route.ts", "route.js", "route.tsx", "route.jsx"):
                m_next = _TS_NEXT_ROUTE_RE.match(line)
                if m_next:
                    verb = m_next.group(1)
                    doc = _extract_leading_doc_comment(lines, idx)
                    add_ep("http_route", f"{verb} /{rel_path.rsplit('/', 1)[0]}", verb, doc)
                    continue

            m_cli = _TS_CLI_CMD_RE.search(line)
            if m_cli:
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("cli", f"command {m_cli.group(1)}", Path(rel_path).stem, doc)
                continue

            m_main = _TS_MAIN_RE.match(line)
            if m_main:
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("main", "main()", m_main.group(1), doc)

        elif family == "rs":
            m_main = _RS_MAIN_RE.match(line)
            if m_main:
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("main", "fn main()", "main", doc)
                continue

            m_http = _RS_HTTP_ATTR_RE.match(line)
            if m_http:
                method, route = m_http.group(1).upper(), m_http.group(2)
                sym = _next_decl_name(
                    lines, idx, re.compile(r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+([A-Za-z_]\w*)\s*\(")
                )
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("http_route", f"{method} {route}", sym, doc)
                continue

            m_axum = _RS_AXUM_ROUTE_RE.search(line)
            if m_axum:
                route, method = m_axum.group(1), m_axum.group(2).upper()
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("http_route", f"{method} {route}", Path(rel_path).stem, doc)
                continue

            if _RS_CLAP_RE.match(line):
                sym = _next_decl_name(
                    lines, idx, re.compile(r"^\s*(?:pub\s+)?(?:struct|enum)\s+([A-Za-z_]\w*)")
                )
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("cli", f"CLI {sym or Path(rel_path).stem}", sym, doc)

        elif family == "cs":
            m_main = _CS_MAIN_RE.match(line)
            if m_main:
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("main", "Main()", "Main", doc)
                continue

            m_http = _CS_HTTP_ATTR_RE.match(line)
            if m_http:
                verb = m_http.group(1).upper()
                route = m_http.group(2) or "/"
                sym = _next_decl_name(lines, idx, _CS_METHOD_NAME_RE)
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("http_route", f"{verb} {route}", sym, doc)
                continue

            m_min = _CS_MINIMAL_API_RE.search(line)
            if m_min:
                verb, route = m_min.group(1).upper(), m_min.group(2)
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("http_route", f"{verb} {route}", Path(rel_path).stem, doc)
                continue

            m_unity = _CS_UNITY_CLASS_RE.match(line)
            if m_unity:
                cls_name, base_cls = m_unity.group(1), m_unity.group(2)
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("lifecycle", f"Unity {base_cls}", cls_name, doc)
                continue

            m_godot = _CS_GODOT_CLASS_RE.match(line)
            if m_godot:
                cls_name, base_cls = m_godot.group(1), m_godot.group(2)
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("lifecycle", f"Godot {base_cls}", cls_name, doc)
                continue

            m_glife = _CS_GODOT_LIFECYCLE_RE.match(line)
            if m_glife:
                hook = m_glife.group(1)
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("lifecycle", f"Godot {hook}()", hook, doc)

        elif family == "go":
            m_main = _GO_MAIN_RE.match(line)
            if m_main:
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("main", "func main()", "main", doc)
                continue

            m_handle = _GO_HTTP_HANDLE_RE.search(line)
            if m_handle:
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("http_route", f"HTTP {m_handle.group(1)}", Path(rel_path).stem, doc)
                continue

            m_rm = _GO_ROUTER_METHOD_RE.search(line)
            if m_rm:
                verb, route = m_rm.group(1).upper(), m_rm.group(2)
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("http_route", f"{verb} {route}", Path(rel_path).stem, doc)
                continue

            m_cobra = _GO_COBRA_RE.search(line)
            if m_cobra:
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("cli", f"cobra {m_cobra.group(1)}", Path(rel_path).stem, doc)

        elif family == "jvm":
            m_main = _JVM_MAIN_RE.match(line)
            if m_main:
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("main", "main()", "main", doc)
                continue

            m_spring = _JVM_SPRING_MAP_RE.match(line)
            if m_spring:
                ann = m_spring.group(1)
                args_text = m_spring.group(2) or ""
                verb = ann.replace("Mapping", "").upper()
                if verb == "REQUEST":
                    verb = "HTTP"
                path_match = re.search(r"\"([^\"]+)\"", args_text)
                route = path_match.group(1) if path_match else "/"
                sym = _next_decl_name(lines, idx, _JVM_DECL_NAME_RE)
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("http_route", f"{verb} {route}", sym, doc)
                continue

            m_jax = _JVM_JAXRS_PATH_RE.match(line)
            if m_jax:
                sym = _next_decl_name(lines, idx, _JVM_DECL_NAME_RE)
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("http_route", f"HTTP {m_jax.group(1)}", sym, doc)
                continue

            m_cli = _JVM_PICOCLI_RE.match(line)
            if m_cli:
                sym = _next_decl_name(lines, idx, _JVM_DECL_NAME_RE)
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("cli", f"CLI {m_cli.group(1)}", sym, doc)

        elif family == "py":
            m_main = _PY_MAIN_DEF_RE.match(line)
            if m_main:
                doc = _extract_python_docstring(lines, idx + 1)
                add_ep("main", "def main()", "main", doc)
                continue

            if _PY_MAIN_GUARD_RE.match(line):
                add_ep("main", "__main__", Path(rel_path).stem, module_doc)
                continue

            m_route = _PY_ROUTE_RE.match(line)
            if m_route:
                verb = m_route.group(1).upper()
                if verb == "ROUTE":
                    verb = "HTTP"
                route = m_route.group(2)
                sym = _next_decl_name(lines, idx, _PY_DEF_NAME_RE)
                doc = _extract_python_docstring(lines, idx + 2)
                add_ep("http_route", f"{verb} {route}", sym, doc)
                continue

            if _PY_CLICK_CMD_RE.match(line):
                sym = _next_decl_name(lines, idx, _PY_DEF_NAME_RE)
                doc = _extract_python_docstring(lines, idx + 2)
                add_ep("cli", f"click {sym or Path(rel_path).stem}", sym, doc)

        elif family == "c_cpp":
            if _CCPP_MAIN_RE.match(line):
                doc = _extract_leading_doc_comment(lines, idx)
                add_ep("main", "int main()", "main", doc)

    return found


def is_shared_module_path(rel_path: str) -> bool:
    """Return True if rel_path belongs to a shared, common, core, or types module."""
    norm = normalize_rel_path(rel_path).lower()
    if norm.startswith(SHARED_CODE_PREFIXES):
        return True
    parts = norm.split("/")
    return any(seg in {"shared", "common", "types"} for seg in parts[:-1])


def extract_file(
    repo_root: Path,
    rel_path: str,
    truncation_events: List[str],
    *,
    scoped_engine_noise: bool = False,
) -> Optional[FileExtraction]:
    """Extract module doc, public symbols, and entry points from one source file."""
    if not is_safe_repo_file(repo_root, rel_path, scoped_engine_noise=scoped_engine_noise):
        return None

    ext = Path(normalize_rel_path(rel_path).lower()).suffix
    family = SYMBOL_FAMILY_BY_EXTENSION.get(ext)
    if not family:
        return None

    full = repo_root.resolve() / normalize_rel_path(rel_path)
    try:
        file_size = full.stat().st_size
    except OSError:
        return None

    if file_size > MAX_EXTRACT_FILE_BYTES:
        truncation_events.append(
            f"oversized_file_skipped:{rel_path} ({file_size}B > {MAX_EXTRACT_FILE_BYTES}B)"
        )
        return None

    text = safe_read_text(
        repo_root,
        rel_path,
        max_bytes=MAX_EXTRACT_FILE_BYTES,
        scoped_engine_noise=scoped_engine_noise,
    )
    if not text:
        return None

    lines = text.splitlines()
    module_doc = _extract_module_doc(lines, family)
    patterns = SYMBOL_PATTERNS[family]

    symbols: List[SymbolSummary] = []
    seen_sigs: set[str] = set()
    for idx, raw_line in enumerate(lines):
        for pat in patterns:
            m = pat.search(raw_line)
            if not m:
                continue
            cleaned = raw_line.strip().rstrip("{").rstrip(":").strip()
            if len(cleaned) > 100:
                cleaned = cleaned[:97] + "..."
            if not cleaned or cleaned in seen_sigs:
                break
            seen_sigs.add(cleaned)
            name = (m.groupdict().get("name") or cleaned).strip()
            if family == "py":
                doc = _extract_python_docstring(lines, idx + 1)
            else:
                doc = _extract_leading_doc_comment(lines, idx)
            symbols.append(SymbolSummary(signature=cleaned, name=name, summary=doc))
            break
        if len(symbols) >= 25:
            break

    entrypoints = _extract_entrypoints(rel_path, family, lines, module_doc)
    return FileExtraction(
        rel_path=rel_path,
        module_doc=module_doc,
        symbols=symbols,
        entrypoints=entrypoints,
    )


def extract_repository_entrypoints(
    repo_root: Path,
    inventory: Sequence[str],
    truncation_events: List[str],
    *,
    scoped_engine_noise: bool = False,
) -> Tuple[List[Entrypoint], int]:
    """Extract deterministically sorted entry points across non-test source files."""
    entrypoints: List[Entrypoint] = []
    files_parsed = 0

    for rel in inventory:
        if not is_code_file(rel) or is_test_file(rel):
            continue
        ext = Path(rel.lower()).suffix
        if ext not in SYMBOL_FAMILY_BY_EXTENSION:
            continue
        extraction = extract_file(
            repo_root,
            rel,
            truncation_events,
            scoped_engine_noise=scoped_engine_noise,
        )
        if extraction is None:
            continue
        files_parsed += 1
        entrypoints.extend(extraction.entrypoints)

    entrypoints.sort(key=lambda ep: (ep.path, ep.kind, ep.label, ep.symbol))
    return entrypoints, files_parsed


def extract_shared_skeletons(
    repo_root: Path,
    inventory: Sequence[str],
    *,
    scoped_engine_noise: bool = False,
) -> List[SharedSkeleton]:
    """Extract compact exported symbol lists for shared/core modules."""
    candidates = [
        rel
        for rel in inventory
        if is_shared_module_path(rel) and is_code_file(rel) and not is_test_file(rel)
    ]
    candidates.sort(
        key=lambda p: (
            0 if normalize_rel_path(p).lower().startswith(SHARED_CODE_PREFIXES) else 1,
            p,
        )
    )

    skeletons: List[SharedSkeleton] = []
    total_lines = 0
    total_chars = 0
    ignored_truncations: List[str] = []

    for rel in candidates:
        if len(skeletons) >= 8 or total_lines >= 60 or total_chars >= 2000:
            break
        extraction = extract_file(
            repo_root,
            rel,
            ignored_truncations,
            scoped_engine_noise=scoped_engine_noise,
        )
        if extraction is None or not extraction.symbols:
            continue

        matched = [sym.signature for sym in extraction.symbols[:10]]
        remaining_lines = 60 - total_lines
        trimmed = matched[:remaining_lines]
        block_chars = sum(len(line) + 1 for line in trimmed) + len(rel) + 4
        if total_chars + block_chars > 2000 and skeletons:
            break

        skeletons.append(SharedSkeleton(path=rel, symbols=trimmed))
        total_lines += len(trimmed)
        total_chars += block_chars

    return skeletons
