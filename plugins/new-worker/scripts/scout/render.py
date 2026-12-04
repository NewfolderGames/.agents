"""Consumer-specific Markdown and JSON renderers with untrusted-data framing."""

from __future__ import annotations

from dataclasses import asdict
import json
import re
from typing import List, Optional

from scout.commands import CheckReport, DoctorReport, ProjectMapIR, SyncReport

SNAPSHOT_MAX_BYTES = 16 * 1024
ENTRYPOINTS_MAX_ROWS = 250
ENTRYPOINTS_MAX_BYTES = 32 * 1024
AUTO_GENERATED_BANNER = "<!-- AUTO-GENERATED — DO NOT EDIT -->"

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_UNTRUSTED_START = "<<<UNTRUSTED_REPO_DATA"
_UNTRUSTED_END = "UNTRUSTED_REPO_DATA>>>"


def sanitize_untrusted_text(text: str) -> str:
    """Strip control characters and triple-backtick fences from extracted repo text."""
    if not text:
        return ""
    cleaned = _CONTROL_CHAR_RE.sub("", text)
    cleaned = cleaned.replace("```", "'''")
    cleaned = cleaned.replace(_UNTRUSTED_START, "[UNTRUSTED_START]")
    cleaned = cleaned.replace(_UNTRUSTED_END, "[UNTRUSTED_END]")
    return cleaned


def frame_untrusted_block(text: str) -> str:
    """Wrap sanitized untrusted repository text inside explicit boundary markers."""
    safe = sanitize_untrusted_text(text).strip()
    return f"{_UNTRUSTED_START}\n{safe}\n{_UNTRUSTED_END}"


def _escape_md_cell(text: str) -> str:
    safe = sanitize_untrusted_text(text).replace("\r", " ").replace("\n", " ")
    safe = safe.replace("|", "\\|")
    return re.sub(r"\s+", " ", safe).strip()


def _truncate_utf8_to_budget(text: str, max_bytes: int, marker: str) -> tuple[str, bool]:
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text, False

    marker_bytes = len(marker.encode("utf-8"))
    if max_bytes <= marker_bytes:
        return encoded[:max_bytes].decode("utf-8", errors="ignore"), True

    budget = max_bytes - marker_bytes
    sliced = encoded[:budget].decode("utf-8", errors="ignore")
    last_newline = sliced.rfind("\n")
    if last_newline > 0:
        sliced = sliced[:last_newline]
    return sliced.rstrip() + marker, True


