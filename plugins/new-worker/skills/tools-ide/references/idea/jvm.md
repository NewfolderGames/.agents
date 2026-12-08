# IntelliJ JVM MCP Tools (Java and Kotlin)

Required parameters carry `*`. Always pass `projectPath`. Follow [../../SKILL.md](../../SKILL.md) and [idea.md](../idea.md).

## Java-to-Kotlin Conversion
- `convert_java_to_kotlin` (`file_paths`*, `fix_external_usages`): converts `.java` files inside one Kotlin-configured module to `.kt`.

> [!CAUTION]
> Confirm with the user and pass `file_paths` from one module only. Keep `fix_external_usages: true` (default) unless isolating edits, inspect every path in `externalUsageFiles`, and run `build_project` afterward.

## JVM Exception and Method Breakpoints
- `jvm_debug_list_exception_breakpoints` / `jvm_debug_set_exception_breakpoint` (`exceptionClass`*, `condition`, `enabled`, `isLogMessage`, `isLogStack`, `logExpression`, `notifyCaught`, `notifyUncaught`, `suspendPolicy`): requires a fully qualified class name (`java.lang.IllegalStateException`); at least one of `notifyCaught` or `notifyUncaught` must be `true`.
- `jvm_debug_list_method_breakpoints` / `jvm_debug_set_method_breakpoint` (`classPattern`*, `methodName`*, `condition`, `enabled`, `isLogMessage`, `isLogStack`, `logExpression`, `suspendPolicy`, `watchEntry`, `watchExit`): watches entry (`watchEntry`, default `true`) or exit (`watchExit`, default `false`). Method breakpoints on concrete lines appear in `xdebug_list_breakpoints` instead.

> [!CAUTION]
> Updates keyed by `exceptionClass` or `classPattern`+`methodName` overwrite the entire breakpoint—pass every field you want to keep, and ask before overwriting user-owned breakpoints. Mismatched method patterns fail silently (verify with `jvm_debug_list_method_breakpoints`). Remove these breakpoints with `xdebug_remove_breakpoints`.

## Thread Dumps and Tracepoint Draining
- `jvm_debug_get_thread_dump` (`count`, `includeExtended`, `interval`, `sessionId`, `timeout`): captures 1 to 10 dumps (`count * interval <= 300000` ms) to temp files (33 retained). Keep `includeExtended: true` for virtual threads and Kotlin coroutines.
- Pair `xdebug_set_breakpoints` (`isCaptureThreadDump: true`) with `xdebug_control_session(action="DRAIN_EVENTS")` from [idea.md](../idea.md), and clear the flag before finishing.

## JDI Heap Leak Investigation (Suspended Session)
For GC roots, start from a local run config with **Attach memory agent** enabled (unavailable on remote debug):

1. `jvm_debug_memory_class_snapshot` (`baselineId`, `gcBefore`, `gcCycles`, `includePackagePrefixes`, `limit`, `minDelta`, `sessionId`): omit `baselineId` for baseline, pass it for deltas. Avoid `gcBefore: true` on latency-sensitive or remote JVMs (stop-the-world `System.gc()`).
2. `jvm_debug_memory_get_instances` (`typeHandle`*, `limit`, `sessionId`): sample `@handle` instances and `fieldHints` (default `5`, max `50`).
3. `jvm_debug_memory_read_fields` (`reads`*, `groupBy`, `sessionId`): read fields on `handle` or static fields on `typeHandle` (requires `fieldPath`). `groupBy` paths must appear in `reads`:
   ```json
   {
     "reads": [
       { "handle": "@123", "fieldPath": "name", "label": "name" },
       { "typeHandle": "@type42", "fieldPath": "CACHE", "label": "cache" }
     ],
     "groupBy": ["name"]
   }
   ```
4. `jvm_debug_memory_closest_gc_roots` (`objectHandles`*, `sessionId`): shortest retention trees to GC roots (local memory agent required).

## Dependency Bytecode
Call `idea` `read_file` with `jar://`, `jrt://`, or `/path/to/lib.jar!/pkg/ClassName.class` to read decompiled sources.
