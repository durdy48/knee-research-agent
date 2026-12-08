# ROADMAP — Knee Research Agent (KRA)

**Version:** 1.2.0
**Status:** Living
**Last Updated:** 2026-12-08

> How the project advances, sprint by sprint. The guiding rule of this phase: **the
> benchmark drives the evolution of the corpus, not the other way around.** We grow the
> Gold Standard only when the metrics reveal a gap.

---

## Guiding principle for the current phase

Until now the goal was an impeccable architecture. From here on, the goal is to
demonstrate that the architecture produces **reliable, traceable and useful knowledge**.
The open question that matters now is:

> *Can an LLM produce reviews that approach the Gold Standard?*

Until that is answered, expanding the corpus has decreasing returns. So we measure first,
then let the data decide what to build and which papers to add.

---

## Done (foundation)

- **Design & doctrine** — `PROBLEM_STATEMENT`, `SPECIFICATION`, `DOMAIN_MODEL`,
  `ARCHITECTURE`, `GLOSSARY`, and `ADR-0001` (ten golden principles). `CLAUDE.md` agent
  manual and `DEFINITION_OF_DONE`.
- **Roles & templates** — 10 agent role specs and 3 workflow coordinations; Living Topic,
  Executive Report, Paper Review (data contract) and Insight templates.
- **Domain core (Pydantic)** — models, ports, in-memory repositories, domain events, the
  knowledge-evolution engine (confidence moves, history preserved).
- **Workflow framework** — domain-agnostic steps/runner/events/metrics + Definition of
  Done, with the `paper_ingestion` vertical slice.
- **Benchmark + Gold Standard v1.0** — 3-part dataset (Gold Papers / Reviews / Topics),
  14 curated entries across all 7 clinical areas, controversy modelled on purpose
  (PRP/MSC/cartilage/early-OA). Runner + metrics + `kra benchmark`.

---

## Sprint 5A — First real measurement *(in progress)*

The single controlled integration point:

```
Paper -> ClaudeAIReviewer -> PaperReview -> Quality Gates -> Benchmark -> vs Gold Review
```

- [x] **AIProvider layer** — `stub` / `fake` / `claude` providers behind the `AIReviewer`
  port, so models are comparable without touching the rest of the system.
- [x] **ClaudeAIReviewer** — real adapter with a strict extraction prompt (never invent,
  every claim grounded, preserve controversy). Fails clearly without an API key.
- [x] **Quality Gates** — enforce traceability, study type and evidence level before a
  review counts.
- [x] **KPIs** — GRSS (headline), CDR (controversy detection) and UCR (unsupported
  claims), reported separately. Wired into `kra benchmark`.
- [x] **Green with stub/fake** — full harness tested without a key.
- [x] **Abstract enrichment** — the reviewer reads real source text when available:
  `Paper.abstract` + `LocalAbstractSource` (drop real abstracts in `sources/abstracts/`).
  Never fabricated; missing abstracts fall back to metadata with a caution flag.
- [x] **ManualAIProvider (no API key)** — human-in-the-loop / Claude Code as engine.
  `kra review-package` emits `prompt.md` + `schema.json` + `metadata.json` per paper; the
  engine fills `runs/manual/reviews/<gold_id>.json` (or a combined `reviews.json`); KRA
  ingests, gates and scores it. Same JSON contract as the API adapter, so `claude` can
  replace `manual` later with no other change.
- [x] **First real measurement (manual)** — `kra benchmark --model manual` over the 14
  curated papers. *Caveat: this first run is optimistic — the same intelligence curated
  the Gold Standard and produced the reviews, so it calibrates the loop rather than blindly
  testing a model. A blind eval needs a separate reviewer or held-out gold.*
- [x] **Evidence Classification fix** — separate Evidence Level (1–5) from Evidence
  Classification (stars / Consensus / Exploratory); Quality Gates now accept guidelines,
  consensus and scoping reviews. Gate pass-rate 78.6% → 100%.
- [x] **GRSS decomposed** — per-component sub-scores (claims, grounding, controversies,
  metadata, evidence, limitations, clinical relevance) to show *where* a reviewer fails.