def render_digest_markdown(ir: ProjectMapIR, max_digest_bytes: int = 12000) -> str:
    """Render bounded Shared Repo Digest Markdown for Layer 2 orientation."""
    lines: List[str] = [
        "## Shared Repo Digest",
        f"- **Repository**: `{ir.repo.name}` (`{ir.repo.root}`)",
        f"- **Opt-In Config**: `{ir.repo.opt_in_config or 'None (read-only scratch mode)'}`",
        (
            f"- **Git State**: `{ir.git.branch}` @ `{ir.git.head_sha}` "
            f"({ir.git.dirty_summary})"
        ),
        f"- **Scope**: `{ir.scope or 'Full Onboarding'}`",
        (
            f"- **Inventory**: {ir.inventory.total_files} tracked/non-ignored files "
            f"({ir.inventory.source_files} source, "
            f"{ir.inventory.test_files} test, "
            f"{ir.inventory.doc_ci_files} doc/CI)"
        ),
    ]

    if ir.inventory.languages:
        lang_str = ", ".join(
            f"{lang} ({count})" for lang, count in ir.inventory.languages.items()
        )
    else:
        lang_str = "None detected (documentation/config files only)"
    lines.append(f"- **Languages**: {lang_str}")

    if ir.inventory.lockfiles:
        lines.append(
            f"- **Lockfiles**: {', '.join(f'`{lf}`' for lf in ir.inventory.lockfiles)}"
        )

    lines.append("")
    lines.append("### Directory Tree Summary")
    lines.append("```text")
    lines.extend(ir.inventory.tree_summary)
    lines.append("```")

    if ir.guides:
        lines.append("")
        lines.append("### Existing Guides")
        for ref in ir.guides:
            lines.append(f"#### `{ref.path}`")
            lines.append("```text")
            lines.append(frame_untrusted_block(ref.content))
            lines.append("```")

    if ir.manifests.packages or ir.manifests.runtime_pins or ir.manifests.commands:
        lines.append("")
        lines.append("### Manifests, Runtime Pins, and CI")
        for pin in ir.manifests.runtime_pins:
            lines.append(f"- **`{pin.path}`**: `{sanitize_untrusted_text(pin.content)}`")
        for ref in ir.manifests.packages:
            lines.append(f"#### `{ref.path}`")
            lines.append("```text")
            lines.append(sanitize_untrusted_text(ref.content))
            lines.append("```")
        for ci in ir.manifests.commands:
            lines.append(f"#### `{ci.path}`")
            lines.append("```text")
            lines.append(sanitize_untrusted_text(ci.content))
            lines.append("```")

    if ir.env_templates:
        lines.append("")
        lines.append("### Environment Templates")
        for tmpl in ir.env_templates:
            lines.append(f"- **`{tmpl.path}`**:")
            for key in tmpl.keys:
                if key.comment:
                    safe_comment = sanitize_untrusted_text(key.comment)
                    lines.append(f"  - `{key.name}` — `{safe_comment}`")
                else:
                    lines.append(f"  - `{key.name}`")

    if ir.run_configs:
        lines.append("")
        lines.append("### Tracked Run Configurations")
        for rc in ir.run_configs:
            env_note = ", ".join(f"`{k}`" for k in rc.env_keys) if rc.env_keys else "none"
            lines.append(
                f"- **`{sanitize_untrusted_text(rc.name)}`** (`{rc.type}`, dir `{rc.working_dir}`): "
                f"`{sanitize_untrusted_text(rc.target)}` | env keys: {env_note} (`{rc.source}`)"
            )

    if ir.manifests.formatters:
        lines.append("")
        lines.append("### Formatters and Linters")
        for ref in ir.manifests.formatters:
            lines.append(f"#### `{ref.path}`")
            lines.append("```text")
            lines.append(sanitize_untrusted_text(ref.content))
            lines.append("```")

    if ir.git.is_git:
        lines.append("")
        lines.append("### Git Commit and Release Patterns")
        lines.append(f"- **Doc Co-Change**: {ir.conventions.doc_cochange_summary}")
        if ir.conventions.tags:
            lines.append(
                f"- **Recent Tags**: {', '.join(f'`{sanitize_untrusted_text(t)}`' for t in ir.conventions.tags)}"
            )
        if ir.conventions.commit_subjects:
            lines.append("- **Recent Subjects** (`<<<UNTRUSTED_REPO_DATA` framed):")
            for subj in ir.conventions.commit_subjects[:12]:
                lines.append(f"  - `{sanitize_untrusted_text(subj)}`")
        if ir.conventions.commit_bodies:
            lines.append("- **Recent Commit Bodies**:")
            for body in ir.conventions.commit_bodies:
                lines.append(f"  - `{sanitize_untrusted_text(body)}`")
        if ir.bulk_commits:
            lines.append("- **Demoted Bulk Commits (>40 files)**:")
            for bulk in ir.bulk_commits[:5]:
                lines.append(f"  - `{sanitize_untrusted_text(bulk)}`")

    if ir.shared_skeletons:
        lines.append("")
        lines.append("### Shared Symbol Index")
        for skel in ir.shared_skeletons:
            lines.append(f"- **`{skel.path}`**:")
            for sym in skel.symbols:
                lines.append(f"  - `{sanitize_untrusted_text(sym)}`")

    if ir.entrypoints:
        lines.append("")
        lines.append("### Key Entry Points (Preview)")
        for ep in ir.entrypoints[:20]:
            summary_part = f" — {sanitize_untrusted_text(ep.summary)}" if ep.summary else ""
            lines.append(
                f"- `[{ep.kind}]` `{sanitize_untrusted_text(ep.label)}` -> "
                f"`{ep.path}` (`{sanitize_untrusted_text(ep.symbol)}`){summary_part}"
            )

    if ir.gaps:
        lines.append("")
        lines.append("### Pre-Scan Gaps")
        for gap in ir.gaps:
            lines.append(f"- {sanitize_untrusted_text(gap)}")

    lines.append("")
    lines.append("### Provenance")
    lines.append(
        f"- `ir_schema_version`: `{ir.schema_version}` | `files_parsed`: `{ir.provenance.files_parsed}` | "
        f"`secrets_skipped`: `{ir.provenance.secrets_skipped_count}` | "
        f"`env_values_redacted`: `{ir.provenance.env_values_redacted_count}`"
    )
    if ir.provenance.truncation_events:
        lines.append(
            f"- `truncation_events`: {', '.join(ir.provenance.truncation_events[:10])}"
        )

    raw_digest = "\n".join(lines)
    rendered, truncated = _truncate_utf8_to_budget(
        raw_digest,
        max_digest_bytes,
        "\n\n[digest truncated to byte budget]",
    )
    if truncated and "digest_truncated_to_byte_budget" not in ir.provenance.truncation_events:
        ir.provenance.truncation_events.append("digest_truncated_to_byte_budget")
    return rendered


