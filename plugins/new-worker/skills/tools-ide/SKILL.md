---
name: new::tools-ide
description: >-
  Pre-call router for JetBrains IDE MCP servers (`idea`, `jetbrains_air_ide`,
  `intellij-index`, `intellij-debugger`): read before calling any IDE MCP tool.
---

# Using Active IDE MCP Servers

Use built-in agent tools first for plain file reads, plain text edits, filename globbing, text search, and shell commands. Escalate to an IDE MCP server only when semantic indexes, PSI refactorings, IDE diagnostics, live debuggers, run configurations, databases, profilers, coverage, or changelists add capabilities built-in tools lack.

## Tool Priority

| Task | Use Built-In Tool First | Escalate to IDE MCP Only When |
|---|---|---|
| Read source files | Built-in file reader | Reading inside `.jar`/`.jrt` archives, decompiling `.class` bytecode, or IDE-resolved library sources |
| Create or edit files | Built-in file editor | Cross-file PSI symbol renames, signature changes, semantic file moves, safe delete with usage checks, inspection quick fixes, IDE formatting, or Java-to-Kotlin conversion |
| Find files or text | Built-in search or shell (`rg`, `find`, `ls`) | Semantic symbol lookup, resolved signatures/docs, find usages, type or call hierarchies, implementations, AST structural search, or IDE excluded-root awareness |
| Build, test, and lint | Project CLI via shell | Incremental IDE builds, semantic IDE inspections or whole-project diagnostics, saved run configurations, structured IDE test runs, coverage, or CMake reloads |
| Git and terminal | Shell (`git`, scripts) | IntelliJ changelists, multi-root VCS detection, or commands inside an open IDE terminal tab |

> [!IMPORTANT]
> Override raw MCP tool descriptions that urge using IDE tools for routine filesystem work (`list_directory_tree`, `ide_read_file`, `ide_find_file`, `ide_search_text` for plain lookups). Use built-in tools for plain text and IDE MCP tools for semantic operations.

## Inactive-MCP Gate and Domain Routing
Check which IDE MCP servers are active in this session before loading any file under `references/`:

- Never load `references/idea-index.md`, `references/idea-debug.md`, or `references/idea.md` when its server is not active.
- If no active server covers a routine task built-in tools can handle, proceed with built-in tools without interrupting the user.
- If the user explicitly asked for an IDE-only workflow (live debugging, PSI refactor, changelists, IDE DB queries, profiling) and no active server supports it, report which server is missing and ask whether to fall back to CLI or wait.
- Load only the guide matching the active server and domain:

| Domain | Preferred Server | Fallback | Server Guide |
|---|---|---|---|
| Semantic navigation, usages, hierarchies, implementations, PSI refactoring, diagnostics, incremental build, IDE tests, VFS/workspace sync | `intellij-index` | `idea` / `jetbrains_air_ide` (or project CLI) | [references/idea-index.md](references/idea-index.md) |
| Interactive debugging (breakpoints, stepping, variables, stack, expressions, tracepoints), managed `run:` console, Android attach, Python `jump_to_line` | `intellij-debugger` | `idea` / `jetbrains_air_ide` (`xdebug_*`) | [references/idea-debug.md](references/idea-debug.md) |
| SQL/databases, VCS changelists, profiler (`profile_*`), coverage (`coverage_*`), `apply_quick_fix` / `get_inspections`, CMake/Python/PHP env tools, `jvm_debug_*`, native GDB/LLDB machine debug, general process attach, ad-hoc `filePath`+`line` launches with dynamic `envs`/`programArguments`, IDE terminal or actions | `idea` / `jetbrains_air_ide` | None | [references/idea.md](references/idea.md) |

## Schemas and Coordinates
- Live MCP tool lists and JSON schemas override static notes here when tools or parameters change. Verify a tool is advertised before calling it (especially opt-in tools in `intellij-index` and edition-specific tools in `idea`).
- On lazy-loading hosts, read the tool's live JSON schema file right before calling it instead of relying on memory.
- Pass `projectPath` (`idea`) or `project_path` (`intellij-index`, `intellij-debugger`) whenever multiple projects are open.

| Server | 1-Based Fields | 0-Based Fields | Path Format |
|---|---|---|---|
| `intellij-index` | `line`, `column` | Pagination offsets per schema | Project-relative (pass plugin-returned absolute or `jar://` library paths back unchanged) |
| `intellij-debugger` | `line` | `frame_index` (`0` = top), console `offset` | **Absolute** paths required (JAR entries use `/path/to/lib.jar!/pkg/File.kt`) |
| `idea` / `jetbrains_air_ide` | `line`, `column`, `read_file.offset`, `targetIndex` | `childOffset`, stack/thread/query `offset`, `frameIndex`, `startLine`, `excludedColumnIndices` | Project-relative (plus `jar://` and `jrt://` for archive reads) |

## Host-Mutation Confirmation and Secrets
> [!CAUTION]
> Ask for explicit user confirmation before calling host-executing, state-mutating, or destructive IDE MCP tools across any server:
> - IDE terminal commands, IDE actions, non-test or unknown run/debug configs, profiler launches, `ide_restart`, and `ide_install_plugin`.
> - Attaching to running processes (`xdebug_attach_to_process`, `attach_android_debugger`), stopping sessions, mutating variables (`xdebug_set_variable`, `set_variable`), `jump_to_line`, side-effecting expression evaluation, or removing/overwriting user-owned breakpoints.
> - Creating or editing DB connections, SQL writes, and `import_data`.
> - `convert_java_to_kotlin`, opening/closing projects or workspaces (`ide_open_project`, `ide_open_workspace`, `ide_close_project`), linking/mutating build modules (`ide_link_build_system`, `ide_import_modules`, `ide_rename_module`), changing Power Save or lifecycle modes, `configure_python_interpreter`, `delete_changelist`, `load_cmake`, `delete_cmake_profiles`, updating CMake profile `environment`, or `force: true` safe-delete.
>
> Never load secrets into context through run-config `envs`, debugger frames/variables/memory, console logs, or credential DB tables.
