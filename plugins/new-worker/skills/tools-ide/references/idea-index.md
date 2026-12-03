# Using the `intellij-index` MCP Server

This guide covers durable workflows and traps for the `intellij-index` server provided by the
[IDE Index MCP Server](https://plugins.jetbrains.com/plugin/29174-ide-index-mcp-server) JetBrains plugin. Follow
[../SKILL.md](../SKILL.md) for built-in-first tool priority, capability-domain routing, live-schema precedence, and
`CAUTION` gates. Inspect live MCP tool lists and JSON schemas for exact tool availability and parameters.

---

## 1. Index Readiness (Dumb Mode) and File Sync

1. **Wait through dumb mode instead of switching tools**: Most `intellij-index` tools require smart mode. If a tool
   reports dumb mode or an unready index, call `ide_index_status`. While `isDumbMode` is `true`, wait and retry the
   same `intellij-index` call rather than falling back to `grep` or `idea` (the built-in server also fails during
   indexing).
2. **Sync VFS after external edits**: After creating, editing, or deleting files with built-in agent tools outside the
   IDE, call `ide_sync_files` before running semantic search or diagnostics. Pass changed paths for targeted refreshes
   or omit `paths` to refresh the project root. Deleted paths refresh their nearest existing parent automatically.
3. **Confirm sparse results before concluding absence**: If smart mode is active and a semantic search returns
   unexpectedly empty results, call `ide_sync_files` and retry once before concluding that the symbol does not exist.

---

## 2. Targeting, Paths, Scopes, and `symbolId` Handles

1. **1-based coordinates on the identifier token**: Place `line` and `column` on the symbol name rather than whitespace
   or punctuation. On dotted expressions (such as `os.path.join()`), place `column` on the member token (`join`) when
   targeting the member instead of the module.
2. **Project-relative paths vs library paths**: Pass project-relative paths (`src/main/App.java`) for project files.
   When a search or navigation tool returns an absolute path or `jar://` URL for a dependency or library file, pass that
   returned path back unchanged to read-only navigation tools or `ide_read_file`. Note that `ide_type_hierarchy` file
   mode does not resolve library paths.
3. **Reuse exact `symbolId` handles carefully**:
   - Navigation, search, and `ide_file_structure` (`includeSymbolIds: true`) return opaque `symbolId` handles.
   - Pass a single selector (`symbolId`, `file` + `line` + `column`, `language` + `symbol`, or one nested `target`
     variant) without mixing top-level and nested selectors.
   - Handles are non-canonical and must not be compared for equality. They expire on server restart, project close,
     file delete-and-recreate, idle timeout, or cache eviction. Rediscover the symbol after `SYMBOL_ID_EXPIRED`.
4. **Filter server-side with `scope` and `paths`**: Narrow searches using `scope` (`project_files`,
   `project_and_libraries`, `project_production_files`, `project_test_files`) and `paths` (project-relative globs with
   leading `!` exclusions) rather than paginating wide results client-side. An include glob whose literal prefix does
   not exist returns an error rather than an empty list.
5. **Check `includeGenerated` defaults**: Generated-source inclusion defaults to `true` for references and hierarchies
   (preserving Dagger, KSP, and annotation-processor wiring) and `false` for class, file, symbol, and implementation
   lookups. Pass `includeGenerated` explicitly when generated sources skew results.

---

## 3. Disabled-by-Default Tools and Fallback

Many `intellij-index` tools are disabled by default in IDE settings (`Settings -> Tools -> Index MCP Server -> Exposed
Tools`) and omitted from live `tools/list`, including `ide_symbol_info`, `ide_build_project`, `ide_run_tests`,
`ide_list_tests`, `ide_project_diagnostics`, `ide_change_signature`, `ide_open_project`, `ide_open_workspace`,
`ide_file_structure`, `ide_find_symbol`, `ide_read_file`, and member-editing or lifecycle tools.

Verify that a tool is advertised before calling it. When a needed tool is disabled, fall back to `idea`
([idea.md](idea.md)) for IDE-backed builds, quick docs, or structural search, or use project CLI tools via the shell
runner.

---

## 4. Core Non-Obvious Workflows and Traps

1. **Dry-run risky refactorings first**: Pass `dryRun: true` on `ide_refactor_rename`, `ide_refactor_safe_delete`, and
   `ide_change_signature` before applying changes. Inspect `canApply`, `affectedFiles`, conflict counts, and warnings,
   then apply in a second call. For Java overrides in `ide_change_signature`, select the base declaration explicitly.
2. **Regex is opt-in in `ide_search_text`**: `ide_search_text` performs plain substring matching by default. Pass
   `"regex": true` explicitly when using regular expressions.
3. **Fail-closed diagnostics (`ide_diagnostics` and `ide_project_diagnostics`)**:
   - In `ide_diagnostics`, inspect per-file `state`, `reason`, and `problemsTruncated`. Range filters and intentions
     apply to single-file mode only.
   - In `ide_project_diagnostics`, treat an empty `problems` list as clean only when `complete` is `true`. Closed files
     run batch analysis and omit editor-only weak warnings.
4. **Async polling for long operations**: `ide_project_diagnostics` (`analysisId`), `ide_build_project` (`buildId`), and
   `ide_run_tests` (`runId`) bound each request with `waitSeconds` and return `{"status": "running", ...}` when work
   continues in the IDE. Re-invoke the same tool with only the returned ID (omit original launch parameters) to keep
   waiting without hitting MCP client timeouts.
5. **Pagination and hierarchy budgets**: Follow `nextCursor` or `cursor` while present. If `hasMore` is `true` without a
   cursor, the server cache or retention cap was reached; narrow the query with `scope`, `paths`, or `depth`. For large
   call or type hierarchies, opt into bounded BFS pages with `maxNodes`.
6. **Workspaces, worktrees, and restarts**:
   - Use `ide_open_project` for a single repository or git worktree (IntelliJ does not require `.idea`; pass
     `autoLink: true` for Maven or Gradle).
   - For multiple repositories that require cross-repository intelligence, make one `ide_open_workspace` call listing
     all repositories together. Never call `ide_open_workspace` once per repository or with varying subsets because each
     distinct set creates a separate window and workspace directory.
   - Use `ide_project_status` to inspect open and lifecycle-managed projects.
   - `ide_restart` is transient rather than terminal: wait for the IDE to relaunch, poll `ide_index_status` until it
     answers, and rediscover any pre-restart `symbolId` handles or cursors.

---

## 5. Task-to-Tool Quick Map

Use this map to pick the right tool name before reading its live MCP schema:

| Task | Tool Names (Confirm Live Availability) |
|---|---|
| Navigate symbols and hierarchies | `ide_find_references`, `ide_find_definition`, `ide_symbol_info`, `ide_find_implementations`, `ide_find_super_methods`, `ide_type_hierarchy`, `ide_call_hierarchy`, `ide_file_structure` |
| Search and read library sources | `ide_find_class`, `ide_find_symbol`, `ide_find_file`, `ide_search_text`, `ide_read_file` |
| Diagnostics, build, and tests | `ide_diagnostics`, `ide_project_diagnostics`, `ide_build_project`, `ide_list_tests`, `ide_run_tests` |
| PSI refactoring and formatting | `ide_refactor_rename`, `ide_move_file`, `ide_refactor_safe_delete`, `ide_change_signature`, `ide_structural_search_replace`, `ide_reformat_code`, `ide_optimize_imports`, `ide_edit_member`, `ide_insert_member`, `ide_replace_member` |
| Index, VFS sync, and workspaces | `ide_index_status`, `ide_sync_files`, `ide_project_status`, `ide_open_project`, `ide_open_workspace`, `ide_reload_project`, `ide_link_build_system`, `ide_import_modules`, `ide_create_module`, `ide_rename_module` |