def render_subsystem_plan_markdown(ir: ProjectMapIR) -> str:
    """Render the Subsystem Sample Plan section replacing Partition Plan."""
    lines: List[str] = [
        "## Subsystem Sample Plan",
        f"- **Subsystems Detected**: `{len(ir.subsystems)}`",
        f"- **Scope**: `{ir.scope or 'Full Repository'}`",
    ]

    for idx, sub in enumerate(ir.subsystems, start=1):
        lines.append("")
        lines.append(f"### Subsystem {idx}: `{sub.name}`")
        lines.append(
            f"- **Prefixes**: {', '.join(f'`{p}`' for p in sub.prefixes) or '`.`'}"
        )
        lines.append(f"- **File Count**: `{sub.file_count}`")
        lines.append("- **Representative Files**:")
        for path in sub.representative_files:
            lines.append(f"  - `{path}`")

    return "\n".join(lines)


def render_prescan_markdown(ir: ProjectMapIR, max_digest_bytes: int = 12000) -> str:
    """Render full prescan Markdown combining Shared Repo Digest and Subsystem Sample Plan."""
    digest = render_digest_markdown(ir, max_digest_bytes)
    plan = render_subsystem_plan_markdown(ir)
    return f"{digest}\n\n{plan}\n"


def render_snapshot_markdown(ir: ProjectMapIR, max_bytes: int = SNAPSHOT_MAX_BYTES) -> str:
    """Render deterministic <docs_dir>/_generated/snapshot.md within byte cap.

    Omits timestamps, volatile line numbers, and machine-local absolute paths so
    repeated runs produce byte-identical output across machines.
    """
    lines: List[str] = [
        AUTO_GENERATED_BANNER,
        "",
        f"# Repository Snapshot: `{ir.repo.name}`",
        "",
        "## Inventory Summary",
        f"- **Tracked/Non-Ignored Files**: `{ir.inventory.total_files}` "
        f"(`{ir.inventory.source_files}` source, `{ir.inventory.test_files}` test, "
        f"`{ir.inventory.doc_ci_files}` doc/CI)",
    ]

    if ir.inventory.languages:
        lang_items = ", ".join(
            f"{lang}: `{count}`"
            for lang, count in sorted(
                ir.inventory.languages.items(), key=lambda kv: (-kv[1], kv[0])
            )
        )
        lines.append(f"- **Languages**: {lang_items}")
    else:
        lines.append("- **Languages**: None detected")

    if ir.inventory.lockfiles:
        locks = ", ".join(f"`{lf}`" for lf in sorted(ir.inventory.lockfiles))
        lines.append(f"- **Lockfiles**: {locks}")

    if ir.inventory.workspace_globs:
        globs = ", ".join(f"`{g}`" for g in sorted(set(ir.inventory.workspace_globs)))
        lines.append(f"- **Workspaces**: {globs}")

    lines.append("")
    lines.append("## Directory Counts")
    lines.append("```text")
    lines.extend(ir.inventory.tree_summary)
    lines.append("```")

    lines.append("")
    lines.append("## Runtime Pins")
    if ir.manifests.runtime_pins:
        lines.append("| Pin File | Declared Value |")
        lines.append("|---|---|")
        for pin in sorted(ir.manifests.runtime_pins, key=lambda p: p.path):
            lines.append(f"| `{pin.path}` | `{_escape_md_cell(pin.content)}` |")
    else:
        lines.append("Not configured")

    lines.append("")
    lines.append("## Manifests & Commands")
    if ir.manifests.packages:
        for ref in sorted(ir.manifests.packages, key=lambda p: p.path):
            lines.append(f"### `{ref.path}`")
            lines.append("```text")
            lines.append(sanitize_untrusted_text(ref.content))
            lines.append("```")
    else:
        lines.append("Not observed")

    lines.append("")
    lines.append("## Environment Template Keys")
    if ir.env_templates:
        lines.append("| Template | Variable | Notes |")
        lines.append("|---|---|---|")
        for tmpl in sorted(ir.env_templates, key=lambda t: t.path):
            for key in sorted(tmpl.keys, key=lambda k: k.name):
                note = _escape_md_cell(key.comment) if key.comment else "—"
                lines.append(f"| `{tmpl.path}` | `{key.name}` | {note} |")
    else:
        lines.append("Not configured")

    lines.append("")
    lines.append("## Tracked Run Configurations")
    if ir.run_configs:
        lines.append("| Name | Type | Working Dir | Target | Env Keys | Source |")
        lines.append("|---|---|---|---|---|---|")
        for rc in sorted(ir.run_configs, key=lambda r: (r.name.lower(), r.source)):
            env_keys = ", ".join(f"`{k}`" for k in sorted(rc.env_keys)) or "—"
            lines.append(
                f"| {_escape_md_cell(rc.name)} | `{_escape_md_cell(rc.type)}` | "
                f"`{_escape_md_cell(rc.working_dir)}` | `{_escape_md_cell(rc.target)}` | "
                f"{env_keys} | `{rc.source}` |"
            )
    else:
        lines.append("Not configured")

    raw = "\n".join(lines) + "\n"
    rendered, truncated = _truncate_utf8_to_budget(
        raw,
        max_bytes,
        "\n\n<!-- snapshot truncated to 16 KB cap -->\n",
    )
    if truncated:
        ir.provenance.truncation_events.append("snapshot_truncated_to_16kb")
    return rendered


