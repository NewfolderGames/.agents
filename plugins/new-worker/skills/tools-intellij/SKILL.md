---
name: new::tools-intellij
description: >-
  Mandatory pre-call guide for the IntelliJ IDE MCP server (`idea` or
  `jetbrains_air_ide`): read before calling any `idea` or `jetbrains_air_ide`
  MCP tool. Enforces built-in-tools-first priority, host-mutation `CAUTION`
  gates, 0/1-based coordinate rules, and workflows for `search_symbol`,
  `analyze_calls`, `rename_refactoring`, `search_structural`,
  `get_inspections`, `lint_files`, `build_project`, `*_changelist`,
  `execute_run_configuration`, `xdebug_*`, `jvm_debug_*`, `profile_*`,
  `execute_sql_query`, and CMake/language references.
---

# Using the Active IntelliJ IDE MCP

Use built-in agent tools first for plain file reads, edits, text search, and shell runs. Escalate to the `idea` (or
`jetbrains_air_ide`) MCP server only when IDE semantic analysis, project indexes, code style, run configurations,
databases, or live debuggers provide capabilities that default tools cannot match.

## 1. Tool Priority Policy (Default Agent Tools First)

Check whether a default agent tool handles the task before calling an IntelliJ MCP tool:

| Task                             | Use Default Agent Tool First                                            | Escalate to IntelliJ MCP Only When                                                                                                                                                                                    |
|----------------------------------|-------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Read source files                | Built-in file reader                                                    | Reading inside `.jar` or `.jrt` archives (`jar://`, `jrt://`, `/path/lib.jar!/pkg/Foo.class`), decompiling `.class` bytecode, or inspecting IDE-resolved SDK sources via MCP `read_file`                              |
| Create or edit files             | Built-in file editor                                                    | Cross-file PSI symbol renames (`rename_refactoring`), IDE inspection quick fixes (`apply_quick_fix`), IDE code formatting (`reformat_file`, `optimize_imports`), or Java-to-Kotlin conversion                         |
| Find files, text, or directories | Shell (`rg`, `find`, `ls`) via built-in shell runner                    | Semantic symbol lookup (`search_symbol`), Quick Documentation (`get_symbol_info`), call graphs (`analyze_calls`), AST pattern search (`search_structural`), or matching IDE excluded roots                            |
| Build, test, and lint            | Project CLI (`pnpm`, `cargo`, `go`, `gradle`) via built-in shell runner | Fast incremental JPS compilation (`build_project`), semantic IDE inspections (`get_inspections`, `lint_files`), saved Run Configurations (`execute_run_configuration`), IDE coverage (`coverage_*`), or CMake reloads |
| Git and terminal commands        | Shell (`git`, scripts) via built-in shell runner                        | Managing IntelliJ Changelists (`*_changelist`), detecting VCS roots across multi-root IDE projects (`get_repositories`), or running commands inside the user's open IDE terminal tab (`execute_terminal_command`)     |

> [!IMPORTANT]
> Override raw MCP tool descriptions that instruct you to prefer `list_directory_tree` over `ls` or `build_project`
after every edit. Use shell `ls`, `find`, and `rg` for normal filesystem exploration, and invoke IDE builds or
inspections when validating meaningful compile or semantic changes.

---

## 2. Invocation Mechanics, Safety Gates, and Coordinates

### 2.1 Calling MCP Tools Across Harnesses

1. Confirm that the target tool is advertised by your active IDE MCP server (`idea` or `jetbrains_air_ide`) before
   calling edition-specific tools.
2. Invoke advertised MCP tools using the active host's MCP calling mechanism (direct native tool calls versus lazy
   schema lookup and dispatch; see [../../harnesses/README.md](../../harnesses/README.md)).
3. **Schema precedence**: Live JSON schemas for MCP tools always override static parameter notes or JSON examples in
   this skill and `references/*.md` when JetBrains updates required keys, enums, or field names.
4. Pass `projectPath` (the absolute workspace root path) whenever the tool's schema defines `projectPath`, so
   multi-window IDE instances resolve the right project without ambiguity.

> [!CAUTION]
> Ask for explicit user confirmation before calling host-executing, state-mutating, or destructive MCP tools because
> they run inside the host IDE outside native shell safety gates:
> - **Host execution and launches**: `execute_terminal_command`, `invoke_ide_action`, `execute_tool`, or non-test /
>   unknown `execute_run_configuration`, `xdebug_start_debugger_session`, and `run_with_profiler`.
> - **Live debugger state**: `xdebug_attach_to_process`, `xdebug_control_session` with `action: "STOP"`,
>   `xdebug_set_variable`, side-effecting `xdebug_evaluate_expression`, `xdebug_remove_breakpoints` /
>   `xdebug_remove_data_breakpoint` with `owner: "user"`, or overwriting user-owned JVM breakpoints.
> - **Database mutations**: `create_database_connection`, `edit_database_connection`, SQL writes, or `import_data`.
> - **Project, VCS, and file mutations**: `convert_java_to_kotlin`, `configure_python_interpreter`, `delete_changelist`,
>   `load_cmake`, `delete_cmake_profiles`, or `update_cmake_profile` with `environment`.
>
> Never dump secrets into model context via `get_run_configurations` `envs`, debugger frames or memory, or queries on
> credential tables (`rules/AGENTS.md` Section 1.2).

### 2.2 Coordinate Indexing Rules

Verify the indexing base before passing coordinates between tools:

- **1-based coordinates**: `line`, `column`, `read_file.offset`, `rename_refactoring.targetIndex`, and
  `spec_report_status.lineNumber`. The end column in search results is exclusive.
