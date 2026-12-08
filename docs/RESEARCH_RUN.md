# RESEARCH_RUN — one command, the whole pipeline

**Version:** 0.2 (Phases 0–4 implemented)
**Status:** Living
**Last Updated:** 2026-12-08

> A **Research Run** is one complete, recorded execution of the KRA pipeline over a set of
> clinical areas. It turns KRA from a set of well-designed components into a system that
> works end to end with a single order (`kra run research`). This document defines what a
> run is, what it produces, what states it can be in, what happens when a stage fails, and
> how to resume one — designed before the automation is fixed in code.

---

## What a Research Run is

A run takes a set of **areas** (e.g. PRP, MSC, …), and for each one drives the pipeline:

```
Literature Discovery (Phase 0) → Review (Package) → Quality Gates → Knowledge Consolidation
                                                    → Executive Report        (Phase 2)
                                                    → Personal Insights       (Phase 3)
                                                    → Obsidian Sync           (Phase 4)
```

It is **deterministic and idempotent**: a run over evidence that has not changed produces no
new Knowledge Deltas (a no-op), so re-running is always safe and comparable. Every run is
**recorded**, so a year from now you can re-run the same set and compare results.

Phases are automated one at a time (do not do it all at once):

- **Phase 0 (implemented, needs network):** Literature Discovery — PubMed + ClinicalTrials.gov
  → Discovery Batch (`sources/discovery/YYYY-MM/`), the Spanish digest
  (`reports/YYYY-MM-descubrimientos.md`) and review packages for every unreviewed Candidate
  Paper (`runs/manual/packages/discovery/YYYY-MM/`, gitignored). Recorded in
  `manifest.discovery`. A failure (no network) is logged and **never** stops the run; skip it
  with `--no-discover`. The engine (e.g. Claude Code) then writes
  `runs/manual/reviews/PMID-<pmid>.json` and Spanish Translations; the next run consolidates
  them.
- **Before Phase 1:** the Approvals ticked in Obsidian (`Aprobaciones.md`) are read back;
  only approved Proposed Changes are consolidated. **After Phase 1:** `recalibrate` applies
  Confidence Model revisions and withdraws evidence a human rejected (Recalibration Deltas).
- **Phase 1 (implemented):** Review → Quality Gates → Knowledge Consolidation, persisting the
  Living Topic (`knowledge/en/`), the Knowledge Ledger and the Spanish Obsidian view.
  Evidence comes from the curated Gold Standard and from **reviewed Candidate Papers** of any
  Discovery Batch whose review assigns them to the area (`areas`; `[]` = off-topic).
- **Phase 2 (implemented):** the monthly Executive Report (a view over the Ledger for the
  period, plus recruiting trials from the month's Discovery Batch).
- **Phase 3 (implemented):** Personal Insights ("what changed this month that is relevant to
  my case?") — never modifying the evidence (Golden Rule 3).
- **Phase 4 (implemented):** Obsidian sync (topic views, report, insight, discovery digest).

---

## Artifacts a run produces

```
runs/YYYY-MM/RUN-NNNN/
    manifest.json     <- run identity, phase, stages and their status
    metrics.json      <- summary metrics (topics updated, deltas, ledger ids)
    logs/             <- per-stage logs (human-readable trace)
    outputs/          <- per-area result summaries
```

Consolidated knowledge itself is written to the canonical store (`knowledge/en/`,
`knowledge/ledger.jsonl`, `obsidian/`), not inside the run folder — the run folder records
*that a run happened and what it did*, not the knowledge (which is the product).

### `manifest.json` (shape)

```json
{
  "run_id": "RUN-0001",
  "month": "2026-07",
  "phase": 1,
  "status": "completed",
  "started": "2026-07-11T20:40:00",
  "finished": "2026-07-11T20:40:03",
  "areas": ["PRP", "Mesenchymal Stem Cells"],
  "stages": [
    {"area": "PRP", "status": "completed", "deltas": 4, "version": 5},
    {"area": "Mesenchymal Stem Cells", "status": "completed", "deltas": 2, "version": 3}
  ]
}
```

---

## States

A run and each of its stages move through:

```
pending → running → completed
                 ↘ failed
```

- **pending** — declared but not started.
- **running** — in progress; the manifest is written with this status first, so a crash is
  detectable.
- **completed** — all stages finished successfully.
- **failed** — a stage raised; the run stops, the error is written to `logs/`, and every
  already-completed stage is preserved in the manifest.

---

## What happens if a stage fails

- The failing stage is marked `failed` with its error recorded in `logs/`.
- Stages already `completed` are left intact (their knowledge is already persisted).
- The run's overall `status` becomes `failed`. No partial or invented output is produced for
  the failing stage (Golden Rule: never fabricate).

## How to resume a run

`kra run research --resume RUN-NNNN` reloads the run's manifest and re-drives only the stages
that are not yet `completed`. Because consolidation is **idempotent**, re-driving a stage that
had partially run is safe: already-incorporated evidence is skipped and produces no duplicate
Delta or version bump. A fresh `kra run research` (no `--resume`) always starts a new run.

---

## Relationship to the rest of the system

- Uses the pure **Knowledge Consolidation Engine** (`src/core/consolidation/`) via the
  `consolidate_topic_knowledge` use case — the run is orchestration, not new domain logic.
- `metrics.json` is the natural place to later attach **benchmark** KPIs (GRSS/CDR/UCR) so a
  run also records how good its reviews were.
- Fits the workflow **framework** (`src/framework/`) — each phase is a step with a state and a
  timing, emitting events for logs and metrics.

## Open design questions (for human curation)

- ~~Should Paper Discovery pull from a real source?~~ Decided 2026-12: yes — PubMed and
  ClinicalTrials.gov (Phase 0); the Gold Standard stays as the benchmark and seed evidence.
- Candidate Paper reviews are not benchmarked (no gold exists for them). Should a sample be
  human-checked each month before consolidation?
- Per-month vs global run numbering (currently per-month `RUN-NNNN`).
- Should a run write its own immutable copy of the Deltas it produced into `outputs/`, in
  addition to the shared Ledger?
