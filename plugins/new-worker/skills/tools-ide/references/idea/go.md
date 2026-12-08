# IntelliJ GoLand Profiler and `pprof` MCP Tools

Required parameters carry `*`. Always pass `projectPath`. Follow [../../SKILL.md](../../SKILL.md) and [idea.md](../idea.md).

## Profiled Runs and Capturing `.pprof`
- `run_with_profiler` (`runConfig`*): launches a saved Go run config with profiling enabled and returns `session`, profile kinds, and sample types.
- `list_profiled_runs`, `get_profiled_run_output` (`session`*, `maxLines` 1..1000, `startLine` 0-based; pass `endLine` to page), `stop_profiled_run` (`session`*).
- `start_cpu_recording` (`session`*) / `stop_cpu_recording` (`session`*): saves `.pprof` and returns its path + default `profile_summary`.
- `take_profile` (`kind`*, `session`*, `duration`): pass `duration` (1..300s) for `cpu`, omit for snapshot kinds.
- `list_profiles` (`limit` 1..200, `scope` [`recent`, `open`, `session`], `session`): pass `session` when `scope` is `"session"`.

## Analyzing `.pprof` Files
Pass the saved `.pprof` path as `profile`:
- `profile_summary` (`profile`*, `sampleType`): totals, CPU use, top 5 hot functions; switch `sampleType` (`alloc_space`, `inuse_space`) as needed.
- `profile_top_frames` (`profile`*, `limit`, `root`, `sampleType`, `sortBy` [`self`, `cumulative`]).
- `profile_call_paths` (`profile`*, `target`*, `depth` 1..64, `limit` 1..50, `sampleType`): ranked callers reaching `target`.
- `profile_source_lines` (`function`*, `profile`*, `limit` 1..200, `sampleType`): if code changed after profiling, rebuild and re-profile or check line numbers against the profiled SHA.
