# new-worker

Harness-agnostic agent execution bundle covering operational safety gates, Mode 1 chat flow, host-native artifact
workflows, incremental Git hygiene, project-first coding defaults (`new::code`), Practical Software STE documentation,
IntelliJ IDE MCP escalation, and read-only repository scouting.

## Prerequisites

- `ripgrep` (`rg`) for fast text search
- `python3` for batch scripts and `scripts/scout_prescan.py`
- Optional: IDE MCP servers for `new::tools-ide`:
  - Built-in JetBrains IDE MCP server (`idea` or `jetbrains_air_ide`)
  - `intellij-index`: requires the [IDE Index MCP Server](https://plugins.jetbrains.com/plugin/29174-ide-index-mcp-server) plugin
  - `intellij-debugger`: requires the [Debugger MCP Server](https://plugins.jetbrains.com/plugin/29233-debugger-mcp-server) plugin

## Contents

| Path                             | Purpose                                                                                                                                                         |
|----------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `plugin.json`                    | Antigravity plugin manifest (`new-worker`)                                                                                                                      |
| `extension.json`                 | Junie extension manifest (`new-worker`)                                                                                                                         |
| `rules/AGENTS.md`                | Always-on rules covering precedence, safety and premise-verification gates, Pre-Action Skill and Adapter Gate, Mode 1 chat flow, incremental Git hygiene, toolchain defaults, and prose baseline |
| `guidelines/AGENTS.md`           | Junie-compatible copy of `rules/AGENTS.md` auto-loaded when installed as a Junie marketplace extension                                                          |
| `harnesses/`                     | Host adapters (`README.md`, `antigravity.md`, `junie.md`, `claude-code.md`, `generic.md`) mapping abstract capabilities to host tools                           |
| `scripts/`                       | Zero-dependency repository pre-scan CLI (`scout_prescan.py`) and unit tests (`test_scout_prescan.py`) owned by `new::project-scout`                             |
| `agents/project-scout.md`        | `new::project-scout`: Repository-read-only scout orchestrator with single-pass pre-scan and parallel worker fan-out                                             |
| `agents/project-scout-worker.md` | `new::project-scout-worker`: Read-only partition analyst started by `new::project-scout` with disjoint file assignments                                         |
| `skills/ask/`                    | `new::ask`: Explicit-activation questioning workflow for multi-round planning interrogation and configurable execution check-ins                                |
| `skills/code/`                   | `new::code`: Project-first coding workflow for skeleton-first stubs, deletable architecture, caller-focused errors, tests, and native doc comments plus disclosed `references/` (`untangling.md`, `error-design.md`, `doc-comments.md`, `language-conventions.md`, `examples.md`) |
| `skills/docs/`                   | `new::docs`: Practical Software STE and anti-compression readability rules plus `references/` for slop substitutions, templates, and Korean                     |
| `skills/tools-ide/`              | `new::tools-ide`: IDE MCP router skill and disclosed server guides (`idea-index.md`, `idea-debug.md`, `idea.md`, plus `idea/` language and domain references) |

## Multi-Harness Setup

Read [harnesses/README.md](harnesses/README.md) for host detection, capability mappings, and wiring instructions across
Antigravity, JetBrains Junie, Claude Code, and generic `AGENTS.md` hosts.

## Citations

- Roman Kashitsyn (2022). [*Designing error types in Rust*](https://mmapped.blog/posts/12-rust-error-handling).
- The Rust Standard Library. [*When to use `panic!` vs `Result`*](https://doc.rust-lang.org/std/macro.panic.html#when-to-use-panic-vs-result).
- Alexis King (2019). [*Parse, don't validate*](https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/).
- [ASD-STE100 Simplified Technical English](https://www.asd-ste100.org/).
- Thomas Hikaru Clark, Matias B. Martin, and Kyle Mahowald (2026). [*Why is AI-generated language so hard to
  understand?*](https://arxiv.org/abs/2610.29162) (`arXiv:2610.29162`).
- Zhengxuan Wu, Yuxuan Li, Oyvind Tafjord, and Been Kim (2026). [*XYEval: Agents say yes to bad
  advice*](https://arxiv.org/abs/2609.23939) (`arXiv:2609.23939`).
- [eGovFramework Documentation (`egovframe-docs`)](https://github.com/eGovFramework/egovframe-docs).
