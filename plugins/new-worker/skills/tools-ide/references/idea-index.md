# Using the `intellij-index` MCP Server

Quirks and workflows for the [IDE Index MCP Server](https://plugins.jetbrains.com/plugin/29174-ide-index-mcp-server) plugin. Follow [../SKILL.md](../SKILL.md) for built-in-first priority, live schemas, and `CAUTION` gates.

## Dumb Mode and File Sync
- Most tools require smart mode. If a tool reports dumb mode or unready index, poll `ide_index_status` until `isDumbMode` is `false` and retry the same tool instead of falling back to `grep` or `idea` (the built-in server also fails during indexing).
- After creating, editing, or deleting files with built-in tools outside the IDE, call `ide_sync_files` before semantic search or diagnostics. Pass changed paths for targeted refresh or omit `paths` to refresh the root (deleted paths refresh their nearest existing parent automatically).
- If smart mode is active and a semantic search returns unexpectedly empty results, call `ide_sync_files` and retry once before concluding the symbol does not exist.

## Coordinates, Paths, Scopes, and `symbolId`
- Place 1-based `line` and `column` on the identifier token, not whitespace or punctuation. On dotted chains (`os.path.join()`), place `column` on the member token (`join`) to target the member.
- Pass project-relative paths (`src/main/App.java`) for project files. Pass plugin-returned absolute or `jar://` library paths back unchanged to read-only navigation tools or `ide_read_file`. `ide_type_hierarchy` file mode does not resolve library paths.
- Navigation, search, and `ide_file_structure` (`includeSymbolIds: true`) return opaque `symbolId` handles. Pass only one selector (`symbolId`, `file`+`line`+`column`, `language`+`symbol`, or one nested `target` variant) without mixing top-level and nested selectors. Do not compare `symbolId` handles for equality; rediscover them after `SYMBOL_ID_EXPIRED` (server restart, project close, delete-and-recreate, or cache eviction).
- Narrow searches server-side with `scope` (`project_files`, `project_and_libraries`, `project_production_files`, `project_test_files`) and `paths` (project-relative globs with `!` exclusions). An include glob whose literal prefix does not exist returns an error rather than an empty list.
- `includeGenerated` defaults to `true` for references and hierarchies (keeping Dagger/KSP/APT wiring) and `false` for class, file, symbol, and implementation lookups. Set it explicitly when generated code skews results.

## Disabled-by-Default Tools
Many tools are disabled by default in `Settings -> Tools -> Index MCP Server -> Exposed Tools` and omitted from live `tools/list`, including `ide_symbol_info`, `ide_build_project`, `ide_run_tests`, `ide_list_tests`, `ide_project_diagnostics`, `ide_change_signature`, `ide_open_project`, `ide_open_workspace`, `ide_file_structure`, `ide_find_symbol`, `ide_read_file`, and member-editing or lifecycle tools. Confirm a tool is advertised first; when disabled, fall back to [idea.md](idea.md) or project CLI.

## Non-Obvious Workflows and Traps
- Pass `dryRun: true` on `ide_refactor_rename`, `ide_refactor_safe_delete`, and `ide_change_signature` first, inspect `canApply`, `affectedFiles`, conflicts, and warnings, then apply in a second call. For Java overrides in `ide_change_signature`, target the base declaration explicitly.
- `ide_search_text` does plain substring matching by default; pass `"regex": true` for regexes.
- Treat diagnostics as fail-closed: in `ide_diagnostics`, check per-file `state`, `reason`, and `problemsTruncated` (range filters and intentions work in single-file mode only). In `ide_project_diagnostics`, an empty `problems` list means clean only when `complete` is `true` (closed files run batch analysis and skip editor-only weak warnings).
- `ide_project_diagnostics` (`analysisId`), `ide_build_project` (`buildId`), and `ide_run_tests` (`runId`) bound each request with `waitSeconds` and return `{"status": "running", ...}` while work continues. Re-call the same tool with only the returned ID (omit launch parameters) to keep waiting.
- Follow `nextCursor` or `cursor` while present. If `hasMore` is `true` without a cursor, the retention cap was hit—narrow with `scope`, `paths`, or `depth`. For large hierarchies, pass `maxNodes` for bounded BFS pages.
- Use `ide_open_project` for a single repo or worktree (no `.idea` required; pass `autoLink: true` for Maven/Gradle). For cross-repo workspaces, make one `ide_open_workspace` call listing all repos together—calling it per repo or with varying subsets creates separate windows and workspace directories.
- `ide_restart` is transient: wait for relaunch, poll `ide_index_status`, and rediscover pre-restart `symbolId` handles and cursors.

## Quick Tool Map

| Task | Tool Names (Confirm Live Availability) |
|---|---|
| Navigate symbols and hierarchies | `ide_find_references`, `ide_find_definition`, `ide_symbol_info`, `ide_find_implementations`, `ide_find_super_methods`, `ide_type_hierarchy`, `ide_call_hierarchy`, `ide_file_structure` |
| Search and read library sources | `ide_find_class`, `ide_find_symbol`, `ide_find_file`, `ide_search_text`, `ide_read_file` |
| Diagnostics, build, and tests | `ide_diagnostics`, `ide_project_diagnostics`, `ide_build_project`, `ide_list_tests`, `ide_run_tests` |
| PSI refactoring and formatting | `ide_refactor_rename`, `ide_move_file`, `ide_refactor_safe_delete`, `ide_change_signature`, `ide_structural_search_replace`, `ide_reformat_code`, `ide_optimize_imports`, `ide_edit_member`, `ide_insert_member`, `ide_replace_member` |
| Index, VFS sync, and workspaces | `ide_index_status`, `ide_sync_files`, `ide_project_status`, `ide_open_project`, `ide_open_workspace`, `ide_reload_project`, `ide_link_build_system`, `ide_import_modules`, `ide_create_module`, `ide_rename_module` |
