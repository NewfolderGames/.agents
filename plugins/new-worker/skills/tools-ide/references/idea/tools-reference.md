# Core IntelliJ MCP Nested Schemas and Edge Cases

Use alongside [idea.md](../idea.md) for nested JSON arguments and non-obvious responses.

## `search_structural` Constraints
Key `constraints` by SSR variable name without `$` (`"b"` for `$b$`):

```json
{
  "fileType": "Java",
  "pattern": "$a$.$b$($args$)",
  "constraints": {
    "b": {
      "regex": "^get.*",
      "invertRegex": false,
      "minCount": 1,
      "maxCount": 1
    }
  }
}
```

Supported constraint fields: `regex`, `invertRegex`, `wholeWordsOnly`, `minCount`, `maxCount`, `exprType` (resolved type such as `"string"` or `"int"`), `invertExprType`, `withinHierarchy`.

## `rename_refactoring` Targeting and Responses
Target priority:
1. `contextSnippet`: exact single-occurrence snippet from `pathInProject` containing `symbolName`.
2. `line` and `column`: 1-based integers from `search_symbol`.
3. Omitted position: only when `pathInProject` declares exactly one symbol named `symbolName`.

Response handling:
- `ok: true` and `applied: true`: rename applied across PSI references.
- `ok: false` with `candidates`: repeat the identical request with all previous parameters plus 1-based `targetIndex` (never pass `targetIndex` alone).
- `ok: false` with `conflicts`: pick another `newName`.
- `error.kind == "write_failed"`: inspect `hint` for partially written files.

## `xdebug_set_breakpoints` and `xdebug_remove_breakpoints`
Every item in `xdebug_set_breakpoints.breakpoints` (1 to 50) requires all 6 keys: `enabled`, `suspendPolicy` (`"ALL"`, `"THREAD"`, or `"NONE"`), `temporary`, `isLogMessage`, `isLogStack`, and `isCaptureThreadDump`. Omit `breakpointId` for location mode (`filePath` + 1-based `line`); pass `breakpointId` for ID updates (optional `filePath`/`line` relocates a line breakpoint); pass `null` for `condition` or `logExpression` to clear it.

```json
{
  "breakpoints": [
    {
      "filePath": "src/main/java/App.java",
      "line": 42,
      "enabled": true,
      "suspendPolicy": "ALL",
      "temporary": false,
      "condition": "count > 10",
      "isLogMessage": false,
      "isLogStack": false,
      "logExpression": null,
      "isCaptureThreadDump": false
    }
  ]
}
```

Every item in `xdebug_remove_breakpoints.breakpoints` (1 to 50) requires `owner` (`"agent"` or `"user"`): combine with `breakpointId` (ID mode), `filePath` + 1-based `line` (location mode), or pass `{"owner": "agent"}` alone to clear all for that owner (pass both owners to clear everything). Default breakpoints are disabled rather than deleted.

## Dynamic Launch Overrides and `xdebug_control_session`
- Call `get_run_configurations` without `filePath` first. Pass `programArguments`, `workingDirectory`, or `envs` only when `supportsDynamicLaunchOverrides` is `true`.
- Omit or pass `null` / `""` to keep the saved value; pass a single space `" "` to clear `programArguments` or `workingDirectory` for that launch; `envs` merges onto saved vars for that launch only.
- `xdebug_control_session` returns `"running"`, `"paused"` (includes depth-0 `frameValues` when available), or `"stopped"`, plus `breakpointErrorsTail` on every action. `tracepointOutputsTail` is returned only for `action: "DRAIN_EVENTS"` (JVM only, including `TRACEPOINT_OUTPUT` with `dumpPath`/`byteCount` or `THREAD_DUMP_FAILURE`; call `DRAIN_EVENTS` again if a dump is pending).

## `spec_report_status` Check Entries
Every item in `checks` must include `description`, `status` (`"passed"` or `"failed"`), `files` (up to 2 paths relative to `specPath` with `#L<line>` or `#L<start>-L<end>`, no Markdown brackets), and `"fileProblems": []` (required by JSON Schema even though output populates it):

```json
{
  "description": "unit tests verify token refresh lock",
  "status": "passed",
  "files": ["../../src/AuthService.kt#L24-L40"],
  "fileProblems": []
}
```
