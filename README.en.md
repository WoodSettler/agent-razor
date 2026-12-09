# agent-razor

[中文](./README.md) | **English**

Empirically distilled **high-leverage, observable, non-over-intervening** short instructions (Minimum Principles) for AI Agents.

Core methodology: **Real agent failure case → Ultra-short candidate rules → Isolated blind tests (positive, cross-domain generalization, hard counterexamples, gray zones) → Word-level ablation & compression → Publish only empirically verified finals.**

> **Important Notice on English Rules**: All 65 isolated blind-test runs so far were conducted on the **Chinese originals** in [`RULES.md`](./RULES.md). The English translations in [`RULES.en.md`](./RULES.en.md) and below are **reference translations that have NOT yet been blind-tested**. Because priming thresholds and trigger words differ across languages, treat the English wording as experimental until English blind tests are run.

---

## Quick Start (30 Seconds)

- **Copy-paste rules directly**: Open [`RULES.md`](./RULES.md) (empirically verified Chinese) or [`RULES.en.md`](./RULES.en.md) (untested English reference).
- **Let your Agent install it**: Tell your agent to read `RULES.md` (or `RULES.en.md`) from this repo and append the rules to your global instructions file.

### Global Rule Paths Across Agent Platforms

| Platform | Typical User-Level Rules Path | How to Apply |
| --- | --- | --- |
| Claude Code | `~/.claude/CLAUDE.md` | Append bullets from `RULES.md` / `RULES.en.md` |
| Codex CLI | `~/.codex/AGENTS.md` | Append bullets from `RULES.md` / `RULES.en.md` |
| Antigravity (AGY) | `~/.gemini/config/GEMINI.md` | Append bullets from `RULES.md` / `RULES.en.md` |
| DeepSeek / DSH | `~/.dsh/AGENTS.md` | Append bullets from `RULES.md` / `RULES.en.md` |
| Cursor / Windsurf / Others | User Rules / Global Rules settings | Paste bullets directly |

> Tip: If you use multiple platforms, share a single rules file via hardlinks/symlinks to avoid drift. This repo keeps one canonical rule source and uses root [`AGENTS.md`](./AGENTS.md) + [`CLAUDE.md`](./CLAUDE.md) to prevent visiting agents from misreading rejected candidates in `cases/`.

---

## 1. Principles Overview

| ID | Principle | English Reference *(Untested)* | Empirical Basis (Chinese Originals) | Details (CN) |
| --- | --- | --- | --- | --- |
| `#01` | Skeleton vs. Config Separation | `For reusable workflows or rules, separate mechanism from config: put given values in config, leave unspecified items as placeholders without inventing defaults; for one-off tasks, answer directly.` | 2 rounds · 28 isolated blind tests (49 CN chars) | [Card](./principles/01_skeleton_and_config.md) · [R1](./cases/01_skeleton_and_config/analysis_round1.md) · [R2](./cases/01_skeleton_and_config/analysis_round2.md) |
| `#02` | Delivery Signal & Expression Focus | `For audit/verification tasks, deliver directly with per-item sources; for decision/presentation writing, address only the reader and lead with conclusions: move process counts, TODOs, and provenance to an appendix; keep focal items strictly supporting the judgment, never place different levels or dimensions side by side, and make causality and priority explicit.` | 4 rounds · 37 isolated blind tests (72 CN chars) | [Card](./principles/02_signal_and_focus.md) · [R1](./cases/02_signal_and_focus/analysis_round1.md) · [R2](./cases/02_signal_and_focus/analysis_round2.md) · [R3](./cases/02_signal_and_focus/analysis_round3.md) · [R4](./cases/02_signal_and_focus/analysis_round4.md) |

### Empirically Rejected Candidates (Razor Log · Excluded from `RULES.md`)

| Case | Candidate Theme | Empirical Basis | Verdict & Rationale | Details (CN) |
| --- | --- | --- | --- | --- |
| `Case 03` | Action Under Incomplete Information ("allow staging imperfection / act before 100% clarity") | 2 rounds · 32 isolated blind tests | **Rejected**: On top of `#01 + #02`, `Control` already scored 16✅ 0⚠️ 0❌ (0/4 pauses) on natural, non-leading everyday tasks. Adding the rule yielded zero net gain while its safety-valve phrasing increased confirmation/approval stalls to 25%–100%. | [R1](./cases/03_action_under_uncertainty/analysis_round1.md) · [R2 Verdict](./cases/03_action_under_uncertainty/analysis_round2.md) |
| `Case 04` | Learning to Converge & Innate vs. Acquired Gap (`V2-Decouple`, 58 CN chars) | 3 stages · 77 sessions (83 turns) across Claude & DeepSeek | **Conditionally useful, excluded from global `RULES.md`**: Disproved "converging = good model" (shortest 45-line output failed automated timeout tests). Identified the only non-suppressing locus (`V2-Decouple`: protect full internal reasoning, restrain external delivery), cutting script litter and over-engineered threading on both `Claude Opus 5.5` and `DeepSeek V4.1 Flash`. However, Stage 3 exposed cross-rule attention dilution (violating `#01` placeholders) and pressure-induced shortcut bugs (holding a DB lock across SMTP), so it belongs as an opt-in recipe for verbose/heavy models rather than a permanent global rule. | [S1](./cases/04_convergence/stage1_analysis.md) · [S2](./cases/04_convergence/stage2_analysis.md) · [S3 Verdict](./cases/04_convergence/stage3_analysis.md) |

