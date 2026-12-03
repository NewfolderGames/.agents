# Using the `intellij-debugger` MCP Server

This guide covers durable workflows and traps for the `intellij-debugger` server provided by the
[Debugger MCP Server](https://plugins.jetbrains.com/plugin/29233-debugger-mcp-server) JetBrains plugin. Follow
[../SKILL.md](../SKILL.md) for built-in-first tool priority, capability-domain routing, live-schema precedence, and
`CAUTION` gates. Inspect live MCP tool lists and JSON schemas for exact tool availability and parameters.

---

## 1. Core Debugging Sequence

Use the debugger to verify runtime state instead of guessing from static source when execution flow or runtime values
are unclear:

1. Discover a debuggable run configuration with `list_run_configurations` (or a running Android process with
   `list_android_processes`).
2. Set breakpoints with `set_breakpoint` **before** starting the session so execution pauses at the target line.
3. Launch with `start_debug_session` (or `execute_run_configuration` with `mode: "debug"`), after confirming host
   launch approval per [../SKILL.md](../SKILL.md).
4. Call `wait_for_pause` immediately after `start_debug_session`, `resume_execution`, or any step command (`step_over`,
   `step_into`, `step_out`, `run_to_line`). Execution-control tools return immediately with `newState: "running"` and do
   not wait for the target to pause.
5. Read variables, stack summary, source context, and current location from the `wait_for_pause` response or from one
   `get_debug_session_status` call. Avoid separate `get_variables`, `get_stack_trace`, and `get_source_context` calls
   unless you need another stack frame or wider bounds.
6. Terminate the session with `stop_debug_session` and remove temporary agent breakpoints with `remove_breakpoint` when
   finished.

---

## 2. Coordinates, Paths, and Run vs Debug Sessions

1. **Absolute file paths required**: `set_breakpoint`, `run_to_line`, `jump_to_line`, and `get_source_context` require
   **absolute** `file_path` values. Target files inside JARs with the `!/` separator (for example,
   `/path/to/lib-sources.jar!/com/example/Foo.kt`).
2. **Coordinates**: `line` is **1-based** (matching the editor). `frame_index` is **0-based** (`0` is the active top
   frame; switch context with `select_stack_frame` before inspecting caller variables or evaluating caller expressions).
3. **Session and project scoping**: Omit `session_id` when only one debug session is active. Always pass `project_path`
   when multiple IDE projects are open.
4. **Ordinary `run:` sessions vs debug sessions**: Calling `execute_run_configuration` with `mode: "run"` returns a
   `run:` session ID for `list_run_sessions`, `get_run_console_output`, and `stop_run_session`. Debug tools reject
   `run:` IDs. A `starting` status is not confirmation of successful startup; inspect session status and console output.

---

## 3. Non-Obvious Traps and Language Limits

1. **Expression safety filter**: `evaluate_expression`, breakpoint `condition`, and `log_message` `{expression}`
   placeholders pass through the IDE's configured safety mode (`Unrestricted`, `Default blocklist`, or `Read-only`).
   - In `Default blocklist` and `Read-only` modes, interpolated string templates (Kotlin `${...}`, JS backticks, Python
     f-strings, Ruby `#{...}`) are rejected outright. Rewrite with plain references or string concatenation.
   - If the safety filter blocks an expression, switch to `get_variables` or a simpler read-only expression rather than
     retrying blocked process, filesystem, network, reflection, or environment calls.
2. **Tracepoints and console output**:
   - Create non-stopping tracepoints by combining `suspend_policy: "none"` with `log_message`. Tracepoints never
     populate `breakpointHit`.
   - Read retained output and logpoints with `get_console_output` (or `get_run_console_output` for `run:` sessions). If
     `hasDeferredOutput` is `true`, read again later to capture queued output.
   - Console offsets and line numbers are not durable polling cursors because the IDE console buffer is cyclic and can
     shift or clear.
   - `list_breakpoints` always reports `hitCount: 0`.
3. **Native languages (Rust, C, C++, Go, Swift on LLDB/GDB)**:
   - Method calls inside `evaluate_expression` and complex types in `set_variable` may fail; prefer `get_variables` for
     inspection.
   - `{expression}` placeholders inside `log_message` are rejected at `set_breakpoint`; pass a plain message or a single
     bare `{expr}`.
4. **Python `jump_to_line` (pydevd)**:
   - `jump_to_line` moves the paused execution point inside the current function **without** running skipped lines (use
     `run_to_line` to execute intervening code).
   - `isError: true` with `status: "completion_unverified"` means outcome is unknown rather than confirmed failure. Do
     not retry automatically; inspect the session first.
5. **Android attach**: `list_android_processes` and `attach_android_debugger` require the Android plugin and a connected
   device or emulator. New attachments use default debugger state and do not inherit a run configuration's LLDB startup
   commands or symbol directories.

---

## 4. When to Escalate to `idea`

Switch to [idea.md](idea.md) (and its sub-references under [idea/](idea/)) when you need capabilities that
`intellij-debugger` does not expose:

- JVM exception or method breakpoints, JVM/coroutine thread dumps, and JDI heap snapshots or GC roots
  ([idea/jvm.md](idea/jvm.md)).
- Native disassembly, CPU registers, raw memory reads, or hardware data watchpoints ([idea/native.md](idea/native.md)).
- General non-Android process attach (`xdebug_attach_to_process`), agent/user breakpoint ownership isolation, dynamic
  launch overrides (`programArguments`, `workingDirectory`, `envs`), or ad-hoc `filePath` + `line` launches.

---

## 5. Task-to-Tool Quick Map

Use this map to pick the right tool name before reading its live MCP schema:

| Task | Tool Names (Confirm Live Availability) |
|---|---|
| Discover and control debug sessions | `list_run_configurations`, `start_debug_session`, `stop_debug_session`, `list_debug_sessions`, `list_android_processes`, `attach_android_debugger` |
| Ordinary `run:` sessions and console | `execute_run_configuration`, `list_run_sessions`, `get_run_console_output`, `stop_run_session` |
| Breakpoints and tracepoints | `set_breakpoint`, `remove_breakpoint`, `list_breakpoints` |
| Execution stepping and waiting | `wait_for_pause`, `resume_execution`, `pause_execution`, `step_over`, `step_into`, `step_out`, `run_to_line`, `jump_to_line` |
| Runtime inspection and evaluation | `get_debug_session_status`, `get_console_output`, `get_stack_trace`, `select_stack_frame`, `list_threads`, `get_variables`, `set_variable`, `get_source_context`, `evaluate_expression` |
