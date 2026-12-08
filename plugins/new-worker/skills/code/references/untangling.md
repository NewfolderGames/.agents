# Untangling Messy Code

Read this alongside [../SKILL.md](../SKILL.md) when cleaning up or auditing a tangled subsystem. Judge every boundary by one question: must these pieces change together?

## Coupling Smells to Look For
- Duplicated rules or constants that drift, implicit global state, or hidden call-order traps not enforced by types.
- Domain code importing transport or vendor details directly, leaked internal layouts, or caller-specific mode flags.
- Pass-through wrappers that add no invariants, single-implementation interfaces with no test seam, unused exports, and dead flags.
- Single-caller `if` patches, ignored errors, arbitrary `sleep` retries, and permanently disabled tests hiding a broken design.

## Untangling Sequence
1. Question weird code first: ask why confusing abstractions or workarounds exist before touching them. Prefer deleting or replacing dead/harmful layers over patching around them.
2. Confirm scope with the user, including whether to clean up stale comments and rewrite implementation-coupled tests.
3. Catalog observed smells with `file:line` references, then group symptoms under the root structural change that removes them.
4. Migrate incrementally: declare new contracts first, move callers slice by slice, commit passing slices, and delete obsolete layers.
5. Update tests last so existing behavioral tests catch regressions, then run a fresh read-only subagent audit for leftover dead code or stale comments.

## Mechanical Refactors
- Use a `python3` script for repetitive multi-file transforms or import-graph checks; keep temporary scripts outside the target repo and delete them when done.
- When an IDE MCP server (`intellij-index` or `idea`) is active, read `new::tools-ide` and prefer PSI symbol renames over text search-and-replace.
