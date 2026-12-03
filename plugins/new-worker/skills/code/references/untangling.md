# Codebase Untangling, Coupling Smells, and Structural Audits

Read this reference alongside [../SKILL.md](../SKILL.md) when untangling, refactoring, or auditing a messy subsystem.

Evaluate every module boundary with one question: **must these pieces change together?** Pieces that change together
belong in the same feature folder. Pieces that change for unrelated reasons belong apart, and stable domain modules must
stay free of volatile outer adapters.

## 1. Four Coupling Smells to Remove

1. **Hidden links**: Duplicated business rules or constants that drift out of sync, implicit global state, or temporal
   call-order traps not enforced by types.
2. **Needless links**: Leaked internal data layouts, core domain code importing transport or vendor specifics directly,
   or general functions accepting caller-specific mode flags.
3. **Surplus**: Pass-through wrappers that add zero invariants, speculative interfaces with one implementation and no
   test seam, unused exports, and dead feature flags.
4. **Special-case patches**: Single-caller `if` branches, ignored errors, arbitrary `sleep` retries, and permanently
   disabled tests that signal a missing domain concept.

## 2. Five-Step Untangling Workflow

Execute these steps in order when cleaning up a subsystem:

1. **Confirm scope**: Ask the user whether to include `Comments` cleanup (deleting stale or restating comments) and
   `Tests` cleanup (replacing implementation-coupled tests with behavioral tests) alongside the structural refactor.
   - *Done when*: Refactor scope, comment cleanup, and test cleanup boundaries are confirmed.
2. **Catalog coupling before editing**: Record every observed hidden link, needless link, surplus wrapper, and
   special-case patch with `file:line` references.
   - *Done when*: Every target symptom in the subsystem is listed and traced to its source.
3. **Group symptoms under structural fixes**: Map multiple symptoms to the single design change that eliminates them
   cleanly.
   - *Done when*: Each cataloged smell maps to a concrete structural change rather than a local workaround.
4. **Scaffold and migrate incrementally**: Follow [../SKILL.md](../SKILL.md) Section 2 to validate new types and
   signatures first, migrate callers slice by slice, commit each passing slice, and delete dead layers.
   - *Done when*: All callers use the new contracts and every dead wrapper or obsolete path is removed.
5. **Verify behavior and run a fresh audit**: Update tests last so existing behavioral tests catch regressions during
   migration, then run a fresh read-only subagent audit (Section 3 item 5).
   - *Done when*: All tests pass and the read-only audit reports zero dead code, stale comments, or special-case
     leftovers.

## 3. Structural Analysis, Automation Scripts, and Audits

Replace error-prone manual repetition with deterministic `python3` scripts and fresh-context verification:

1. **Batch transforms and PSI renames**: Write a `python3` script for mechanical multi-file transforms, fixture
   generation, and migration checks instead of hand-editing dozens of files. When an IDE MCP server (`intellij-index`,
   `idea`, or `jetbrains_air_ide`) is active, read `new::tools-ide` first and prefer PSI-safe symbol renames
   (`ide_refactor_rename` or `rename_refactoring`) for cross-file language symbol renames.
2. **Skeleton extraction**: When an unfamiliar module is large, run a script to list exported types and function
   signatures so you see the contract map without reading every function body at once.
3. **Import-direction and co-change checks**: Script import graphs to verify that core domain packages do not import
   volatile outer adapters, and inspect `git log` co-change frequency to locate hidden coupling.
4. **Keep the repository clean ("nothing left to remove")**: Store temporary analysis or migration scripts in an
   external scratch directory outside the target repository (per [../../../harnesses/README.md](../../../harnesses/README.md)
   or a private `mktemp -d` directory) and remove them when finished. Commit scripts under `scripts/` with clear usage
   documentation only when teammates or CI pipelines reuse them.
5. **Post-refactor audit**: Dispatch a fresh read-only subagent after untangling a module to scan touched files for
   leftover dead code, stale comments, or missed edge cases.