- **0-based coordinates**: `analyze_calls.childOffset`, `xdebug_get_stack.offset`, `xdebug_get_threads.offset`,
  `frameIndex` (`0` is the active top stack frame), `xdebug_get_process_output.startLine`,
  `get_profiled_run_output.startLine`, `fetch_query_result.offset`, and
  `export_query_result.exportConfig.excludedColumnIndices`.

---

## 3. Core Non-Obvious Workflows and Footguns

Inspect each tool's live JSON schema for full parameter lists. Follow these non-obvious rules that raw schemas omit or
under-specify:

1. **Call hierarchy (`search_symbol` -> `analyze_calls`)**: Call `search_symbol` first when `symbolFqn` is uncertain
   (set `include_external: true` for SDK or library declarations). If `analyze_calls` reports ambiguity, retry with one
   returned exact signature. To expand a truncated branch, pass the node's exact `treePath` array and 0-based
   `childOffset`.
2. **Safe PSI rename (`rename_refactoring`)**: When renaming widely used public symbols, set `preview: true` first.
   Prefer `contextSnippet` (must match once in the file) over 1-based `line`/`column`. If `ok` is `false` with
   `candidates`, repeat the same call with all previous parameters plus 1-based `targetIndex`, and confirm that
   `applied` is `true` before proceeding.
3. **Batch linting (`lint_files`)**: Inspect every entry for `timedOut: true` or `notAnalyzedReason`, and check
   top-level `more: true` for incomplete batches.
4. **Run configurations and overrides (`get_run_configurations` -> `execute_run_configuration` /
   `xdebug_start_debugger_session`)**: Launch either a saved `configurationName` OR a runnable `filePath` + 1-based
   `line` (never both). Pass `programArguments`, `workingDirectory`, or `envs` only when
   `supportsDynamicLaunchOverrides` is `true`, and pass a single whitespace string `" "` to clear a saved string
   override.
5. **Cross-language XDebugger (`xdebug_*`)**: The `xdebug_*` prefix is JetBrains' cross-language XDebugger API (JVM,
   Python, JS/TS, Go, PHP, Ruby, C/C++, Rust), not PHP-only. Set at least one breakpoint before calling
   `xdebug_start_debugger_session`. Pass `sessionId` on every call when multiple sessions are active.
   `xdebug_set_breakpoints` ID updates overwrite full state (pass all 6 required keys, as shown
   in [references/tools-reference.md](references/tools-reference.md)), and `xdebug_remove_breakpoints` requires `owner`
   (`"agent"` or `"user"`) per item.
6. **Changelists (`*_changelist`)**: Use changelists to isolate pending edits for separate logical slices when working
   incrementally or when unrelated dirty files exist in the IDE. Inspect existing groups with `get_changelists`
   (`includeFiles: true`) first. Call `create_changelist` with `activate: true` and a concise `comment` to route new
   edits into a dedicated slice, and record `previousActiveChangeList` so you can restore it with
   `set_active_changelist` when finished. Call `move_changes_to_changelist` to group already-modified files into a
   slice without changing the active changelist. Switch away from an active changelist before calling
   `delete_changelist` (which requires user confirmation per Section 2.1).
7. **Specify (`spec_report_status` / `spec_specify_finished`)**: Call `spec_specify_finished` directly (never wrap
   inside `execute_tool`). In `spec_report_status`, pass `"fileProblems": []` inside every `checks` item (required by
   JSON Schema, as shown in [references/tools-reference.md](references/tools-reference.md)).

> [!CAUTION]
> Never reuse a cached `frameIndex` or `path` token after `RESUME`, `STEP_*`, `xdebug_run_to_line`, or any pause
transition, because stale handles fail or read the wrong stack frame. Re-fetch `xdebug_get_stack` and
`xdebug_get_frame_values` at each new pause, and clear `isCaptureThreadDump` or remove agent-owned breakpoints before
ending the session.

---

## 4. On-Demand Reference Router

Load only the reference file that matches your task domain:

| Reference File | Scope | Read Before Calling |
|---|---|---|
| [references/tools-reference.md](references/tools-reference.md) | Core nested schemas | `search_structural`, `rename_refactoring`, `xdebug_set_breakpoints`, `xdebug_remove_breakpoints`, `xdebug_control_session`, launch overrides, or `spec_report_status` |
| [references/jvm.md](references/jvm.md) | JVM (Java & Kotlin) | `convert_java_to_kotlin`, `jvm_debug_*` (thread dumps, exception/method breakpoints, heap snapshots, GC roots) |
| [references/go.md](references/go.md) | GoLand profiler | `run_with_profiler`, `start_cpu_recording`, `take_profile`, or `profile_*` (`profile_summary`, `profile_top_frames`, `profile_call_paths`, `profile_source_lines`) |
| [references/python.md](references/python.md) | PyCharm Python | `get_python_environment` or `configure_python_interpreter` (`venv`, `conda`, `uv`, `poetry`) |
| [references/php.md](references/php.md) | PhpStorm PHP | `get_php_project_config`, `get_composer_dependencies`, or `get_structural_patterns` for PHP |
| [references/sql.md](references/sql.md) | Database & SQL | `list_database_connections`, `introspect_schema`, `preview_table_data`, `execute_sql_query`, `execute_cross_db_query`, `export_query_result`, or `import_data` |
| [references/native.md](references/native.md) | CLion & GDB/LLDB/DAP | `*_cmake_*` (`load_cmake`, `create_cmake_profile`, `update_cmake_profile`), `xdebug_disassemble`, `xdebug_get_registers`, `xdebug_read_memory`, or `*_data_breakpoint*` |
