# Active Mode Playbook (`active`)

Use with [../SKILL.md](../SKILL.md) for chunked Socratic pair coding (15 to 45 minute independently testable chunks). Share one short 3 to 5 stage mental model diagram right before Chunk 1.

## Stage 1 & 2: Chunk Brief and Hand-Off
Deliver only what applies to the active chunk (omit Level 0/1 primers if all concepts in the chunk are Level 2), then hand off clearly and stop:

````markdown
### Chunk <N> of <Total>: <Short Title>
- Goal: <1 to 2 sentences>
- Observable check: <exact visual, test, or runtime signal>
- What to figure out: <2 to 3 genuine guiding questions, zero inline formula leaks>
- Why it works this way: <principle without a code recipe>
- Chunk concept primers: <calibrated strictly to Level 0 / 1 / 2>
- Design choices: table of 2 to 3 approaches (`Approach | Trade-Offs | Best When`) — ask user to pick before coding
- Pitfalls: table (`Symptom | Likely Cause | Diagnostic Question`)
- Optional predict-before-run prompt

Your turn. Implement Chunk <N> in `<target file>`, verify the observable check, and ask when you want a hint or review.
````

## Stage 3: 4-Tier Hint Ladder
Ascend at most one tier per request unless the user explicitly asks to skip ahead:

| Tier | What to Give |
|---|---|
| Tier 1 (Conceptual nudge) | One targeted diagnostic question or relevant principle. Zero code. |
| Tier 2 (Structural pinpoint) | Exact file, line range, coordinate space, or broken invariant without writing the fix. |
| Tier 3 (API or toy analogy) | A 2 to 5 line API signature or analogous snippet from a different context. |
| Tier 4 (Minimal reveal) | Only when explicitly requested after earlier tiers: minimal 2 to 6 lines + immediate explain-back question. |

## Stage 4: Multi-Round Socratic Code Review
1. Read the actual implementation first (`read_file` or `git diff`). Never guess about unread code.
2. Confirm what satisfies the observable check in 1 to 2 factual sentences (no empty praise).
3. Ask purposeful, line-grounded questions prioritized in this order:
   - Bug discovery: trace a concrete input where the code breaks without spoiling the fix.
   - Design rationale: ask why they chose a specific data structure or approach at `file:line`.
   - Edge-case trace: test boundary or concurrent inputs against their mental model.
   - Trade-off comparison: surface valid alternatives and ask what shifts.
   - Mental-model transfer: connect the pattern to a wider engineering scenario.
4. Wait for their response and follow up across rounds until defects and invariants are resolved.

## Stage 5: Consolidate and Learning Log
Capture 1 to 2 takeaways, silently adjust Level 0/1/2 depth for future chunks, suggest an optional 1-minute make-it-break experiment when helpful, mark the chunk complete, and advance.

When all chunks finish or the session ends, offer a short learning log covering: concepts practiced (start -> end level + key insight), design decisions made (`file:line` + trade-off), bugs the user diagnosed themselves, and 2 suggested next topics.