def render_entrypoints_markdown(
    ir: ProjectMapIR,
    max_rows: int = ENTRYPOINTS_MAX_ROWS,
    max_bytes: int = ENTRYPOINTS_MAX_BYTES,
) -> str:
    """Render deterministic <docs_dir>/_generated/entrypoints.md within row and byte caps."""
    sorted_eps = sorted(
        ir.entrypoints, key=lambda ep: (ep.path, ep.kind, ep.label, ep.symbol)
    )
    total_count = len(sorted_eps)
    kept_eps = sorted_eps[:max_rows]
    if total_count > max_rows:
        ir.provenance.truncation_events.append(
            f"entrypoints_row_cap:{total_count}>{max_rows}"
        )

    lines: List[str] = [
        AUTO_GENERATED_BANNER,
        "",
        f"# Entry Points Index: `{ir.repo.name}`",
        "",
    ]

    if not kept_eps:
        lines.append("Not observed")
        return "\n".join(lines) + "\n"

    lines.append("| Kind | Label | Path | Symbol | Summary |")
    lines.append("|---|---|---|---|---|")
    for ep in kept_eps:
        summary_cell = _escape_md_cell(ep.summary) if ep.summary else "—"
        lines.append(
            f"| `{ep.kind}` | `{_escape_md_cell(ep.label)}` | `{ep.path}` | "
            f"`{_escape_md_cell(ep.symbol)}` | {summary_cell} |"
        )

    if total_count > max_rows:
        lines.append("")
        lines.append(f"_Truncated to {max_rows} of {total_count} extracted entry points._")

    raw = "\n".join(lines) + "\n"
    rendered, truncated = _truncate_utf8_to_budget(
        raw,
        max_bytes,
        "\n\n<!-- entrypoints truncated to 32 KB cap -->\n",
    )
    if truncated:
        ir.provenance.truncation_events.append("entrypoints_truncated_to_32kb")
    return rendered


