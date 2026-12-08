# ADR-0002 — Quality-weighted confidence and Recalibration

**Status:** Accepted
**Date:** 2026-12-08
**Supersedes:** the fixed-step mechanics of `docs/knowledge/CONFIDENCE_MODEL.md` v0.1

---

## Context

Until December 2026 every Knowledge Delta moved a Topic's confidence by a fixed step
(New +0.10, Reinforcement +0.08, Contradiction −0.12), whatever the study behind it. Once
real literature started flowing in (Literature Discovery), that was visibly wrong: a
two-arm RCT whose pain difference was below the minimal clinically important difference
moved confidence exactly as much as a meta-analysis of RCTs. The design already listed
methodological quality and controversy as factors (CONFIDENCE_MODEL, "The factors") and a
moderate-band cap for contested topics — neither was implemented.

## Decision

1. **Quality weight.** Each step is multiplied by the evidence's quality weight in (0, 1]:
   Evidence Level 5 → 1.0, 4 → 0.75, 3 → 0.5, 2 → 0.3, 1 → 0.15; without a level, the
   Evidence Classification (Consensus 0.5, Exploratory/Unclassified 0.25).
2. **Modifiers** read from the reviewer's recorded limitations: pilot/feasibility ×0.6,
   effect below the MCID ×0.7, no placebo / not blinded ×0.85. Deterministic keyword rules,
   so the same review always weighs the same.
3. **Contested ceiling.** While a Topic has an unresolved Controversy its confidence is
   capped at 0.75.
4. Kept from v0.1: Contradiction outweighs Reinforcement at equal quality, diminishing
   returns (√papers), clamp to [0, 1], the weight is recorded on each EvolutionEvent and
   explained in the Delta's `why`.
5. **Recalibration.** A model revision must not rewrite history. `kra recalibrate` replays
   each Topic's Knowledge Deltas with the current model (dry run by default) and records the
   difference as a new Knowledge Delta with Impact `Recalibration`, no evidence, a new Topic
   Version and an Evidence Snapshot of the previous one.

## Consequences

- Confidence now reflects study quality; weak studies still count, just less.
- Data quality matters: an inconsistent Evidence Level now changes confidence. Applying this
  model surfaced two curated RCTs graded level 2 (Case Series) — corrected to 4.
- The keyword modifiers depend on reviewers recording limitations; the review package asks
  for them. A structured field can replace keywords later if the benchmark shows a need.
- Impact Classification gains a fifth value, `Recalibration`, which is explicitly *not*
  evidence: the Personal Insight Engine and reports treat it as neutral.
