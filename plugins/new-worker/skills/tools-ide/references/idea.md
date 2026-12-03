# Using the JetBrains Built-In `idea` MCP Server

This guide covers durable workflows, coordinates, and sub-references for JetBrains' built-in IDE MCP server (`idea` or
`jetbrains_air_ide`). Follow [../SKILL.md](../SKILL.md) for built-in-first tool priority, capability-domain routing,
live-schema precedence, and `CAUTION` gates. Inspect live MCP tool lists and JSON schemas for exact tool availability
and parameters.

When `intellij-index` or `intellij-debugger` is also active, use `idea` for its exclusive capabilities (SQL and
databases, VCS changelists, profiler, code coverage, `apply_quick_fix` and `get_inspections`, CMake/Python/PHP
environment tools, `jvm_debug_*`, native registers/memory/disassembly/watchpoints, general process attach, dynamic
launch overrides, and IDE terminal or actions) and as a fallback when a community tool is absent or disabled.

---

## 1. Coordinate Indexing Rules

Verify the indexing base before passing coordinates between `idea` tools:

- **1-based coordinates**: `line`, `column`, `read_file.offset`, `rename_refactoring.targetIndex`, and
  `spec_report_status.lineNumber`. The end column in search results is exclusive.
- **0-based coordinates**: `analyze_calls.childOffset`, `xdebug_get_stack.offset`, `xdebug_get_threads.offset`,
  `frameIndex` (`0` is the active top stack frame), `xdebug_get_process_output.startLine`,
  `get_profiled_run_output.startLine`, `fetch_query_result.offset`, and
  `export_query_result.exportConfig.excludedColumnIndices`.

Pass `projectPath` (the absolute workspace root path) whenever the tool's live schema defines `projectPath`.

---

## 2. Core Non-Obvious Workflows and Traps

Follow these rules that raw schemas omit or under-specify:

1. **Call hierarchy (`search_symbol` -> `analyze_calls`)**: Call `search_symbol` first when `symbolFqn` is uncertain
   (set `include_external: true` for SDK or library declarations). If `analyze_calls` reports ambiguity, retry with one
   returned exact signature. To expand a truncated branch, pass the node's exact `treePath` array and 0-based
   `childOffset`.
2. **Safe PSI rename (`rename_refactoring`)**: When renaming widely used public symbols, set `preview: true` first.
   Prefer `contextSnippet` (must match once in the file) over 1-based `line` and `column`. If `ok` is `false` with
   `candidates`, repeat the same call with all previous parameters plus 1-based `targetIndex`, and confirm that
   `applied` is `true` before proceeding.
3. **Batch linting (`lint_files`)**: Inspect every entry for `timedOut: true` or `notAnalyzedReason`, and check
   top-level `more: true` for incomplete batches.
4. **Run configurations and overrides (`get_run_configurations` -> `execute_run_configuration` or
   `xdebug_start_debugger_session`)**: Launch either a saved `configurationName` OR a runnable `filePath` + 1-based
   `line` (never both). Pass `programArguments`, `workingDirectory`, or `envs` only when
   `supportsDynamicLaunchOverrides` is `true`, and pass a single whitespace string `" "` to clear a saved string
   override.
5. **Cross-language XDebugger (`xdebug_*`)**: The `xdebug_*` prefix is JetBrains' cross-language XDebugger API (JVM,
   Python, JS/TS, Go, PHP, Ruby, C/C++, Rust), not PHP-only. Set at least one breakpoint before calling
   `xdebug_start_debugger_session`. Pass `sessionId` on every call when multiple sessions are active.
   `xdebug_set_breakpoints` ID updates overwrite full state (pass all 6 required keys, as shown in
   [idea/tools-reference.md](idea/tools-reference.md)), and `xdebug_remove_breakpoints` requires `owner` (`"agent"` or
   `"user"`) per item.
6. **Changelists (`*_changelist`)**: Use changelists to isolate pending edits for separate logical slices when working
   incrementally or when unrelated dirty files exist in the IDE. Inspect existing groups with `get_changelists`
   (`includeFiles: true`) first. Call `create_changelist` with `activate: true` and a concise `comment` to route new
   edits into a dedicated slice, and record `previousActiveChangeList` so you can restore it with
   `set_active_changelist` when finished. Call `move_changes_to_changelist` to group already-modified files into a
   slice without changing the active changelist. Switch away from an active changelist before calling
   `delete_changelist` (which requires user confirmation per [../SKILL.md](../SKILL.md)).
7. **Specify (`spec_report_status` / `spec_specify_finished`)**: Call `spec_specify_finished` directly (never wrap
   inside `execute_tool`). In `spec_report_status`, pass `"fileProblems": []` inside every `checks` item (required by
   JSON Schema, as shown in [idea/tools-reference.md](idea/tools-reference.md)).

> [!CAUTION]
> Never reuse a cached `frameIndex` or `path` token after `RESUME`, `STEP_*`, `xdebug_run_to_line`, or any pause
> transition because stale handles fail or read the wrong stack frame. Re-fetch `xdebug_get_stack` and
> `xdebug_get_frame_values` at each new pause, and clear `isCaptureThreadDump` or remove agent-owned breakpoints before
> ending the session.

---

## 3. On-Demand `idea` Sub-Reference Router

Load only the sub-reference file that matches your task domain:

| Reference File | Scope | Read Before Calling |
|---|---|---|
| [idea/tools-reference.md](idea/tools-reference.md) | Core nested schemas | `search_structural`, `rename_refactoring`, `xdebug_set_breakpoints`, `xdebug_remove_breakpoints`, `xdebug_control_session`, launch overrides, or `spec_report_status` |
| [idea/jvm.md](idea/jvm.md) | JVM (Java and Kotlin) | `convert_java_to_kotlin`, `jvm_debug_*` (thread dumps, exception/method breakpoints, heap snapshots, GC roots) |
| [idea/go.md](idea/go.md) | GoLand profiler | `run_with_profiler`, `start_cpu_recording`, `take_profile`, or `profile_*` (`profile_summary`, `profile_top_frames`, `profile_call_paths`, `profile_source_lines`) |
| [idea/python.md](idea/python.md) | PyCharm Python | `get_python_environment` or `configure_python_interpreter` (`venv`, `conda`, `uv`, `poetry`) |
| [idea/php.md](idea/php.md) | PhpStorm PHP | `get_php_project_config`, `get_composer_dependencies`, or `get_structural_patterns` for PHP |
| [idea/sql.md](idea/sql.md) | Database and SQL | `list_database_connections`, `introspect_schema`, `preview_table_data`, `execute_sql_query`, `execute_cross_db_query`, `export_query_result`, or `import_data` |
| [idea/native.md](idea/native.md) | CLion and GDB/LLDB/DAP | `*_cmake_*` (`load_cmake`, `create_cmake_profile`, `update_cmake_profile`), `xdebug_disassemble`, `xdebug_get_registers`, `xdebug_read_memory`, or `*_data_breakpoint*` |
