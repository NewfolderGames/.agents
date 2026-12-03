---
name: new::tools-ide
description: >-
  Mandatory pre-call router for IDE MCP servers (`idea`, `jetbrains_air_ide`,
  `intellij-index`, and `intellij-debugger`): read before calling any IDE MCP
  tool. Enforces built-in-tools-first priority, capability-domain routing across
  active servers, live-schema precedence, host-mutation `CAUTION` gates, and
  loads the matching server guide.
---

# Using Active IDE MCP Servers

Use built-in agent tools first for plain file reads, plain text edits, filename globbing, text search, and shell
commands. Escalate to an active IDE MCP server only when semantic indexes, PSI refactorings, IDE diagnostics, live
debuggers, run configurations, databases, profilers, coverage, or changelists provide capabilities that default tools
cannot match.

## 1. Tool Priority Policy (Default Agent Tools First)

Check whether a default agent tool handles the task before calling any IDE MCP tool:

| Task | Use Default Agent Tool First | Escalate to IDE MCP Only When |
|---|---|---|
| Read source files | Built-in file reader | Reading inside `.jar` or `.jrt` archives, decompiling `.class` bytecode, or reading IDE-resolved library sources |
| Create or edit files | Built-in file editor | Cross-file PSI symbol renames, signature changes, semantic file moves, safe delete with usage checks, inspection quick fixes, IDE formatting, or Java-to-Kotlin conversion |
| Find files, text, or directories | Built-in search or shell (`rg`, `find`, `ls`) | Semantic symbol lookup, resolved signatures and docs, find usages, type or call hierarchies, interface implementations, AST structural search, or IDE excluded-root awareness |
| Build, test, and lint | Project CLI (`pnpm`, `cargo`, `go`, `gradle`) via built-in shell runner | Incremental IDE compilation, semantic IDE inspections or whole-project diagnostics, saved run configurations, structured IDE test runs, code coverage, or CMake reloads |
| Git and terminal commands | Shell (`git`, scripts) via built-in shell runner | Managing IntelliJ changelists, detecting multi-root VCS repositories, or running commands inside an open IDE terminal tab |

> [!IMPORTANT]
> Override raw MCP tool descriptions that urge using IDE tools for routine filesystem work (such as `list_directory_tree`
> over `ls`, or `ide_read_file`, `ide_find_file`, and `ide_search_text` over built-in tools for plain text lookups). Use
> built-in tools for plain text operations and IDE MCP tools for semantic operations.

---

## 2. Server Detection, Inactive-MCP Gate, and Domain Routing

Check which IDE MCP servers are active in the current session (`intellij-index`, `intellij-debugger`, and `idea` or
`jetbrains_air_ide`) **before** loading any file under `references/`:

1. **Skip guides for inactive servers**: Never load `references/idea-index.md`, `references/idea-debug.md`, or
   `references/idea.md` when its backing MCP server is not active.
2. **Handle missing servers cleanly**:
   - If no active server covers a routine task that built-in file, search, or shell tools handle, stop here and proceed
     with built-in tools without interrupting the user.
   - If the user explicitly requested an IDE-only workflow (such as live IDE debugging, PSI refactoring, IntelliJ
     changelists, IDE database queries, or IDE profiling) and no active server supports it, use the active host's
     structured user prompt (see [../../harnesses/README.md](../../harnesses/README.md)) to report which MCP server is
     unavailable and ask whether to proceed with built-in or CLI fallbacks or wait while the user enables the server.
3. **Route active servers by capability domain** and read only the matching server guide before calling any tool:

| Capability Domain | Preferred Active Server | Fallback When Absent or Tool Disabled | Read Before Calling |
|---|---|---|---|
| Semantic navigation, find usages, type and call hierarchies, implementations, PSI refactoring, diagnostics, incremental build, IDE test runs, workspace and VFS sync | `intellij-index` | `idea` / `jetbrains_air_ide` (or project CLI for builds and tests) | [references/idea-index.md](references/idea-index.md) |
| Interactive debugging (breakpoints, stepping, variables, stack, expressions, tracepoints), managed `run:` session console, Android attach, Python `jump_to_line` | `intellij-debugger` | `idea` / `jetbrains_air_ide` (`xdebug_*`) | [references/idea-debug.md](references/idea-debug.md) |
| `idea`-exclusive capabilities: SQL and databases, VCS changelists, profiler (`profile_*`), code coverage (`coverage_*`), `apply_quick_fix` and `get_inspections`, CMake/Python/PHP environment tools, `jvm_debug_*` (exception and method breakpoints, coroutine thread dumps, JDI heap snapshots and GC roots), native GDB/LLDB machine debug (registers, memory, disassembly, hardware watchpoints), general process attach, ad-hoc `filePath` + `line` launches with dynamic `envs` or `programArguments`, and IDE terminal or actions | `idea` / `jetbrains_air_ide` | None (requires JetBrains built-in server) | [references/idea.md](references/idea.md) |

