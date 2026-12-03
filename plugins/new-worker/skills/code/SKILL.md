---
name: new::code
description: >-
  Mandatory coding workflow: read before the first code edit, new module, bug
  fix, refactor, or code review. Enforces project-first conventions,
  skeleton-first stubs with incremental commits, deletable module boundaries,
  caller-focused error design, regression tests, and native declaration doc
  comments.
---

# Code Architecture, Readable Clarity, and Deletable Design

Write direct, maintainable code with low cognitive overhead so a human developer can read it on one pass, extend it
without friction, and replace or delete any feature cleanly.

## 1. Project Conventions First

Follow `rules/AGENTS.md` Section 1.1 precedence before applying Sections 2 through 5:

1. **Read repository guides and configs first**: `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `README.md`, `CONTRIBUTING.md`,
   `.editorconfig`, and linter or formatter configs override every default in this skill.
2. **Match neighboring files and Git history**: Read 2 to 3 adjacent files in the same package before writing new code,
   and inspect recent `git log` history before committing.
3. **Apply Sections 2 through 5 as defaults** only where the target repository defines no local standard.

---

## 2. Skeleton-First Workflow and Incremental Commits

Use skeleton-first implementation for non-trivial features, multi-function modules, and multi-file refactors. Implement
directly for trivial single-function edits or localized bug fixes.

### 2.1 Four-Step Skeleton-First Sequence

1. **Define types, interfaces, and signatures first**: Create module files, domain types, narrow error types, and
   function or method signatures before writing implementation bodies.
   - *Done when*: Every public contract and call-site signature is declared.
2. **Attach native doc comments and resumable `TODO` stubs**: Document each declaration's contract (inputs, invariants,
   return semantics, and failure modes) in the language's native doc-comment format. Inside each unfinished body, add
   one concise `TODO` comment (under 20 words) plus the language's idiomatic unimplemented marker (for exact markers by
   language, read [references/language-conventions.md](references/language-conventions.md)).
   - *Done when*: Every unfinished body compiles and fails loudly if called prematurely.
3. **Verify skeleton compilation**: Run the project's compiler or type checker (`tsc --noEmit`, `cargo check`,
   `go build`, or IDE build).
   - *Done when*: Compilation or type-checking exits `0` with zero signature mismatches.
4. **Fill in bodies slice by slice**: Replace one cohesive function or vertical slice at a time, delete its temporary
   `TODO` stub, and run targeted tests and linters.
   - *Done when*: Targeted tests and linters pass, and a search across touched files confirms zero temporary `TODO`
     stubs or unimplemented markers remain (unless the user explicitly requested deferred stubs).

### 2.2 Resuming Paused Sessions and Committing Slices

- **Resume from stubs**: When resuming an interrupted session, search touched modules for remaining `TODO` comments and
  unimplemented markers first to recover unfinished slices before editing.
- **Commit incrementally** (per `rules/AGENTS.md` Section 2.4): Commit the compiling skeleton after Step 3 when
  repository hooks permit stubs, then commit each implemented slice once its targeted tests pass. When hooks require
  passing tests on every commit or unrelated dirty files exist in an IntelliJ workspace, read `new::tools-intellij`
  before calling `*_changelist` tools to separate pending slices.

---

## 3. Core Engineering Invariants

### 3.1 Deletable Architecture ("Nothing Left to Remove")

1. **Co-locate by co-change**: Structure features so replacing or deleting a feature removes one file or folder rather
   than editing eight shared layers. Keep stable domain modules free of volatile outer adapters.
2. **Trace data flow directly**: Avoid pass-through controllers, services, managers, or wrappers that forward arguments
   unchanged without adding invariants.
3. **Earn every abstraction**: Keep a short 5-to-10 line snippet duplicated across two callers until multiple real
   callers or implementations share one true domain contract. When assumptions shift, reshape the module directly
   instead of adding mode flags.

### 3.2 Twenty Explained Lines Beat 200 Verbose Lines

1. **Use expressive features where they cut ceremony**: Compact regexes, macros, reflection dispatchers, bitwise
   packing, and tight domain algorithms beat 200 lines of hand-rolled boilerplate when isolated behind one clear
   function, type, or macro boundary.
2. **Attach *why* and *how* in the native doc comment**: Record why the mechanism is used, how it works step by step
   (capture groups, expansion sketch, lookup contract), and concrete input/output examples. Keep ordinary business logic
   direct and readable. For side-by-side patterns, read [references/examples.md](references/examples.md).

### 3.3 Functional Pipelines in Readable Chunks

1. Place one pipeline stage per line (`.filter()`, `.map()`, Rust iterators, Java streams).
2. Extract non-trivial predicates and transforms into named functions (`isSettledInvoice`, `toLedgerRow`).
3. Split long pipelines or domain-meaning transitions into 2 to 3 named milestone variables (`activeSubscriptions` ->
   `chargesByAccount`).

---

## 4. Rhythm, Guard Clauses, Types, and Error Design

### 4.1 Spacing, Guards, and Naming

1. **Vertical rhythm**: Separate variable setup, control-flow blocks, distinct procedural phases, and final `return`
   statements with blank lines. Run the repository's configured formatter and linter after edits (for unconfigured
   language defaults, read [references/language-conventions.md](references/language-conventions.md)).
2. **Early guard returns**: Validate inputs, permissions, and error cases at the top of the function and return early.
   Keep the success path at base indentation without `else` after a terminating `return`, `break`, `continue`, or
   `throw`.
3. **Clear types and names**: Use intent-revealing identifiers (`invoiceTotalCents`, `retryBudgetMs`), positive boolean
   names (`isEnabled`, `hasValidToken`, `canPublish`), standard conversion prefixes (`as_*`, `to_*`, `into_*`), and
   tagged unions or `enum` variants with exhaustive `switch`/`match` instead of loose boolean flags.

### 4.2 Error Design for Callers

When defining, refactoring, or wrapping error types, read [references/error-design.md](references/error-design.md). Keep
these invariants across every language:

1. **Separate library and application errors**: Return structured, narrow operation-specific error types from libraries;
   reserve dynamic context containers for top-level application boundaries.
2. **Reserve panics and assertions for bugs**: Use panics or assertions strictly for internal invariants, never for
   untrusted or end-user inputs.
3. **Parse once at boundaries**: Validate untrusted primitives into domain types (`EmailAddress`) at system entry points
   so downstream code drops repeated checks.
4. **Speak in domain terms**: Model failures in problem-domain terms, embed third-party causes rather than leaking
   dependency types, implement standard error traits, and exclude secrets or personal data from error strings.

---

## 5. Tests, Untangling, and Declaration Doc Comments

### 5.1 Test Curation

1. **Assert public behavior**: Test observable outputs, state transitions, and real boundary fakes rather than private
   wiring or mock-heavy internals.
2. **Cover boundaries with table-driven cases**: Exercise normal paths, empty inputs, limits, and explicit error
   variants.
3. **Reproduce defects with regression tests**: Confirm the root cause in code before patching, and pair every bug fix
   with a regression test that fails against the buggy code and passes after the fix.
4. **Remove dead tests**: Fix or delete stale, flaky, or permanently disabled tests during refactors.

### 5.2 Codebase Untangling and Structural Audits

When untangling, cleaning up, or auditing a messy subsystem, read [references/untangling.md](references/untangling.md)
before editing files. It covers the four coupling smells, the five-step untangling sequence, `python3` structural
analysis scripts, IDE PSI-safe renames (`new::tools-intellij`), and fresh-context read-only audits.

### 5.3 Native Declaration Doc Comments

1. **Use native doc comments on declarations**: Document modules, public symbols, domain types, constants, macros, and
   non-obvious internal helpers in the language's native doc format (`/** ... */`, `///`, Go doc comments, docstrings,
   XML docs, PHPDoc) so IDE hover previews surface full contracts. For language syntax and tag matrices, read
   [references/doc-comments.md](references/doc-comments.md).
