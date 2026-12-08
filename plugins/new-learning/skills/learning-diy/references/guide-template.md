# Guide Mode Template (`guide`)

Use with [../SKILL.md](../SKILL.md) when drafting a self-paced DIY guide. Match the user's language (formal declarative `~한다/~이다` in Korean).

## Layout Rules
- If 0 to 2 concepts are `Level 0`, place Concept Primers upfront before the roadmap. If 3 or more are `Level 0`, embed primers just-in-time inside each milestone or move them to Appendix A and link them from each milestone so Milestone 1 appears early.
- Commit all roadmap milestones to one primary architectural path and put alternatives once in the milestone's trade-off table.
- Never write primers for `Level 2` concepts.
- Never hide task solutions inside hints, 1-to-1 pseudocode, inline formulas, or parenthetical answers. Use generic math variables in Level 0 traces when the user must map them to engine APIs.
- Verify external URLs with web search before linking; otherwise cite canonical book chapters, official doc page headings, and exact search keywords.

## Skeleton

````markdown
# DIY Guide: <Task Title>

- Target goal: <1 to 2 concrete observable sentences>
- Environment: <language, engine, or runtime>
- Primary path: <chosen architecture path>

## Calibrated Learning Profile
| Concept | Level | Depth Applied | Used In |
|---|---|---|---|
| `<Concept A>` | `Level 0` | Full primer (toy example, why, derivation, resources) | Milestone 1 |
| `<Concept B>` | `Level 1` | Application bridge (why here, inputs, invariants) | Milestone 2 |
| `<Concept C>` | `Level 2` | Goal and edge cases only | Milestone 3 |

## Big-Picture Mental Model
<1 short paragraph + 3 to 5 stage Mermaid/ASCII pipeline, zero code spoilers.>

## Concept Primers (Level 0 and Level 1 Only)
<!-- Move inline or to Appendix A if 3+ concepts are Level 0. -->

### <Level 0 Concept> (`Level 0`)
- Why needed and why it must work this way (what breaks naively).
- Isolated toy snippet + brief walkthrough of each part.
- Scaling/derivation rule (if toy is smaller than target) + optional 1-minute hand trace on 2 to 3 boundary values.
- Verified learning resources or exact doc/book titles.

### <Level 1 Concept> (`Level 1`)
- Why this task needs it, inputs/outputs, units/coordinate spaces, and invariants.

## Phased Implementation Roadmap

### Milestone 1: <Title>
- Objective and exact observable verification checkpoint.
- Optional predict-before-run prompt.
- What to figure out (genuine guiding questions with zero parenthetical answers) and why the mechanism works.
- Design choices table (`Approach | Trade-Offs | Best When`, 2 to 3 options).
- Common pitfalls table (`Symptom | Likely Cause | Diagnostic Question`).
- Optional 1-minute make-it-break experiment + 2 self-check questions with a collapsed `<details>` conceptual check (no code/formulas).

## Good to Know & Further Learning
- Key engineering nuances, precision/portability traps, 2 stretch challenges, and next topics with verified refs.
````
