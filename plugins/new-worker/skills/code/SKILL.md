---
name: new::code
description: >-
  Coding, refactoring, and doc-comment workflow: read before writing, editing,
  or reviewing code or documentation.
---

# Coding and Documentation Defaults

## Project Style First
- Read the repo's guides (`AGENTS.md`, `CLAUDE.md`, `README.md`, linter and formatter configs) and 2 to 3 neighboring files before editing.
- Match existing directory layout, naming, idioms, doc style, and language. Everything below applies only where the repo defines no local standard.

## Simple, Readable, Deletable Code (KISS)
- Write straightforward code that a human pair-programmer can read in one pass without chasing layers.
- Less is more: nothing left to delete beats nothing left to add. Code does not live forever, but technical debt does.
- When you hit weird, tangled, or questionable code or architecture, ask why it exists first. If there is no strong constraint behind it, explain why it is harmful and suggest deleting or replacing it instead of patching around it.
- Co-locate code that changes together so replacing or deleting a feature removes one file or folder. Keep domain logic free of volatile outer adapters.
- Skip pass-through wrappers and speculative abstractions. Leave a small duplicated block alone until multiple real callers share one real contract.
- Validate and return early at the top of functions. Keep the happy path flat without `else` after `return`, `break`, `continue`, or `throw`.
- Use clear, positive names (`isEnabled`, `retryBudgetMs`) and tagged unions or enums instead of loose boolean flags.
- Separate distinct phases with blank lines and run the repo formatter and linter after edits.
- Format functional chains (`.filter()`, `.map()`, iterators, streams) one step per line, and pull complex predicates into named helpers or plain loops.
- When compact code (a regex, macro, reflection, or bit packing) beats 100+ lines of boilerplate, isolate it in one function or macro and document why and how it works.

## Skeleton-First for Non-Trivial Work
- For multi-function modules or multi-file changes, declare types, interfaces, signatures, doc comments, and loud-failing `TODO` stubs first (`todo!()`, `NotImplementedError`, `throw new Error("TODO: ...")`, etc.).
- Verify compilation or type-checking before filling in bodies slice by slice, deleting each stub and committing once its tests pass.
- Implement directly for small, localized edits or bug fixes.

## Error Design
- Return narrow, domain-specific error types from libraries; keep dynamic containers (`anyhow`, `eyre`) at top-level application boundaries.
- Do not leak third-party error types directly into public library APIs. Implement standard error traits (in Rust, `core::error::Error` via `thiserror` 2.x).
- Parse untrusted input into validated types once at system boundaries so inner code drops repeated checks.
- Reserve panics and assertions for programmer bugs and violated internal invariants, never untrusted input. Never put secrets or personal data in error messages.

## Tests
- Test observable public behavior and boundary inputs (empty, limits, error cases) rather than mock-heavy private internals.
- Pair every bug fix with a regression test that fails before the fix and passes after.
- Fix or delete dead and stale tests during refactors.

## Doc Comments and Technical Docs
- Follow the project's existing doc style, templates, and language first.
- Use native doc comments (`/** ... */`, `///`, Go doc comments, Python docstrings, XML docs) on modules, public symbols, types, constants, macros, and non-obvious helpers so IDE hover shows the contract.
- Write in a direct, manual-like style: factual, concise, and free of hype or filler. Do not restate parameter names or static types.
- Explain why and how, not what—especially for invariants, units, failure modes, side effects, external quirks, regexes, or macros (add a short example only when genuinely helpful).
- Stay consistent with codebase terminology (one term per concept) and do not invent new terms or undefined labels. Update or delete comments in the same edit when code changes.

## Korean Docs and Comments
- Follow the repo's Korean doc convention first.
- Otherwise use consistent formal declarative style (`~한다`, `~이다`) without conversational (`~해요`) or imperative (`~하라`) endings, and keep an objective, factual tone.
- Keep sentences short, avoid double passives (`~되어진다`), define key English terms or acronyms on first use, and keep code identifiers untranslated in backticks.

## Untangling Messy Code
- When refactoring or untangling a messy subsystem, read [references/untangling.md](references/untangling.md) first.