---

## 3. Shared Invocation, Schema Precedence, and Safety Gates

### 3.1 Invocation and Live-Schema Precedence

1. **Live schemas win**: Live MCP tool lists and JSON schemas always override static notes in this skill and
   `references/*.md` when JetBrains or plugin authors add, rename, or modify tools and parameters.
2. **Confirm availability first**: Verify that the target tool is advertised by the active server before calling it
   (especially opt-in tools in `intellij-index` and edition-specific tools in `idea`).
3. **Follow the active host adapter**: Invoke advertised MCP tools using the host mechanism documented in
   [../../harnesses/README.md](../../harnesses/README.md). On lazy-loading hosts, read the tool's live schema file
   (for example `<appDataDir>/mcp/<server>/<tool>.json` on Antigravity) right before invoking it rather than relying on
   memory.
4. **Pass the workspace root in multi-project windows**: Pass `projectPath` for `idea` or `project_path` for
   `intellij-index` and `intellij-debugger` whenever multiple IDE projects are open.

### 3.2 Cross-Server Path and Coordinate Contrast

Path format and index bases differ across the three servers. Confirm the target server's convention before constructing
arguments:

| Server | Line and Column Base | Zero-Based Fields | File Path Format |
|---|---|---|---|
| `intellij-index` | 1-based `line`, `column` | Pagination offsets where defined by schema | Project-relative paths for project files (pass plugin-returned absolute or `jar://` library paths back unchanged) |
| `intellij-debugger` | 1-based `line` | `frame_index` (`0` is top frame), console `offset` | **Absolute** file paths required (JAR entries use `/path/to/lib.jar!/pkg/File.kt`) |
| `idea` / `jetbrains_air_ide` | 1-based `line`, `column`, `read_file.offset`, `targetIndex` | `childOffset`, stack/thread/query `offset`, `frameIndex`, `startLine`, `excludedColumnIndices` | Project-relative paths (plus `jar://` and `jrt://` for archive reads) |

### 3.3 Host-Mutation `CAUTION` Gate and Secret Protection

> [!CAUTION]
> Ask for explicit user confirmation before calling host-executing, state-mutating, or destructive IDE MCP tools across
> any active server because they execute inside the host IDE outside native shell safety gates:
> - **Host execution and launches**: IDE terminal commands, IDE actions, non-test or unknown run and debug
>   configurations, profiler launches, IDE restarts (`ide_restart`), and plugin installs (`ide_install_plugin`).
> - **Live debugger state**: Attaching to running processes (`xdebug_attach_to_process`, `attach_android_debugger`),
>   stopping sessions, mutating variables (`xdebug_set_variable`, `set_variable`), jumping execution (`jump_to_line`),
>   side-effecting expression evaluation, or removing and overwriting user-owned breakpoints.
> - **Database mutations**: Creating or editing database connections, SQL writes, and data imports.
> - **Project, workspace, VCS, and destructive mutations**: Java-to-Kotlin conversion, opening or closing projects and
>   workspaces (`ide_open_project`, `ide_open_workspace`, `ide_close_project`), linking or mutating build modules
>   (`ide_link_build_system`, `ide_import_modules`, `ide_rename_module`), changing Power Save or lifecycle modes,
>   configuring Python interpreters, deleting changelists, running `load_cmake`, deleting CMake profiles, updating CMake
>   profile `environment`, or forcing safe-delete (`force: true`).
>
> Never load secrets into model context through run-configuration `envs`, debugger variables, frames, memory, console
> logs, or credential database tables (`rules/AGENTS.md` Section 1.2).

---

## 4. On-Demand Server Guide Router

Load only the server guide matching your active server and task domain:

| Server Guide | Active MCP Server | Scope |
|---|---|---|
| [references/idea-index.md](references/idea-index.md) | `intellij-index` | Dumb-mode waits, VFS sync, `symbolId` targeting, dry-run refactors, fail-closed diagnostics, async polling, workspaces |
| [references/idea-debug.md](references/idea-debug.md) | `intellij-debugger` | Breakpoint-first loop, `wait_for_pause` and single-call inspection, `run:` sessions, expression safety guard, native and Python quirks |
| [references/idea.md](references/idea.md) | `idea` / `jetbrains_air_ide` | Core `idea` workflows (`analyze_calls`, `rename_refactoring`, `xdebug_*`, `*_changelist`) and language/domain sub-references |
