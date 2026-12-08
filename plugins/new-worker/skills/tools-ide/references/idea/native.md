# IntelliJ Native CMake, GDB, LLDB, and DAP MCP Tools

Required parameters carry `*`. Always pass `projectPath`. Use [idea.md](../idea.md) for general breakpoints, launches, and source-level inspection.

## CMake Profiles and Reload
Profile tools persist config immediately, **but changes do not take effect until `load_cmake` runs**. Batch edits, then call `load_cmake` once:
- `load_cmake` (`projectRoot`, `timeoutMs`): reloads CMake for all enabled profiles (spawns external CMake processes).
- `create_cmake_profile` (`name`*, `buildOptions`, `buildType`, `disableOthers`, `enabled`, `environment`, `generationDir`, `generationOptions`, `passSystemEnvironment`, `timeoutMs`, `toolchainName`): defaults `buildType` to `Debug`; fails if `name` exists.
- `update_cmake_profile` (`name`*, ...): passing `environment` replaces all existing env vars on that profile.
- `enable_cmake_profiles` (`names`*, `disableOthers`, `timeoutMs`), `disable_cmake_profiles` (`names`*, `timeoutMs`), `delete_cmake_profiles` (`names`*, `timeoutMs`): always pass `names` as a JSON array of strings even for one profile.

> [!CAUTION]
> Confirm with the user before `load_cmake`, `delete_cmake_profiles`, or passing `environment` to `update_cmake_profile`.

## Native Debugger Invariants (GDB, LLDB, DAP)
- Session must be suspended first (`xdebug_control_session` `WAIT_FOR_PAUSE` or `PAUSE`).
- Every raw `address` must start with `0x` (for example `"0xE000ED28"`); bare numbers fail.
- `xdebug_get_registers`, `xdebug_read_memory`, and `xdebug_disassemble` take an **integer** `threadId` (from `xdebug_get_registers`, or `null` for selected frame), not the string display name from `xdebug_get_threads`.
- Never reuse a cached `frameIndex` after `RESUME`, `STEP_*`, `xdebug_run_to_line`, or any pause transition.

## Registers, Memory, Disassembly, and Watchpoints
- `xdebug_get_registers` (`frameIndex`, `registerNames`, `registerSets`, `sessionId`, `threadId`, `timeout`): sets are `General Purpose`, `System`, `Floating Point`, `Other`, `All` (256-register cap; check `unmatched`/`truncated`, use `hexValue` for address math).
- `xdebug_read_memory` (`address`*, `byteOrder` [`LITTLE`, `BIG`], `count` 1..256, `sessionId`, `threadId`, `timeout`, `width` 1|2|4|8): atomic read; returns an error without partial data if any byte is unmapped.
- `xdebug_disassemble` (`address`, `count` 1..256, `flavor` [`INTEL`, `ATT`], `frameIndex`, `sessionId`, `threadId`, `timeout`): omits `address` to start at frame PC; check `current`, missing `symbol`/`symbolOffset`, and `nextAddress` when `truncated` is `true`.
- `xdebug_set_data_breakpoint` (`accessType` [`READ`, `WRITE`, `ANY`], `address`, `expression`, `sessionId`, `sizeBytes` 1|2|4|8, `timeout`): pass either `expression` OR `0x` `address` + `sizeBytes`; unmute breakpoints first or watchpoints will not arm.
- `xdebug_list_data_breakpoints` / `xdebug_remove_data_breakpoint` (`breakpointId`, `owner` [`user`, `agent`], `removeAll`): defaults `owner` to `"agent"`.

> [!CAUTION]
> Remove agent watchpoints immediately after capturing the offending stack—CPUs usually have only 4 hardware watchpoint slots.
