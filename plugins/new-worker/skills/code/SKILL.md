---
name: new::code
description: >-
  ALWAYS activate whenever writing, editing, refactoring, debugging, or reviewing code
  in any language. Follows target repository conventions first and falls back to
  general-purpose defaults for skeleton-first incremental implementation, incremental
  commits, readable removable architecture, native language doc comments (JSDoc/TSDoc,
  Rustdoc, Javadoc, Go doc, Python docstrings), caller-focused error types, functional
  pipeline chunking, test curation, and codebase untangling.
---

# Code Architecture, Readable Clarity, and Deletable Design

Write direct, maintainable code with low cognitive overhead so the human developer can read it on one pass, continue
working on it without friction, and replace or delete any part cleanly.

## 1. Project Conventions Always Come First

Every rule in Sections 2 through 6 acts as a general-purpose fallback. Before choosing patterns, folder layouts, naming
styles, comment formats, or commit formats, inspect the target repository first:

1. **Project guides and configs win**: `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `README.md`, `CONTRIBUTING.md`,
   `.editorconfig`, and linter or formatter configs (`eslint`, `biome`, `rustfmt`, `checkstyle`, `golangci-lint`)
   override every default in this skill.
2. **Blend into neighboring code and Git history**: Read 2 to 3 adjacent files in the same package before writing new
   code, and inspect recent `git log` history before committing. Match existing directory conventions, error types,
   state management, testing patterns, and commit message style so your changes match the repository unless you were
   asked to refactor them.
3. **Fall back to these defaults only when unconfigured**: Apply Sections 2 through 6 when the target repository defines
   no local standard for that concern.

---

## 2. Skeleton-First Incremental Implementation and Commits

Build non-trivial changes from the outside in so module contracts, types, and call flows are validated before writing
full implementation bodies. This approach keeps diffs focused and lets a paused or handed-off session resume without
re-deriving the design.

### 2.1 When to Use Skeleton-First Implementation

- Use skeleton-first implementation for non-trivial new features, multi-function modules, and multi-file refactors.
- Implement directly for trivial single-function edits or localized bug fixes.

### 2.2 Four-Step Skeleton-First Workflow

1. **Define types, interfaces, and signatures first**: Create module files, domain types, narrow error types, and
   function or method signatures before writing implementation bodies.
2. **Attach native doc comments and resumable `TODO` stubs**: Document each declaration's contract (inputs, invariants,
   return semantics, and failure modes) in the language's native doc-comment format. Inside each unfinished body, add
   one concise `TODO` comment describing the remaining task (under 20 words, matching `new::docs`) followed by the
   language's idiomatic unimplemented marker.
3. **Verify compilation of the skeleton**: Run the project's compiler or type checker (`tsc --noEmit`, `cargo check`,
   `go build`, or IDE build) to confirm that module boundaries, signatures, and call sites align before filling in
   logic.
4. **Fill in bodies slice by slice**: Replace one cohesive function or vertical slice at a time, delete its temporary
   `TODO` comment, and run targeted tests and linters. Before declaring the task complete, verify that zero temporary
   `TODO` stubs or unimplemented markers remain unless the user explicitly requested deferred stubs.

### 2.3 Language-Specific Unimplemented Markers

Use the target repository's existing stub convention when present. Otherwise use these idiomatic placeholders so the
skeleton compiles and fails loudly if called prematurely:

| Language                    | Unimplemented Marker                                   | Notes                                                               |
|-----------------------------|--------------------------------------------------------|---------------------------------------------------------------------|
| **Rust**                    | `todo!("...")`                                         | Prefer `todo!()` over `unimplemented!()` for planned work           |
| **TypeScript / JavaScript** | `throw new Error("TODO: ...")`                         | Use the repository's `NotImplementedError` class if one exists      |
| **Java**                    | `throw new UnsupportedOperationException("TODO: ...")` | Standard runtime exception for unfinished methods                   |
| **Kotlin**                  | `TODO("...")`                                          | Standard library function returning `Nothing`                       |
| **Go**                      | `panic("TODO: ...")`                                   | Return a sentinel error instead when callers check error returns    |
| **Python**                  | `raise NotImplementedError("TODO: ...")`               | Standard built-in exception for unfinished bodies                   |
| **C#**                      | `throw new NotImplementedException("TODO: ...")`       | Standard BCL exception for unimplemented stubs                      |
| **PHP**                     | `throw new \LogicException('TODO: ...');`              | Use `\BadMethodCallException` when repository conventions prefer it |

### 2.4 Resuming Paused Sessions

When resuming an interrupted or handed-off session, search touched modules for remaining `TODO` comments and
unimplemented markers first to recover the unfinished slices and their documented contracts before editing code.

### 2.5 Commit Incrementally as Slices Land

Follow `rules/AGENTS.md` Section 2.4 for universal commit hygiene (match repository commit conventions, omit
`Co-Authored-By` trailers, stage only slice files, and never push without explicit instruction):

1. **Commit the compiling skeleton when hooks allow**: After Step 3 confirms compilation, commit the skeleton as its own
   logical unit when repository pre-commit hooks and linters permit `TODO` or unimplemented markers. If hooks reject
   stubs or require passing tests on every commit, group the skeleton with the first passing slice (or separate pending
   slices in IntelliJ changelists via `new::tools-intellij` until ready to commit).
2. **Commit each implemented slice**: Commit each cohesive implemented slice once its targeted tests and checks pass.

---

## 3. Core Engineering Philosophy

### 3.1 Nothing Left to Remove (Deletable Architecture)

1. **Optimize for easy replacement and removal**: Structure features so replacing or deleting a feature means deleting
   one file or directory, not editing code across eight shared layers.
2. **Avoid "lasagna" indirection**: Do not stack pass-through controllers, services, managers, adapters, and factories
   that only forward arguments unchanged. Trace inputs -> domain logic -> side effects directly without jumping across
   five files.
3. **Earn every abstraction**: Duplicate a short, clear 5-to-10 line snippet across two callers rather than coupling
   unrelated workflows through a premature shared helper with boolean mode flags. Extract an interface or shared module
   only when multiple real callers or implementations share a true domain contract today.
4. **Redesign cleanly when requirements shift**: When early assumptions no longer hold, reshape the module directly for
   today's requirements rather than adding special-case flags to brittle code.

### 3.2 Twenty Explained Lines Beat 200 Verbose Lines

Simplicity means low reading and maintenance cost, **not** fear of expressive language features:

1. **Do not bloat code into 200 lines of "self-documenting" ceremony**: Complex regexes, declarative/procedural macros,
   reflection dispatchers, bitwise packing, and compact domain algorithms are welcome whenever they replace hundreds of
   lines of repetitive boilerplate or hand-rolled state machines.
2. **Isolate and explain *why* + *how***: Encapsulate the dense mechanism behind one clear function, type, or macro
   boundary, and attach the explanation in the language's native doc comment (`/** ... */`, `///`, Go doc comment, or
   docstring) with symbol links and concrete input/output examples so IDE hover tooltips surface it at call sites:
    - **Why** this mechanism is used (for example, eliminating 200 lines of duplicate packet decoders or avoiding
      hot-path allocations).
    - **How** it works step by step (capture-group breakdown for a regex, expansion sketch for a macro, lookup contract
      for reflection) plus concrete input/output examples.
