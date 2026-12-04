---
name: new::personal-scout-init
description: >-
  Personal repository living-map initializer: read when opting an owned
  repository into tracked living documentation under res/docs/ with
  res/docs/docs.toml, optional mdbook SUMMARY.md, Layer 1 _generated/ sync,
  and initial new::project-scout drafting.
---

# Personal Living-Map Initializer (`new::personal-scout-init`)

Initialize an owned repository for two-layer living documentation using personal `res/docs/` defaults. This skill uses zero standalone scripts and delegates all deterministic extraction and drafting to the active `new-worker` harness tools (`scout_prescan.py` and `new::project-scout`).

## 1. Preconditions and Safety Gates

1. Confirm that the user owns the target repository and explicitly wants to opt it into tracked living documentation. Never run this workflow on external third-party repositories.
2. Follow `rules/AGENTS.md` Section 1.2 unconditionally: never copy `.env` secret values or IDE `envs` into `res/docs/`.

## 2. Initialization Procedure

Execute these steps in order:

1. **Create the opt-in manifest**: Write `res/docs/docs.toml` with the personal default schema:
   ```toml
   [project_scout]
   schema_version = 1
   optional_slices = ["decisions"]
   exclude_paths = []
   ```
   If the repository stores documentation under another directory (such as `docs/`), ask the user once before substituting `<docs_dir>/docs.toml`.
2. **Optionally create a static `mdbook` table of contents**: If the user wants `mdbook` navigation, write `res/docs/SUMMARY.md` once linking the entry hubs (`README.md`, `00-runbook.md`, `01-capability-map.md`, `02-architecture.md`, `03-conventions.md`, `04-decisions.md`) and `_generated/` indices. Layer 1 `sync` never overwrites `SUMMARY.md`.
3. **Generate machine-owned indices**: Locate `scout_prescan.py` via the active host adapter (`harnesses/README.md`) and run:
   ```bash
   python3 <scout-prescan-path> sync --repo "<target-root>"
   ```
   Verify that `res/docs/_generated/snapshot.md` and `res/docs/_generated/entrypoints.md` exist and start with `<!-- AUTO-GENERATED — DO NOT EDIT -->`.
4. **Run Layer 2 orientation drafting**: Invoke `new::project-scout` with `Profile: full` and an external scratch directory `OutputPath` outside the target repository.
5. **Review and merge authored entry hubs**: Inspect the scratch drafts produced by `new::project-scout`, remove any unverified guesses or duplicate raw tables, and write the approved plain CommonMark / GitHub-Flavored Markdown files into `res/docs/`:
   - `res/docs/README.md` (`<= 80` lines, `<= 8 KB`, target `6 KB`)
   - `res/docs/00-runbook.md` (and optional `res/docs/runbook/<env-or-service>.md`)
   - `res/docs/01-capability-map.md` (and optional `res/docs/capabilities/<domain>.md`)
   - `res/docs/02-architecture.md` (and optional `res/docs/architecture/<subsystem>.md`)
   - `res/docs/03-conventions.md`
   - `res/docs/04-decisions.md` (and optional `res/docs/decisions/<topic>.md`)
   Keep raw tables strictly inside `res/docs/_generated/` (Single-Home Rule) and reference code using `path` plus `symbol` anchors instead of volatile line numbers.
6. **Verify links and readiness**: Run both checks before committing:
   ```bash
   python3 <scout-prescan-path> check --repo "<target-root>"
   python3 <scout-prescan-path> doctor --repo "<target-root>"
   ```
   Fix any broken relative links reported by `check` before committing the initial `res/docs/` tree.