def render_ir_json(ir: ProjectMapIR, max_digest_bytes: Optional[int] = None) -> str:
    """Render versioned ProjectMapIR as deterministic pretty-printed JSON."""
    payload = ir.to_dict()
    if max_digest_bytes is not None:
        payload["shared_digest_markdown"] = render_digest_markdown(ir, max_digest_bytes)
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def render_doctor_markdown(report: DoctorReport) -> str:
    """Render secret-blind doctor output in readable Markdown."""
    lines: List[str] = [
        f"## Environment & Runtime Doctor: `{report.repo_name}`",
        "",
        "### Environment Variables (Secret-Blind Parity)",
    ]

    if not report.env_checks:
        lines.append("- No `.env.example`, `.env.sample`, or `.env.template` files found.")
    else:
        for env_file in report.env_checks:
            presence = "present" if env_file.env_file_exists else "absent"
            lines.append(f"- **`{env_file.template_path}`** vs `{env_file.env_path}` ({presence}):")
            if not env_file.keys:
                lines.append("  - (no keys declared)")
            for item in env_file.keys:
                lines.append(f"  - `{item.name}`: {item.status}")

    lines.append("")
    lines.append("### Declared Runtime Pins vs. Local Versions")
    if not report.runtime_checks:
        lines.append("- No runtime version pin files found.")
    else:
        lines.append("| Pin File | Declared | Tool | Local Output |")
        lines.append("|---|---|---|---|")
        for rt in report.runtime_checks:
            lines.append(
                f"| `{rt.pin_path}` | `{_escape_md_cell(rt.declared)}` | "
                f"`{rt.tool}` | `{_escape_md_cell(rt.local_version)}` |"
            )

    lines.append("")
    lines.append(
        f"- **Summary**: `{report.missing_env_count}` missing env key(s), "
        f"`{report.missing_runtime_count}` missing runtime tool(s)."
    )
    return "\n".join(lines) + "\n"


def render_doctor_json(report: DoctorReport) -> str:
    """Render secret-blind doctor report as JSON."""
    return json.dumps(asdict(report), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def render_sync_markdown(report: SyncReport) -> str:
    """Render sync summary in readable Markdown."""
    lines: List[str] = [
        "## Living Map Sync Complete",
        f"- **Config**: `{report.config_path}`",
        f"- **Docs Directory**: `{report.docs_dir}`",
        "- **Written Files**:",
    ]
    for path in report.written_files:
        lines.append(f"  - `{path}`")
    if report.provenance.files_with_errors:
        lines.append(
            f"- **Parse Warnings**: {', '.join(f'`{f}`' for f in report.provenance.files_with_errors)}"
        )
    if report.provenance.truncation_events:
        lines.append(
            f"- **Truncation Events**: {', '.join(report.provenance.truncation_events)}"
        )
    return "\n".join(lines) + "\n"


def render_check_markdown(report: CheckReport) -> str:
    """Render link and drift verification results in readable Markdown."""
    lines: List[str] = [
        "## Living Map Check",
        f"- **Config**: `{report.config_path}`",
        f"- **Docs Directory**: `{report.docs_dir}`",
        f"- **Markdown Files Scanned**: `{report.files_scanned}` (`{report.links_checked}` relative links checked)",
    ]

    if report.broken_links:
        lines.append(f"- **Broken Links ({len(report.broken_links)})**:")
        for link in report.broken_links:
            lines.append(
                f"  - `{link.source_file}` -> `{link.target}` ({link.reason}: `{link.resolved_path}`)"
            )
    else:
        lines.append("- **Broken Links**: `0`")

    drift = report.drift
    if drift.status == "ok":
        short_base = drift.baseline_sha[:8] if drift.baseline_sha else "unknown"
        lines.append(
            f"- **Git Drift**: `{len(drift.changed_files)}` non-doc file(s) changed "
            f"across `{drift.commit_count}` commit(s) since `{short_base}`"
        )
        for item in drift.changed_files[:30]:
            lines.append(f"  - `{item}`")
        if len(drift.changed_files) > 30:
            lines.append(f"  - ... (+{len(drift.changed_files) - 30} more)")
    else:
        lines.append(f"- **Git Drift**: `{drift.status}` — {drift.warning or 'skipped'}")

    return "\n".join(lines) + "\n"


def render_check_json(report: CheckReport) -> str:
    """Render link and drift check report as JSON."""
    return json.dumps(asdict(report), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