3. **Spend tokens for clarity, never false brevity**: Conversely, never cram ordinary business logic into nested
   ternaries or cryptic variable names only to save tokens. See [references/examples.md](references/examples.md) for
   side-by-side patterns.

### 3.3 Functional Pipelines in Readable Chunks

Functional chaining (`.filter().map().flatMap()`, Rust iterators, Java streams) is idiomatic and clear when chunked for
human eyes:

1. Format multi-step pipelines with **one stage per line**.
2. Extract non-trivial predicates and transforms into **named functions** (`isSettledInvoice`, `toLedgerRow`) instead of
   nesting multi-line anonymous lambdas inside `.map(...)`.
3. When a pipeline grows long or changes domain meaning mid-flight, split it into **2 to 3 named milestone variables**
   (`activeSubscriptions` -> `chargesByAccount`) so types and intent stay obvious at each step.

---

## 4. Vertical Rhythm, Guard Clauses, Types, and Error Design

### 4.1 Spacing and Guard Clauses

1. **Vertical breathing room**: Separate variable setup, control-flow blocks (`if`, `for`, `switch`, `match`), discrete
   procedural phases, and final `return` statements with blank lines so code never reads like a dense wall.
2. **Early guard returns**: Validate inputs, permissions, and error cases at the top of the function and return early.
   Keep the main success path unindented at the base level, and never write `else` after a terminating `return`,
   `break`, `continue`, or `throw`.
3. **Run project formatters**: Run the target repository's configured formatter and linter after edits
   (see [references/language-conventions.md](references/language-conventions.md) for language defaults when
   unconfigured).

### 4.2 Naming and Type Discipline

1. **Intent-revealing names**: Use clear, full identifiers (`invoiceTotalCents`, `retryBudgetMs`, `userRole`). Keep
   single-letter names only for tiny loop counters (`i`, `j`) or trivial one-expression lambdas.
2. **Positive booleans**: Name booleans affirmatively with auxiliary prefixes (`isEnabled`, `hasValidToken`,
   `canPublish`, `shouldRetry`) to avoid double negatives (`!isDisabled`).
