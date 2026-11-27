# Repository Instructions for AI Agents

This repository (`agent-razor`) curates empirically verified, high-leverage short instructions (Minimum Principles) for AI Agents, together with their isolated blind-test archives.

## 1. Where to Read Active Rules
- **Chinese (Empirically Verified)**: Read [`RULES.md`](./RULES.md) for the exact copy-pasteable rules, or [`principles/`](./principles/) for per-principle rationale and 3-second checks.
- **English (Untested Reference)**: Read [`RULES.en.md`](./RULES.en.md). Always note to users that the English wording has **not** yet been blind-tested.
- **Do NOT treat `cases/` candidates as active rules**: Files under `cases/` contain historical, rejected, or intermediate variants (`Control`, `V1`–`V5`, etc.) kept strictly as experimental evidence.

## 2. Context Hygiene
- **Do not recursively read `cases/*/results*/`** unless the user explicitly asks to audit raw blind-test outputs or verify scoring. That directory holds dozens of raw transcripts and office artifacts (`.docx`, `.xlsx`, `.extracted.txt`) that will quickly bloat context.
- For an overview of methods and meta-principles, read [`README.md`](./README.md) (Chinese) or [`README.en.md`](./README.en.md) (English).

## 3. Contribution & Commit Discipline
- **Never edit `RULES.md` without blind-test evidence**: Any wording change to a verified principle must be backed by an isolated blind-test round under `cases/`.
- **Keep rule changes separate from evidence archives in commits**:
  - `principle(#0N): ...` — Finalized or revised principles (`RULES.md`, `RULES.en.md`, `principles/`, `README*.md`)
  - `case(0N): ...` — Blind-test suites, raw results, and analysis reports under `cases/`
  - `docs: ...` / `chore: ...` — Documentation, navigation, or repository housekeeping
- **Never commit local handoff files** (`handoff.md` is ignored via `.gitignore`).
