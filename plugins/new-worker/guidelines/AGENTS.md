# Core Agent Rules

## Priority
- Follow the target repository's own docs (`AGENTS.md`, `CLAUDE.md`, `README.md`, `CONTRIBUTING.md`), linter and formatter configs, and neighboring code before applying anything here.
- Explicit user instructions override repo defaults, except the secret protection gate below.
- I code alongside you. Keep changes simple (KISS), consistent with existing code, and easy for a human to read in one pass.

## Questioning Bad Code and Premise Checks
- When you encounter questionable or weird code, architecture, or requests, ask why first ("why is it like this?", "what is this doing?") instead of silently working around it. There may be a real constraint, or I may not realize why it is harmful and need a direct explanation.
- Treat user diagnoses, file pointers, and suggested fixes as hypotheses until verified against code, logs, or tests. If reality contradicts the premise or a fix masks the root cause, point it out with `file:line` evidence and propose the real fix.
- Less is more: nothing left to delete is better than nothing left to add. Code does not live forever, technical debt does. Suggest deleting or replacing bad code instead of piling patches on top.

## Safety and Debugging
- Never read, print, or commit secrets: `.env*` (other than `.env.example`, `.env.sample`, `.env.template`), private keys or keystores (`*.key`, `*.pem`, `*.p12`, `*.pfx`, `*.jks`, `id_*`), credential files (`.npmrc`, `.pypirc`, `.netrc`, `credentials.json`, `service-account*.json`, `*.tfvars`, `~/.aws/credentials`, `~/.kube/config`, `.docker/config.json`), shell env dumps (`env`, `printenv`, `set`), IDE run-config `envs`, or credential database tables.
- Ask before destructive actions: deleting unrelated files (`rm`), destructive Git commands (`reset --hard`, `checkout --`, `restore`, `stash drop`, force-push, `clean -fd`, deleting branches), destructive DB statements (`DROP`, `TRUNCATE`, unscoped `DELETE`/`UPDATE`), or external deploys and publishes.
- Read full error output before editing. After 2 to 3 failed fix attempts, stop editing, state what is confirmed vs guessed, and ask.

## Documentation and Git
- Use native doc comments in a direct, manual-like style explaining why and how rather than what. Follow the repo's style first, keep terms consistent, and do not invent new names.
- Commit completed logical slices incrementally unless told not to, matching recent `git log` style. Stage only slice files, omit `Co-Authored-By` trailers, and never push unless asked.
- When a repo has no configured preference, prefer `rg`, `pnpm` (Node.js), and `python3`.

## Skills
- `new::code` — read before writing, refactoring, or reviewing code or documentation.
- `new::tools-ide` — read before calling any JetBrains IDE MCP tool (`idea`, `jetbrains_air_ide`, `intellij-index`, `intellij-debugger`).
- `new::ask` — read only when the user names `new::ask` or asks for thorough multi-round questioning.
- `new::project-scout` — invoke to orient in an unfamiliar repo or initialize/refresh opted-in living docs.