3. **Standard conversions**: Follow `as_*` (free view/borrow), `to_*` (computed/allocated conversion), and `into_*`
   (ownership-consuming transform) where idiomatic.
4. **Illegal states unrepresentable**: Replace loose combinations of boolean flags and raw status strings with tagged
   unions / `enum` variants and exhaustive `switch` / `match` statements.

### 4.3 Error Design for Callers

Design error types for the caller who must handle failures rather than for the author who propagates them (adapted from
Roman Kashitsyn, [*Designing error types in Rust*](https://mmapped.blog/posts/12-rust-error-handling)).
Read [references/error-design.md](references/error-design.md) for worked Rust (`core::error::Error`, `thiserror` 2.x)
and cross-language patterns:

1. **Separate library errors from application errors**: Libraries expose APIs to other code and must return structured,
   narrow failure types. Applications interact with humans and can use dynamic context containers at top-level
   boundaries.
2. **Prefer specific operation errors over global enums**: Give each fallible operation or cohesive boundary its own
   narrow error type listing only the failures that the operation can produce, rather than a catch-all type or
   project-wide enum.
3. **Reserve panics and assertions for bugs**: Use panics or assertions for internal invariants and severe contract
   violations, never for invalid external or end-user inputs.
4. **Lift input validation into boundary types**: Parse untrusted primitives once into validated domain types (such as
   `EmailAddress`) at system boundaries so downstream functions drop repeated validation and validation error variants.
5. **Model errors in problem-domain terms and embed over wrap**: Describe domain failures (`ConnectionFailed`,
   `TxNotFound`, `SignatureVerificationFailed`) instead of leaking error types from transitive dependencies. Flatten
   multi-backend errors into shared domain variants, attach operation and path context when wrapping OS I/O errors, and
   exclude secrets or personal data from formatted error strings.
6. **Implement standard error traits**: Implement the host language's standard error interface or trait so callers can
   compose, log, and report failures uniformly.

---

## 5. Co-Change Boundaries and Codebase Untangling

Evaluate module boundaries with one question: **must these pieces change together?** Pieces that change together belong
in the same feature folder. Pieces that change for unrelated reasons belong apart, and stable domain modules must not
depend on volatile outer adapters.

### 5.1 Four Coupling Smells to Remove

1. **Hidden links**: Duplicated business rules/constants that drift out of sync, implicit global state, or temporal
   call-order traps not enforced by types.
2. **Needless links**: Leaked internal data layouts, core domain code importing transport/vendor specifics directly, or
   general functions taking caller-specific flags.
3. **Surplus**: Pass-through wrappers that add zero invariants, speculative interfaces with only one implementation and
   no need for a test seam, unused exports, and dead feature flags.
4. **Special-case patches**: Single-caller `if` branches, ignored errors, arbitrary `sleep` retries, and disabled tests
   that signal a missing domain concept.

### 5.2 Five-Step Untangling Workflow

When asked to untangle or clean up a messy subsystem:

1. **Confirm scope**: Ask whether to include `Comments` cleanup (deleting stale/restating comments) and `Tests` cleanup
   (replacing brittle implementation-coupled tests with behavioral tests) alongside the refactor.
2. **Catalog coupling first**: List the hidden links, needless links, surplus wrappers, and special cases before editing
   files.
3. **Group under structural fixes**: Map multiple symptoms to the single design change that eliminates them cleanly.
4. **Scaffold and migrate incrementally**: Follow Section 2 to validate new types and signatures first, migrate callers
   slice by slice, commit each increment, and delete dead layers.
5. **Verify behavior and audit**: Update tests last so existing tests catch regressions during migration, then audit
   with a fresh read-only subagent (Section 5.4) until zero dead code or special-case leftovers remain.

### 5.3 Test Curation

Keep test suites fast, readable, and coupled to public behavior rather than private implementation details:

1. **Assert behavior over internal wiring**: Prefer observable outputs, state transitions, and real boundary fakes over
   mock-heavy assertions that break on safe refactors.
2. **Use table-driven fixtures for boundaries**: Cover normal paths, empty inputs, upper/lower limits, and explicit
   error variants in compact parameterized cases.
3. **Verify root causes and pair bug fixes with regression tests**: Reproduce the defect and confirm its root cause in
   code before adopting a reported diagnosis or band-aid patch. Add a failing test reproducing the defect before or
   alongside every bug fix so the regression cannot silently return.
4. **Remove dead and permanently disabled tests**: Fix or delete stale, flaky, or permanently skipped tests during
   refactors instead of leaving commented-out assertions in the suite.

### 5.4 Automation Scripts, Structural Analysis, and Audits

Replace error-prone manual repetition with deterministic `python3` scripts and fresh-context verification:

1. **Batch transforms**: Write a `python3` script for mechanical multi-file transforms, fixture generation, and
   migration checks instead of editing dozens of files by hand. When `new::tools-intellij` is active, prefer IDE
   PSI-safe
   `rename_refactoring` for cross-file language symbol renames.
2. **Skeleton extraction**: When an unfamiliar module is large, run a script to list exported types and function
   signatures so you see the contract map without reading every body at once.
3. **Import-direction and co-change checks**: Script import graphs when untangling modules to verify that core domain
   packages do not import volatile adapters, and inspect `git log` co-change frequency to locate hidden coupling.
4. **Keep the repository clean ("nothing left to remove")**: Store temporary analysis or migration scripts in an
   external
   scratch directory outside the target repository (such as your host's scratch directory or a private `mktemp -d`
   folder) and remove them when done. Commit scripts into `scripts/` with clear usage documentation only when teammates
   or CI pipelines reuse them.
5. **Post-refactor audit**: Use a fresh read-only subagent after untangling a module to scan for leftover dead code,
   stale comments, or missed edge cases.

---

## 6. Signal-Scaled Comments and Documentation

Keep short comments literal, direct, and free of filler, and activate `new::docs` (when available) when drafting
substantive documentation, boundary API docblocks, Korean documentation (공식 문어체 평서형 사용, 명령조 금지), or
dense-code rationale blocks.

1. **Prefer native doc comments on declarations**: Document modules, exported or public symbols, domain types,
   constants, macros, and non-obvious internal helpers with the host language's native doc-comment format (JSDoc/TSDoc,
   Rustdoc, Javadoc, KDoc, Go doc comments, Python docstrings, C# XML docs, or PHPDoc) rather than
   detached plain comments so IDE hover previews, navigation links, and doc generators surface full context at every
   call site.
2. **Use each language's structured doc features for context**: Use native tags, headings, and cross-references
   (`@param`, `@returns`, `@throws`, `{@link}`, `# Errors`, `# Panics`, `# Safety`, `# Examples`, `` [`Symbol`] ``,
   `[Symbol]`, `Args:` / `Raises:`, `<see cref="..."/>`) to record what signatures omit: units, valid ranges,
   invariants, side effects, idempotency, concurrency assumptions, failure triggers, and clickable links to related
   types or specs. Read [references/doc-comments.md](references/doc-comments.md) for language-specific syntax, tag
   mappings, and worked examples.
3. **Zero code-restating comments or tag boilerplate**: Never write comments or doc tags that repeat the identifier
   name or static type (`// increment counter`, `@param id - The id`, `@returns The result`). Omit redundant parameter
   types in statically typed languages unless a project linter requires them. When you delete a workaround, delete its
   comment too.
4. **Phase headers and deep *why*/*how* rationale blocks**: Reserve plain comments (`//` or `#`) inside function bodies
   for short title-case phase headers (`// Input Validation`, `// Ledger Settlement`) and multi-paragraph rationale on
   external protocol quirks, concurrency or lock ordering, and non-obvious failure modes.
5. **Scale docblocks to complexity**:
    - **Simple, obvious functions**: Use native doc-comment syntax with a crisp one-sentence summary (plus cross-links
      when helpful) when parameter names and types already express the full contract, unless project linters require
      full tags.
    - **Boundary APIs and complex contracts**: Document the summary, non-obvious parameter invariants and units, return
      semantics, error/panic triggers, side effects or idempotency, clickable links to related types or errors, and a
      short usage example.

---

## 7. Reference Guides and Sources

- [references/doc-comments.md](references/doc-comments.md): Language feature matrix, structured tag usage, symbol
  linking,
  and worked doc-comment examples for TypeScript/JavaScript, Rust, Java, Kotlin, Go, Python, C#, and PHP.
- [references/error-design.md](references/error-design.md): Goals for caller-focused error design, before/after Rust
  examples updated for `core::error::Error` and `thiserror` 2.x, semver and stack-size trade-offs, and cross-language
  mappings.
- [references/language-conventions.md](references/language-conventions.md): Default idioms for TypeScript, React, Go,
  Rust, and Java when the target repository does not define its own rules.
- [references/examples.md](references/examples.md): Worked examples of readable functional chunking, *20 explained lines
  vs. 200 verbose lines* (regex, macro, and lock rationale blocks), deletable modules, and skeleton-first incremental
  implementation.
- **Sources**:
    - Roman Kashitsyn (2022). [*Designing error types in Rust*](https://mmapped.blog/posts/12-rust-error-handling).
    - The Rust Standard Library. [*When to use `panic!` vs
      `Result`*](https://doc.rust-lang.org/std/macro.panic.html#when-to-use-panic-vs-result).
    - Alexis King (2019). [*Parse, don't
      validate*](https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/).
