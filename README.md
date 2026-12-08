# Newfolder Agent Plugins

Modular plugins for AI coding agents under `plugins/`, kept lean for frontier models.

## Plugins

| Plugin | Path | Scope | Skills & Subagents |
|---|---|---|---|
| **new-worker** | [plugins/new-worker/](plugins/new-worker/README.md) | Repo-first KISS coding and doc comments, safety and premise checks, incremental Git, multi-round questioning, JetBrains IDE MCP guides, and read-only repo orientation | `new::ask`, `new::code`, `new::tools-ide`, `new::project-scout` |
| **new-framework-web** | [plugins/new-framework-web/](plugins/new-framework-web/README.md) | Web stylesheet conventions (repo style first, RSCSS on request) | `new::rscss` |
| **new-learning** | [plugins/new-learning/](plugins/new-learning/README.md) | Self-learning DIY coaching (`guide` blueprints and `active` Socratic pair coding) | `new::learning-diy` |

## Installation

### Antigravity
Clone this repository (for example to `~/.gemini/config/plugins/my-agents/`) and register `plugins/` in `~/.gemini/config/plugins.json`:

```json
{
  "entries": [
    {
      "path": "/home/<user>/.gemini/config/plugins/my-agents/plugins"
    }
  ]
}
```

### JetBrains Junie
Add `NewfolderGames/.agents` (or a local clone) as a Junie marketplace (`.junie-extension/marketplace.json`) and enable `new-worker`, `new-framework-web`, and/or `new-learning`.

### Claude Code / Generic Hosts (Codex, Cursor, OpenCode)
Reference or symlink `plugins/<name>/rules/AGENTS.md` from `~/.claude/CLAUDE.md` (or your host's global instructions file) and register `plugins/<name>/skills/` and `plugins/new-worker/agents/`.

## Prerequisites
- `ripgrep` (`rg`) for text search
- `python3` (3.11+ for stdlib `tomllib`) for `plugins/new-worker/scripts/scout_prescan.py` (`prescan`, `doctor`, `sync`, `check`)
- `pnpm` as default Node.js package manager when a repo has no lockfile
- Optional JetBrains IDE MCP servers for `new::tools-ide`:
  - Built-in JetBrains MCP server (`idea` / `jetbrains_air_ide`)
  - `intellij-index` ([IDE Index MCP Server](https://plugins.jetbrains.com/plugin/29174-ide-index-mcp-server))
  - `intellij-debugger` ([Debugger MCP Server](https://plugins.jetbrains.com/plugin/29233-debugger-mcp-server))

## Maintenance
Each plugin keeps `rules/AGENTS.md` as source of truth and mirrors it to `guidelines/AGENTS.md` for Junie marketplace installs:

```bash
python3 scripts/sync_guidelines.py
python3 scripts/sync_guidelines.py --check
```

## Extra Plugin Recommendations
- [agy-fast](https://github.com/INK-Q/agy-fast): Faster Google Antigravity
- [ast-grep](https://github.com/ast-grep/agent-skill): `ast-grep` tool usage
- [elephant-goldfish-model](https://github.com/google/elephant-goldfish-model): Review looper
- [modern-web-guidance](https://github.com/googlechrome/modern-web-guidance): Modern web API guidance

## Citations
- Roman Kashitsyn (2022). [*Designing error types in Rust*](https://mmapped.blog/posts/12-rust-error-handling).
- Alexis King (2019). [*Parse, don't validate*](https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/).
- Zhengxuan Wu, Yuxuan Li, Oyvind Tafjord, and Been Kim (2026). [*XYEval: Agents say yes to bad advice*](https://arxiv.org/abs/2609.23939).
- [eGovFramework Documentation (`egovframe-docs`)](https://github.com/eGovFramework/egovframe-docs).
- Rico Sta. Cruz. [*RSCSS*](https://ricostacruz.com/rscss/).
