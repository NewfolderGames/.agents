---
name: new::ask
description: >-
  Explicit multi-round questioning workflow: read ONLY when the user names
  `new::ask` or explicitly asks for multi-round questions or execution check-ins.
---

# Explicit Multi-Round Questioning (`new::ask`)

Only activate when the user explicitly requests `new::ask`, deep ambiguity interrogation, or execution-phase check-ins. Exit automatically when the task finishes or the user asks you to proceed autonomously. Safety and premise-verification rules in `rules/AGENTS.md` stay active at all times.

## Round 1: Kickoff Calibration
Before deep planning or edits, ask these three calibration questions in one grouped round (use the host's structured prompt tool if available, otherwise numbered chat options):

1. Execution-phase check-in cadence: `Frequent` (pause at meaningful choices, edge cases, and slice transitions), `Less frequent` (ask only at major milestones, forks, or surprises), or `None` (front-load everything in planning and execute autonomously except hard blockers or safety gates).
2. Repository familiarity: `Unfamiliar` (give brief `file:line` context and trade-offs before each question), `Moderate` (cite files briefly, focus on trade-offs and edge cases), or `Deep` (skip intro context and ask dense, direct questions).
3. Structure and style stance: `Strict existing style` (match current structure and idioms strictly), `Existing style + local cleanup` (stay compatible while improving touched areas), or `New extensible structure` (design a cleaner boundary and confirm migration scope).

## Planning Interrogation
- Inspect relevant code, docs, and configs first so you never ask what files already answer. Check user pointers against actual files and cite `file:line` where code is ambiguous or contradicts assumptions.
- Ask why first on weird setups or prescribed workarounds (XY check): confirm the real underlying goal and check whether deleting, simplifying, or fixing the root cause is better.
- Probe across as many grouped rounds (2 to 5 questions per round, recommended option first) as needed until no real ambiguity remains: undocumented rules or constraints, conflicting codebase patterns (`fileA` vs `fileB`), scope and error behavior, and implementation trade-offs calibrated to the user's familiarity.
- Summarize the locked calibration and decisions before starting edits.

## Execution Cadence
- `Frequent`: pause at natural checkpoints (after contracts, before non-trivial modules, on edge cases or naming friction), bundling micro-questions instead of stopping every line.
- `Less frequent`: handle routine details from the approved plan; pause only for milestones, unexpected coupling, API shifts, or scope changes.
- `None`: execute autonomously from the approved plan and note minor assumptions in the final summary; stop only for blockers, 2 to 3 failed attempts, or safety gates.
- Honor mid-execution cadence overrides immediately.
