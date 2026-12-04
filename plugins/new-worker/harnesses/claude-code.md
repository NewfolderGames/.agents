# Claude Code Host Adapter

Use this adapter when running inside Claude Code (`Read`/`Edit`/`Write`/`Bash`/`Agent` toolset or `~/.claude/`).

## 1. Wiring and Discovery

- Reference or symlink `rules/AGENTS.md` from `~/.claude/CLAUDE.md` (or a repository `CLAUDE.md`).
- Register `<plugin-root>/skills/` and `<plugin-root>/agents/` via Claude Code plugin paths or `~/.claude/` directories.

## 2. Native Artifacts and Scratch Directory

- **Native artifacts**: Follow Claude Code's native Plan Mode (`~/.claude/plans/`) and built-in task tools.
- **`<scratch-dir>`**: Use `~/.claude/plans/<repo-slug>/scratch/` or `mktemp -d "${TMPDIR:-/tmp}/project-scout-XXXXXX"`
  (mode `0700`), strictly outside the target repository tree.

## 3. Links and Tool Mapping

- **Links**: Use workspace-relative `path:line` citations for source code and relative links when referencing local
  documents.
- **Tool mapping**:
    - File reader / editor / writer: `Read` / `Edit` / `Write`
    - Shell runner: `Bash`
    - Structured user prompt: `AskUserQuestion`
    - Web search: `WebSearch`
    - Subagent launcher: `Agent`
    - MCP tools: Invoke advertised MCP server tools directly.

## 4. Subagents (`new::project-scout`)

- Use the primary model tier when spawning `new::project-scout` via `Agent` for `full` and `sync-delta` profiles. Select
  a fast tier (such as Haiku) only when passing `--no-ide` for a convention-only scan.
- Locate the Layer 1 CLI at `<plugin-root>/scripts/scout_prescan.py` (with co-located `scripts/scout/`). It supports
  `prescan` (default), `doctor`, `sync`, and `check`.
- Pass an external scratch file `OutputPath` for external repositories or an external scratch directory for opted-in
  multi-file living-map drafts.
- When no separate inter-agent messaging tool is exposed, return the compact handoff summary as the subagent's final
  response.
