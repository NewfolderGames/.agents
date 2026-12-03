# Language-Specific Conventions (Defaults When Unspecified by Project)

Apply these conventions only when the target project's `AGENTS.md`, `CLAUDE.md`, `README.md`, linter configuration, or surrounding files do not establish another style.

## 1. TypeScript

1. **Contracts and shapes**: Prefer `interface` for object shapes and public contracts. Use `type` for unions, intersections, mapped types, and primitive aliases.
2. **State modeling**: Model multi-state lifecycles (`idle`, `loading`, `ready`, `failed`) as discriminated unions with an explicit tag field (`status` or `kind`) rather than optional fields and boolean combinations.
3. **Functional pipelines**: Break `.filter()`, `.map()`, and `.flatMap()` chains across one line per stage. Extract non-trivial inline callbacks into named functions (`isBillableItem`, `toLineSummary`) or split long pipelines at domain boundaries.
4. **Type narrowing**: Prefer explicit type guards and exhaustive `switch` checks (`satisfies never` in the default branch) over `as` type assertions. When a type assertion is unavoidable, add a brief comment stating the invariant that guarantees safety.
5. **Doc comments**: Use TSDoc/JSDoc (`/** ... */`) with `@param`, `@returns`, `@throws`, `@example`, and
   `{@link Symbol}` for non-obvious contracts, omitting redundant `{Type}` annotations already expressed by TypeScript.
   See [doc-comments.md](doc-comments.md).

## 2. React

1. **Component boundaries**: Keep one primary component per file. Extract a subcomponent when a JSX subtree manages independent state or obscures the parent layout, without splitting tiny markup fragments prematurely.
2. **Declarations and props**: Declare components with `function` declarations and an explicit `Props` interface unless neighboring components standardize on another form.
3. **Memoization discipline**: Follow the repository's React version and compiler setup. Where React Compiler is not enabled, wrap callbacks passed to memoized children or effect dependencies in `useCallback`, and wrap expensive derived computations in `useMemo`.
4. **Styling hooks**: Prefer data attributes (`data-state`, `data-active`) or CSS variables over concatenating class names with nested template literals, unless the project standardizes on a utility helper such as `clsx` or `cn`.
5. **Shared UI primitives**: Reuse existing design-system primitives before building one-off buttons, dialogs, or inputs.
6. **Component and prop docs**: Document exported components and non-obvious `Props` interface fields with JSDoc
   (`/** ... */`, `@defaultValue`, `{@link ...}`) so callers see behavior and defaults on hover.

## 3. Go

1. **Guard-clause error handling**: Check errors immediately (`if err != nil { return ... }`) and wrap errors with context (`fmt.Errorf("load account %s: %w", id, err)`). Never follow a terminating `return` with `else`.
2. **Concrete types first**: Define interfaces on the consumer side only when multiple implementations or test seams are genuinely required. Return concrete structs from constructors.
3. **Boundary validation**: Trim whitespace and validate non-empty identifiers at package or transport boundaries before persistence calls.
4. **Doc comments**: Start package comments and exported symbol comments with the exact symbol name
   (`// ParseToken validates...`). Use Go 1.19+ `[Symbol]` and `[pkg.Symbol]` doc links plus runnable `Example*` tests
   where helpful, as described in [doc-comments.md](doc-comments.md).

## 4. Rust

1. **Domain modeling**: Model mutually exclusive states and typed errors with `enum` variants. Use validated newtypes (`struct AccountId(String)`, `struct EmailAddress(String)` with `FromStr` / `TryFrom`) to prevent argument-order bugs and lift input validation to system boundaries.
2. **Error design**: Follow [error-design.md](error-design.md) for Rust libraries and applications (`core::error::Error`, `thiserror` 2.x, narrow domain enums, stack-size boxing, and `anyhow`/`eyre` at binary boundaries).
3. **Iterator pipelines**: Format multi-step iterator chains (`.iter().filter(...).map(...).collect()`) one adapter per line. When closures grow past two lines or borrow lifetimes become complex, split the chain into named bindings or use a plain `for` loop with `continue`.
4. **Macros and `unsafe`**: Use procedural or declarative macros (`macro_rules!`) when they eliminate repetitive boilerplate across types. Pair every non-trivial macro with a doc comment showing a concrete expansion sketch, and precede every `unsafe` block with a `// SAFETY:` comment proving the invariant.
5. **API naming and docs**: Follow Rust API Guidelines (`as_*` free borrow view, `to_*` allocating/computing conversion,
   `into_*` ownership transfer, no `get_` prefix on plain getters). Include `# Errors`, `# Panics`, `# Safety`, and
   runnable `# Examples` doctests on public items whenever those conditions apply, linking related symbols with
   intra-doc links (`` [`Type::method`] ``). See [doc-comments.md](doc-comments.md).

## 5. Java

1. **Records and immutability**: Prefer `record` types and sealed interfaces (`sealed interface ... permits ...`) for immutable domain data and algebraic state modeling on modern JDKs. Follow standard `get*`/`is*` conventions on traditional classes and beans.
2. **Null safety and guard clauses**: Enforce non-null invariants at constructor and public method entry points (`Objects.requireNonNull`) or via the project's nullness annotations (`@NonNull`, `@Nullable`). Keep method bodies flat with early returns.
3. **Stream pipelines**: Format `Stream` pipelines one operation per line using method references (`Order::isPaid`) or named helper methods rather than multi-line inline lambdas.
4. **Reflection and annotations**: When framework integration, serialization, or code generation relies on reflection or custom annotations, document the runtime lookup contract, target retention rules, and failure modes directly on the entry point.
5. **Javadoc**: Use Javadoc (`/** ... */`) with `@param`, `@return`, `@throws`, `{@link Class#method}`, `{@code ...}`,
   and `{@snippet ...}` (`<pre>{@code ...}</pre>` on toolchains older than JDK 18) for boundary APIs and non-obvious
   contracts. See [doc-comments.md](doc-comments.md).

## 6. Unimplemented Stub Markers (Skeleton-First Workflow)

Use the target repository's existing stub convention when present. Otherwise use these idiomatic placeholders so the
compiling skeleton fails loudly if called prematurely:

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
