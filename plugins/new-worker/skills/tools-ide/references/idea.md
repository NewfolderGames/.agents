# Using the JetBrains Built-In `idea` MCP Server

Quirks, coordinates, and sub-references for JetBrains' built-in MCP server (`idea` or `jetbrains_air_ide`). Follow [../SKILL.md](../SKILL.md) for built-in-first priority, live schemas, and `CAUTION` gates.

## Coordinate Indexing
- 1-based: `line`, `column`, `read_file.offset`, `rename_refactoring.targetIndex`, `spec_report_status.lineNumber` (search result end column is exclusive).
- 0-based: `analyze_calls.childOffset`, `xdebug_get_stack.offset`, `xdebug_get_threads.offset`, `frameIndex` (`0` = top frame), `xdebug_get_process_output.startLine`, `get_profiled_run_output.startLine`, `fetch_query_result.offset`, `export_query_result.exportConfig.excludedColumnIndices`.
- Pass `projectPath` (absolute workspace root) whenever the tool's live schema defines it.

## Non-Obvious Workflows and Traps
- Call `search_symbol` first when `symbolFqn` is uncertain (set `include_external: true` for SDK/library symbols) before calling `analyze_calls`. If ambiguous, retry with one returned exact signature; expand truncated branches with the node's exact `treePath` and 0-based `childOffset`.
- For `rename_refactoring` on widely used public symbols, set `preview: true` first. Prefer a unique `contextSnippet` over `line`+`column`. If `ok` is `false` with `candidates`, repeat the exact same request plus 1-based `targetIndex`, and verify `applied` is `true`.
- On `lint_files`, check every entry for `timedOut: true` or `notAnalyzedReason`, and check top-level `more: true` for incomplete batches.
- On `execute_run_configuration` and `xdebug_start_debugger_session`, pass either `configurationName` OR `filePath` + 1-based `line` (never both). Pass `programArguments`, `workingDirectory`, or `envs` only when `supportsDynamicLaunchOverrides` is `true`; pass a single space `" "` to clear a saved string override.
- `xdebug_*` is JetBrains' cross-language XDebugger API (JVM, Python, JS/TS, Go, PHP, Ruby, C/C++, Rust), not PHP-only. Set at least one breakpoint before `xdebug_start_debugger_session`, and pass `sessionId` when multiple sessions are active. `xdebug_set_breakpoints` ID updates overwrite full state (pass all 6 required keys; see [idea/tools-reference.md](idea/tools-reference.md)), and `xdebug_remove_breakpoints` requires `owner` (`"agent"` or `"user"`) per item.
- Use changelists (`*_changelist`) to isolate logical slices when unrelated dirty files exist: inspect with `get_changelists` (`includeFiles: true`), create with `create_changelist` (`activate: true`) saving `previousActiveChangeList` to restore via `set_active_changelist`, or group existing edits with `move_changes_to_changelist`. Switch away before `delete_changelist` (requires user confirmation).
- Call `spec_specify_finished` directly (never via `execute_tool`). In `spec_report_status`, always include `"fileProblems": []` inside every `checks` item.

> [!CAUTION]
> Never reuse a cached `frameIndex` or `path` token after `RESUME`, `STEP_*`, `xdebug_run_to_line`, or any pause transition. Re-fetch `xdebug_get_stack` and `xdebug_get_frame_values` at each pause, and clear `isCaptureThreadDump` or remove agent breakpoints before ending the session.

## Core Quick Tool Map

| Task | Tool Names (Confirm Live Availability) |
|---|---|
| Intelligence, inspections, fixes | `search_symbol`, `get_symbol_info`, `analyze_calls`, `rename_refactoring`, `get_structural_patterns`, `search_structural`, `get_file_problems`, `lint_files`, `get_inspections`, `apply_quick_fix`, `reformat_file`, `optimize_imports`, `read_file` |
| Build, run configs, coverage | `build_project`, `get_run_configurations`, `execute_run_configuration`, `coverage_run_configuration`, `coverage_get_status`, `coverage_get_stats`, `coverage_get_file`, `get_project_modules`, `get_project_dependencies` |
| Cross-language XDebugger | `xdebug_start_debugger_session`, `xdebug_attach_to_process`, `xdebug_set_breakpoints`, `xdebug_list_breakpoints`, `xdebug_remove_breakpoints`, `xdebug_set_breakpoints_muted`, `xdebug_control_session`, `xdebug_run_to_line`, `xdebug_get_stack`, `xdebug_get_threads`, `xdebug_get_frame_values`, `xdebug_get_value_by_path`, `xdebug_evaluate_expression`, `xdebug_set_variable`, `xdebug_get_process_output` |
| Changelists and IDE actions | `get_changelists`, `create_changelist`, `move_changes_to_changelist`, `set_active_changelist`, `delete_changelist`, `get_repositories`, `git_status`, `execute_terminal_command`, `search_ide_actions`, `invoke_ide_action` |

## Sub-Reference Router
Load only the file matching your task domain:

| Reference | Read Before Calling |
|---|---|
| [idea/tools-reference.md](idea/tools-reference.md) | `search_structural`, `rename_refactoring`, `xdebug_set_breakpoints`, `xdebug_remove_breakpoints`, `xdebug_control_session`, launch overrides, `spec_report_status` |
| [idea/jvm.md](idea/jvm.md) | `convert_java_to_kotlin`, `jvm_debug_*` (thread dumps, exception/method breakpoints, heap snapshots, GC roots) |
| [idea/go.md](idea/go.md) | `run_with_profiler`, `start_cpu_recording`, `take_profile`, `profile_*` |
| [idea/python.md](idea/python.md) | `get_python_environment`, `configure_python_interpreter` |
| [idea/php.md](idea/php.md) | `get_php_project_config`, `get_composer_dependencies`, `get_structural_patterns` (PHP) |
| [idea/sql.md](idea/sql.md) | `list_database_connections`, `introspect_schema`, `preview_table_data`, `execute_sql_query`, `execute_cross_db_query`, `export_query_result`, `import_data` |
| [idea/native.md](idea/native.md) | `*_cmake_*`, `xdebug_disassemble`, `xdebug_get_registers`, `xdebug_read_memory`, `*_data_breakpoint*` |