- [x] **Baseline frozen** — `docs/BASELINE_v0.1.md` records dataset/gold/prompt/workflow/
  provider/metrics + the caveat (tag `baseline-v0.1` on the user's machine).
- [ ] **Blind Review experiment** — 3 papers outside the Gold Standard, reviewed by a
  reviewer that has not seen the gold; compare vs a manual review. First unbiased signal.
- [ ] **Blind / API run** — plug an Anthropic key (`kra benchmark --model claude`) or a
  local model (Ollama) to measure a reviewer that did not see the gold.
- [ ] **Iterative prompt tuning** — adjust the reviewer prompt against the metrics.

**Checkpoint:** once the first real benchmark runs (even with 10–15 papers), **freeze
development and analyse the results** before building more. Let the metrics point the way.

---

## Sprint 5B — Knowledge production (design first)

Design the "intellectual heart" before writing its code — same rigour as `SPECIFICATION.md`.

- [x] **Design docs** in `docs/knowledge/`: `KNOWLEDGE_CONSOLIDATION.md` (the rulebook),
  `CONFIDENCE_MODEL.md`, `CONTROVERSY_MODEL.md`, `KNOWLEDGE_DELTAS.md` (+ the Knowledge
  Ledger concept). Glossary updated with the new terms.
- [x] **Knowledge Consolidation Engine** (`src/core/consolidation/`): six deterministic
  components (Evidence Merger, Consensus Builder, Controversy Manager, Confidence
  Calculator, Delta Generator, Event Log) + orchestrating engine. New domain models:
  `Controversy`, `KnowledgeDelta`, Topic `version`. Behaviour tests + a generic run over
  TOPIC-PRP and TOPIC-MSC (same engine, different topics).
- [x] **Engine review passed** — determinism, idempotency (reprocessing a paper is a
  no-op; a new version only appears on real change), explainability (each Delta names the
  CONFIDENCE_MODEL rule + triggering evidence + before/after) and Living-Topic integrity
  (never duplicated, never overwritten without history, always emits a Delta). End-to-end
  test added: Paper → Review → Quality Gates → Consolidation → Delta → Topic.
- [x] **Persistence (review passed), in order:**
  1. `kra consolidate-topic <area>` command.
  2. Living Topic persisted to `knowledge/en/topics/<id>/` (canonical: `current.json` +
     `current.md`, with `history/` Evidence Snapshots).
  3. Append-only **Knowledge Ledger** at `knowledge/ledger.jsonl` (ids `KD-YYYY-NNNNN`,
     each entry naming the rule, evidence and confidence move).
  4. Spanish `obsidian/<id>.md` view (rendered from the canonical topic — not the source).
  Verified end to end: TOPIC-PRP (v5, 4 deltas, controversy preserved) and TOPIC-MSC (v3),
  idempotent on re-run.

## Sprint 6 — ResearchRun (one command, the whole pipeline)

Design first (`docs/RESEARCH_RUN.md`), then automate by phases.

- [x] **`docs/RESEARCH_RUN.md`** — what a run is, artifacts, states, failure handling, resume.
- [x] **Phase 1** — `kra run research`: drives Review → Quality Gates → Knowledge
  Consolidation across areas, recording `runs/YYYY-MM/RUN-NNNN/` (manifest, metrics, logs,
  outputs). Deterministic, idempotent, resumable. First real run consolidated all 7 areas.
- [x] **Phase 2** — **Executive Report**: `kra report-month` (and run Phase 2) generates a
  reproducible Spanish `reports/YYYY-MM.md` from the Ledger, with five sections (resumen,
  cambios por tema, controversias abiertas, preguntas de investigación, métricas). First
  report covers all 7 topics, 14 deltas and 4 open controversies.
- [x] **Phase 3** — **Personal Insight Engine** (`src/core/insight/`): connects consolidated
  knowledge to the `patient/` profile. Relevance = Clinical Match + Goal Match + Evidence
  Strength + Novelty; a fixed "¿Ha cambiado algo para mí?" indicator (🟢/🟡/🔴); prudent,
  non-prescriptive actions; a "Confidence for You" placeholder. `kra insights-month` and
  run Phase 3 write `reports/YYYY-MM-insights.md` (Spanish). Never changes the science
  (Rule 3), never prescribes (Rule 5).
- [ ] **Phase 4** — Obsidian sync as a discrete stage (today produced inline by consolidation).

## Sprint 7 — Proactivity

- Alerts on relevant change (new evidence → consensus change → High Priority for the user).

## Sprint 8 — Real sources & scheduling *(started 2026-12, pulled forward by the validation)*

Why now: five months of monthly runs all ended in "no change" — the real-use signal was that
KRA had no input, not that it needed more features.

- [x] **Literature Discovery spike** — `kra discover`: PubMed (E-utilities) +
  ClinicalTrials.gov (API v2) adapters behind the `LiteratureSearcher` / `TrialSearcher`
  ports, English Topic Queries (`sources/topic_queries.json`), Discovery Batch
  (`sources/discovery/YYYY-MM/`), Spanish digest with recruiting trials worldwide
  (`reports/YYYY-MM-descubrimientos.md`), Spanish Translations filled by an engine
  (`translations.es.json`), trials section in the Executive Report. First real batch
  (2026-12, 30-day window): 35 candidate papers, 57 trials.
- [x] **Promote Candidate Papers into review** — `kra review-package --discovery YYYY-MM`
  emits packages with the real abstract **and the topic's current claims/controversies**; the
  reviewer sets the stance and the `areas` it bears on (`[]` = off-topic); consolidation then
  includes reviewed discoveries after the gold, through the same Quality Gates (Ledger
  `produced_by: manual:discovery`).
- [x] **Discovery as ResearchRun Phase 0** — `kra run research` discovers first (recorded in
  the manifest/metrics, failures non-fatal, `--no-discover` offline).
- [ ] Wire Phase 0 into the workflow framework's EventBus (full Definition of Done).
- [ ] **Monthly human check** — Candidate Paper reviews have no gold; sample a few each month
  before trusting the deltas they produce.
- [ ] **Tune Topic Queries against noise** — measure precision of a batch (how many
  candidates were worth reviewing) and adjust; personal ranking stays local.
- [ ] Semantic Scholar / TomeSphere only if PubMed coverage proves insufficient.

## Sprint 10 — Getting the most out of the studies *(2026-12, user-prioritised order)*

- [x] **2. Quality-weighted confidence** — CONFIDENCE_MODEL v0.2 / ADR-0002, `kra recalibrate`.
- [x] **1. A Personal Insight that cites studies** — per topic: why it matters to you, which
  studies reinforce or question it (title, design, year, link), the confidence move, a
  prudent reading and points for the specialist; method recalibrations reported apart.
- [x] **3. Specialist visit sheet** — `kra consulta`: per treatment, ordered by what matters to
  you: evidence state and its evolution, strongest studies for/against with their main finding
  in Spanish, recruiting trials, questions, room for notes. Personal → local only.
- [x] **5. Approve changes before consolidating** — `Aprobaciones.md` in Obsidian (tick
  Aprobar/Rechazar) or `kra approve|reject`; only approved Proposed Changes are consolidated;
  rejecting consolidated evidence withdraws it via Recalibration. The 6 changes consolidated
  on 2026-12-08 await the user's retroactive decision.
- [x] **6. Monthly autopilot** — `agents/workflows/monthly-autopilot.md` (versioned) is what the
  scheduled task "Kra monthly run" (day 1, 08:00 Madrid, on the user's Mac) follows: run →
  translate → review → prepare approvals (never approve) → refresh views → test → local commit
  → Spanish summary. `make apply` applies ticked approvals mid-month.
- [x] **4. One Obsidian note per study** — `Estudios/<id>.md`: Spanish title, design, link,
  main finding, quality weight and why, the topics it counts in and every Delta it caused;
  topics, insight and visit sheet link to it (graph view).
- [x] **7. Evidence Timeline** — each Obsidian topic shows a Mermaid chart of confidence per
  version and a table of every step (date, change, study, confidence), from the Ledger.
- [x] **8. Watch specific trials** — `kra watch NCT…` (personal list, gitignored); checked in
  Phase 0; status / results posted / completion date / enrollment changes shown in the
  insight ("Ensayos que sigues") and the local note `Ensayos vigilados.md`.
- [x] **9. Full text when open access** — `kra fulltext`: PubMed Central (NCBI; Europe PMC
  proved unreliable) → local cache → confirmation packages; the engine confirms each claim
  with exact figures, never changes the stance (flags instead → Aprobaciones). Study notes
  show whether a study was confirmed with the full text.

## Sprint 9 — Scale & compare, only if the metrics ask for it

- Expand the Gold Standard to **30–40 papers** *if the benchmark shows a gap*.
- **Model comparison** across providers (Claude / GPT / Gemini / local); cost/time optimisation.

---

## Release Candidate (RC1) — Hardening & real use *(current phase)*

The system is functionally complete for a first version. The priority now is **not more
features** but answering: *would you trust it to run automatically every month for two
years?* Four blocks:

- [x] **1. Repository hygiene** — `README.md`, `CHANGELOG.md`, `CONTRIBUTING.md`,
  `.editorconfig`, `Makefile`, `.gitignore`. (Optional: `pre-commit` with black/ruff/mypy.)
- [x] **2. Observability** — `kra stats`: a one-glance dashboard of the knowledge base and runs.
- [x] **3. Architectural docs** — `docs/DECISIONS.md` (why KRA is different) and
  `docs/SECURITY_AND_PRIVACY.md`.
- [~] **4. Real validation** — *the most important step*. For 2–3 months, do **not** touch
  the architecture. Run KRA monthly as a user and note: did the report help? was there noise?
  did it catch anything genuinely interesting? were the priorities right? what did I ignore?
  Those observations are worth more than a dozen new features.
  - **Automated monthly run set up** (2026-07): a scheduled task `kra-monthly-run` runs
    `kra run research` on day 1 of each month (08:00) and delivers the Executive Report +
    Personal Insight as a monthly check-in. Each run counts toward the **6 monthly runs**
    that gate KRA v2. Caveat: until a real literature source or an API key is connected, the
    run is idempotent ("no changes") — a valid, honest signal; the habit and mechanism are
    the point for now.
- [x] **LICENSE** — MIT (permissive; the author, as sole copyright holder, can relicense
  later). A medical-disclaimer note is appended.

## Declaring v1.0 — a symbolic snapshot (when validation is done)

When KRA is declared **v1.0** (after the 2–3 month validation phase), freeze a full,
immutable copy of the project as a photograph of the knowledge and the system at that moment:

```
archive/KRA-v1.0/   ← docs, benchmark, Gold Standard, architecture, example reports, metrics
```

It will be fascinating to compare it with KRA v2/v3 years from now. Symbolic, not urgent —
do it the day you decide the validation phase is complete.

## Strategic direction — KRA v2 (later, after real use)

Kept as project memory; **do not build yet**:

- **Automatic evidence discovery** — robust integration with PubMed, ClinicalTrials.gov,
  Semantic Scholar (and TomeSphere if it adds value) + scheduled alerts, so `kra monthly`
  runs unattended and removes the manual step.
- **Evidence Timeline** — open a topic and see how its consensus evolved over years (e.g.
  PRP 2018→2026 with RESTORE marked), to answer *"how has the scientific consensus changed
  over the last ten years?"*. Needs real data over months.
- **A technical article** — *"Building a Deterministic Knowledge Evolution Engine for Living
  Medical Evidence"* — the architecture (Knowledge Deltas, Living Topics, evidence↔
  personalisation separation, auditable ledger) is interesting in its own right.

---

## How to run the current benchmark

```bash
# key-free baselines (no extraction / structural-only)
./kra benchmark --model stub
./kra benchmark --model fake

# manual mode — Claude Code (or web) as the engine, no API key
./kra review-package                 # emit prompt/schema packages per curated paper
#   fill runs/manual/reviews/<gold_id>.json (or a combined reviews.json)
./kra benchmark --model manual       # score the manual reviews vs the Gold Standard

# later: blind run with an API key (swap the provider, nothing else changes)
export KRA_ANTHROPIC_API_KEY=sk-ant-...
pip install anthropic
./kra benchmark --model claude
```