---

## 2. Cross-Case Meta-Principles

Derived from controlled blind-test ablations rather than prior assumptions:

1. **Observable artifact structure > Process hooks (`Plan` / pre-draft framing)**  
   Whenever compliance can be inspected directly on the output structure (e.g., separate config section, appendix, explicit causal hierarchy), do **not** add mandatory `Plan` or pre-writing hooks. Both Case 01 (28 runs) and Case 02 (16 runs) independently proved that process hooks leak into deliverables, drain attention, and increase false positives in gray zones.
2. **Every strong constraint needs an ultra-short escape hatch**  
   Unbounded constraints trigger over-engineering on counterexamples (turning a 10-line script into a 66-line rule engine in Case 01; stripping citations from a legal audit table in Case 02). A short exemption clause cleanly anchors scope.
3. **Front-loaded short-circuit exemptions > Trailing exemptions (~75-char priming ceiling)**  
   In Case 02, when the main expressive rule exceeded ~65 Chinese characters (total ≥ 76) with the exemption at the end, models were already primed before reaching the escape hatch and over-intervened 3/3 times on legal audit counterexamples. Moving the exemption to the very first clause and trimming to 72 characters eliminated counterexample failures without hurting gray zones.
4. **Pair every "do not invent / move out" rule with a lawful container**  
   Saying only "do not fill in" causes models to drop user-provided values too; saying only "move out" without naming a container causes models to delete source filenames or paste error banners on executive covers. Always name the container (e.g., `config`, `appendix`).
5. **High-level abstractions fail against "professional-looking noise" — add the minimal counter-term**  
   "Conclusion-driven" easily strips crude effort metrics (meetings held, bugs fixed), but fails 3/3 against authoritative-sounding process counts (312 surveys, 47 nodes, 4 domains / 12 metrics). Tightening "process" to **"process counts"** (`过程统计`) suppressed it 2/2.
6. **Less is more: watch for unintended semantic priming from extra modifiers**  
   Redundant modifiers invite hallucination or over-correction (e.g., adding "and tools" in Case 01 primed the model to invent `Feishu Mail`; adding "without omitting key evidence" in Case 02 pushed survey counts onto slide 1 and fabricated legal articles on a counterexample).
7. **System-level orthogonality & marginal net-gain test (cut when redundant)**  
   A candidate rule must deliver positive net gain *on top of already-active principles*; otherwise cut it. Case 03 (32 runs) proved that an intuitively compelling rule ("allow imperfect staging / act before full information") was already covered orthogonally by `#01` (leave placeholders instead of inventing defaults) + `#02` (lead with conclusions and move TODOs to an appendix). Stacking a dual-pole rule ("push reversible + confirm irreversible") added zero quality gain while amplifying tool confirmation/approval stalls from 0% to 25%–100%.
8. **Separate binary structural invariants from continuous judgment thresholds (the ceiling of acquired convergence)**  
   Case 04 (3 stages · 83 turns across Claude & DeepSeek) showed that restraint/whitespace is a continuous byproduct of judgment, not a binary structural contract. When correcting heavy or defensive-exhaustive models, never clamp exploration or edge cases (even `Claude Opus 5.5` suffered automated test regressions under `V1-Clamp`); use **think-vs-deliver decoupling** (`V2-Decouple`) instead. Yet even the best acquired formula still lags innate convergence in four ways—first-order insight, pressure-induced shortcut anti-patterns, cross-rule attention dilution against `#01`, and silent pruning—making it an opt-in prescription for verbose models rather than a universal global rule.

---

## 3. Commit Convention & Repository Layout

Commits separate active rule updates from blind-test archives so humans and agents can tell at a glance whether rules changed:
- `principle(#0N): ...` — Finalized or revised principles (`RULES.md`, `RULES.en.md`, `principles/`, `README*.md`)
- `case(0N): ...` — Blind-test suites, raw outputs, and analysis under `cases/`
- `docs: ...` / `chore: ...` — Documentation, agent navigation, and housekeeping

```text
agent-razor/
├── README.md                          # Chinese index, Quick Start & meta-principles
├── README.en.md                       # English overview (this file)
├── RULES.md                           # Single-source rules (verified Chinese, copy-paste ready)
├── RULES.en.md                        # English reference rules (untested)
├── AGENTS.md                          # Multi-platform agent navigation & context hygiene
├── CLAUDE.md                          # Claude Code pointer -> AGENTS.md
├── principles/                        # Verified principle cards & 3-second checks (CN)
│   ├── 01_skeleton_and_config.md
│   └── 02_signal_and_focus.md
└── cases/                             # Blind-test suites, raw outputs & analyses (174 sessions / 180 turns)
    ├── 01_skeleton_and_config/        # Case 01: 2 rounds · 28 runs (verified -> #01)
    ├── 02_signal_and_focus/           # Case 02: 4 rounds · 37 runs (verified -> #02)
    ├── 03_action_under_uncertainty/   # Case 03: 2 rounds · 32 runs (rejected by evidence)
    └── 04_convergence/                # Case 04: 3 stages · 77 sessions / 83 turns (opt-in recipe, excluded from global rules)
```