2. **Scale signal to complexity and omit restatements**: Write a crisp one-sentence summary on obvious functions; expand
   boundary APIs with invariants, units, failure triggers, side effects, cross-links, and examples. Omit comments or tags
   that repeat identifier names or static types, and delete workaround comments when removing the workaround.
3. **Reserve inline comments (`//`, `#`)** for short title-case phase headers (`// Input Validation`) and deep why/how
   rationale on external quirks or concurrency ordering. Read `new::docs` before drafting boundary API docblocks,
   dense-code rationale blocks, or Korean documentation.

---

## 6. Reference Router

| Branch / Need | Reference File |
|---|---|
| Unimplemented stub markers or unconfigured TypeScript, React, Go, Rust, or Java idioms | [references/language-conventions.md](references/language-conventions.md) |
| Defining or refactoring error types (`core::error::Error`, `thiserror` 2.x, cross-language) | [references/error-design.md](references/error-design.md) |
| Untangling a messy subsystem, coupling smells, structural scripts, or post-refactor audits | [references/untangling.md](references/untangling.md) |
| Language-specific doc-comment tags, symbol links, and worked declaration examples | [references/doc-comments.md](references/doc-comments.md) |
| Side-by-side examples of chunked pipelines, explained dense code, deletable modules, and skeletons | [references/examples.md](references/examples.md) |
