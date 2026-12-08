# Using the `intellij-debugger` MCP Server

Quirks and workflows for the [Debugger MCP Server](https://plugins.jetbrains.com/plugin/29233-debugger-mcp-server) plugin. Follow [../SKILL.md](../SKILL.md) for built-in-first priority, live schemas, and `CAUTION` gates.

## Core Debug Sequence
1. Find a debuggable run config with `list_run_configurations` (or a running Android process with `list_android_processes`).
2. Call `set_breakpoint` before starting the session so execution pauses at the target line.
3. Launch with `start_debug_session` (or `execute_run_configuration` with `mode: "debug"`) after user confirmation.
4. Call `wait_for_pause` right after `start_debug_session`, `resume_execution`, or any step command (`step_over`, `step_into`, `step_out`, `run_to_line`); execution-control tools return immediately with `newState: "running"`.
5. Read variables, stack summary, source context, and location from the `wait_for_pause` response or one `get_debug_session_status` call instead of calling `get_variables`, `get_stack_trace`, and `get_source_context` separately.
6. End with `stop_debug_session` and clean up temporary breakpoints with `remove_breakpoint`.

## Paths, Coordinates, and `run:` vs Debug Sessions
- `set_breakpoint`, `run_to_line`, `jump_to_line`, and `get_source_context` require **absolute** `file_path` values. Target JAR entries with `!/` (`/path/to/lib-sources.jar!/com/example/Foo.kt`).
- `line` is 1-based; `frame_index` is 0-based (`0` = active top frame; call `select_stack_frame` before inspecting or evaluating in caller frames).
- Omit `session_id` when only one debug session is active; pass `project_path` when multiple projects are open.
- `execute_run_configuration` with `mode: "run"` returns a `run:` session ID for `list_run_sessions`, `get_run_console_output`, and `stop_run_session`. Debug tools reject `run:` IDs. A `starting` status does not confirm startup—check session status and console output.

## Traps and Language Limits
- `evaluate_expression`, breakpoint `condition`, and `log_message` `{expression}` placeholders go through the IDE safety filter (`Unrestricted`, `Default blocklist`, or `Read-only`). In `Default blocklist` and `Read-only`, interpolated strings (Kotlin `${...}`, JS backticks, Python f-strings, Ruby `#{...}`) are rejected outright—use plain references or concatenation. If blocked, switch to `get_variables` or a simpler read-only expression instead of retrying blocked I/O, reflection, or env calls.
- Create non-stopping tracepoints with `suspend_policy: "none"` + `log_message` (tracepoints never populate `breakpointHit`). Read output via `get_console_output` (or `get_run_console_output`); if `hasDeferredOutput` is `true`, read again later. Console offsets and line numbers are not durable cursors because the buffer is cyclic. `list_breakpoints` always reports `hitCount: 0`.
- On native languages (Rust, C, C++, Go, Swift on LLDB/GDB), method calls in `evaluate_expression` and complex types in `set_variable` may fail—prefer `get_variables`. `log_message` rejects `{expression}` placeholders inside strings; pass a plain message or a single bare `{expr}`.
- On Python (pydevd), `jump_to_line` moves the paused line within the current function without running skipped lines (use `run_to_line` to run them). `isError: true` with `status: "completion_unverified"` means outcome is unknown—inspect the session before retrying.
- `list_android_processes` and `attach_android_debugger` require the Android plugin and a connected device/emulator; new attachments do not inherit a run config's LLDB startup commands or symbol directories.

## When to Switch to `idea`
Escalate to [idea.md](idea.md) for capabilities `intellij-debugger` lacks:
- JVM exception/method breakpoints, JVM/coroutine thread dumps, and JDI heap snapshots or GC roots ([idea/jvm.md](idea/jvm.md)).
- Native disassembly, registers, raw memory, or hardware watchpoints ([idea/native.md](idea/native.md)).
- Non-Android process attach (`xdebug_attach_to_process`), agent/user breakpoint ownership isolation, dynamic launch overrides (`programArguments`, `workingDirectory`, `envs`), or ad-hoc `filePath`+`line` launches.

## Quick Tool Map

| Task | Tool Names (Confirm Live Availability) |
|---|---|
| Sessions and attach | `list_run_configurations`, `start_debug_session`, `stop_debug_session`, `list_debug_sessions`, `list_android_processes`, `attach_android_debugger` |
| Ordinary `run:` sessions | `execute_run_configuration`, `list_run_sessions`, `get_run_console_output`, `stop_run_session` |
| Breakpoints and tracepoints | `set_breakpoint`, `remove_breakpoint`, `list_breakpoints` |
| Stepping and waiting | `wait_for_pause`, `resume_execution`, `pause_execution`, `step_over`, `step_into`, `step_out`, `run_to_line`, `jump_to_line` |
| Inspection and evaluation | `get_debug_session_status`, `get_console_output`, `get_stack_trace`, `select_stack_frame`, `list_threads`, `get_variables`, `set_variable`, `get_source_context`, `evaluate_expression` |
