# new-worker

Lean agent execution plugin covering repo-first KISS coding and doc comments, safety and premise checks, incremental Git, multi-round questioning, JetBrains IDE MCP guides, and read-only repository orientation.

## Prerequisites
- `ripgrep` (`rg`)
- `python3` (3.11+ for `scripts/scout_prescan.py`)
- Optional JetBrains MCP servers for `new::tools-ide`: built-in `idea`/`jetbrains_air_ide`, [IDE Index MCP Server](https://plugins.jetbrains.com/plugin/29174-ide-index-mcp-server), and [Debugger MCP Server](https://plugins.jetbrains.com/plugin/29233-debugger-mcp-server)

## Contents

| Path | Purpose |
|---|---|
| `plugin.json` / `extension.json` | Antigravity and Junie manifests |
| `rules/AGENTS.md` | Always-on rules (repo-first priority, questioning bad code, safety, doc comments, Git, skill pointers) |
| `guidelines/AGENTS.md` | Junie-synced mirror of `rules/AGENTS.md` |
| `skills/code/` | `new::code`: KISS coding, skeleton-first stubs, error design, tests, doc comments, Korean doc defaults, and `references/untangling.md` |
| `skills/ask/` | `new::ask`: Explicit-activation multi-round questioning and execution check-in cadence |
| `skills/tools-ide/` | `new::tools-ide`: JetBrains IDE MCP router and server guides (`idea-index.md`, `idea-debug.md`, `idea.md`, and `idea/*`) |
| `agents/project-scout.md` | `new::project-scout`: Read-only Layer 2 orientation scout (`full`, `sync-delta`) and parent-agent living-doc init steps |
| `scripts/` | Zero-dependency Python 3.11+ Layer 1 CLI (`scout_prescan.py` + `scout/` package + tests) |
