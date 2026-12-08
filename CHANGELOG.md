# Changelog

All notable changes to KRA are recorded here. Format based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); the project aims to follow
semantic versioning once it leaves the Release Candidate phase.

## [Unreleased] — Release Candidate (RC1), hardening

### Added
- **Full-text confirmation** (`kra fulltext [ids]`): open full texts from PubMed Central
  (JATS → readable text incl. tables) cached locally (gitignored), one confirmation package
  per abstract-only review; the engine confirms claims with exact figures, updates
  limitations, records `full_text_checked`, and flags (never edits) a changed stance, which
  `Aprobaciones.md` lists for a second look. Study notes show the full-text status.
- **Watched trials** (`kra watch NCT… [--note] [--remove] [--check]`): a personal, gitignored
  list (`patient/watched_trials.json`); each ResearchRun (Phase 0) fetches them and records
  changes in status, results posted, primary completion date and enrollment, shown in the
  Personal Insight ("Ensayos que sigues") and the local note `Ensayos vigilados.md`.
- **Evidence Timeline** in every Obsidian topic: a Mermaid line chart of confidence per
  version and a table of each step (date, change, linked study, confidence), built from the
  Knowledge Ledger; the index shows where each topic started.
- **One Obsidian note per study** (`Estudios/<id>.md`, written by `obsidian-sync`): Spanish
  title (original kept), design, year, link, main finding, quality weight and why, topics it
  supports or questions, and each Knowledge Delta it caused. Topic views, the insight and
  the visit sheet link to these notes, so Obsidian's graph connects studies and topics.
- **Monthly autopilot**: `agents/workflows/monthly-autopilot.md` — the versioned, executable
  monthly flow the scheduled task follows (discover, translate, review, prepare approvals
  without deciding, refresh all views, test, commit locally, summarise). `make apply`.
- **Human approval before consolidation**: reviewed discoveries that take a stance are
  Proposed Changes; `Aprobaciones.md` in the Obsidian view lists them (Spanish: design,
  quality weight and why, stance per topic, finding) with Aprobar/Rechazar boxes that KRA
  reads back (`kra approvals`, `kra approve|reject [--all]`). Only approved ones are
  consolidated; rejecting already-consolidated evidence withdraws it through a Recalibration
  (`kra run research` applies it). Decisions in `runs/manual/approvals.json`.
- **Specialist visit sheet** (`kra consulta [--area] [--top N]`): one printable section per
  treatment (evidence state and evolution, strongest studies for/against with their main
  finding in Spanish, recruiting trials, questions, notes). Ordered from the profile, so it
  is gitignored like the insights; `obsidian-sync` copies it as `Consulta-YYYY-MM.md`.
  20 study findings translated.
- **Personal Insight that cites studies**: per topic, why it matters to you (treatment,
  diagnosis, goals — generic wording, never echoing the profile), each study that reinforces
  or questions it, the confidence move, a prudent reading and points for the specialist;
  Recalibrations listed apart as method changes. Study design taken from the review.
- **Quality-weighted confidence (CONFIDENCE_MODEL v0.2, ADR-0002)**: each step scales by the
  evidence's quality weight (level/classification + pilot, below-MCID and no-placebo
  modifiers); contested topics are capped at 0.75; `kra recalibrate` replays the Ledger and
  records `Recalibration` deltas (dry run by default). Gold RCTs RESTORE and Knutsen 2004
  corrected from level 2 to 4.
- **Literature Discovery** (`kra discover`, spike of Sprint 8): real PubMed (E-utilities) and
  ClinicalTrials.gov (API v2) adapters behind the `LiteratureSearcher` / new `TrialSearcher`
  ports; English Topic Queries in `sources/topic_queries.json`; a dated Discovery Batch in
  `sources/discovery/YYYY-MM/` (known papers skipped, cross-area duplicates merged, source
  failures recorded without aborting); Spanish digest `reports/YYYY-MM-descubrimientos.md`
  with recruiting trials worldwide (🆕 = registered in the window) and new high-evidence
  papers. Free text is shown in Spanish via `translations.es.json` (faithful Spanish
  Translations filled by an engine such as Claude Code; originals always kept).
- **Candidate Papers reach the knowledge base**: `kra review-package --discovery YYYY-MM`
  (packages with the real abstract + the topic's current claims and controversies); reviews
  may set `areas` (`[]` = off-topic); consolidation includes reviewed discoveries after the
  gold, through the same Quality Gates. Discovery also dedups against earlier batches.
- **ResearchRun Phase 0**: `kra run research` runs Literature Discovery first (manifest +
  metrics; network failures never stop the run; `--no-discover` to skip).
- **Spanish views that cite studies**: Obsidian topics and the Executive Report show each
  study's title (in Spanish when translated), design, year and link instead of bare DOIs;
  impacts and controversy states in Spanish; a "Estudios" section per topic; open questions
  raised by reviewed discoveries reach the report. `kra translations` +
  `knowledge/translations.es.json` translate canonical texts (57 done).
- **Personal tracking** (`kra track`): monthly measurements in the local
  `patient/tracking.jsonl`, shown with month-to-month change in the Personal Insight.
  Personal Insights are now gitignored (the repository is public).
- The Executive Report gains an optional "Ensayos clínicos que reclutan" section, and
  `kra obsidian-sync` copies the digest as `Descubrimientos-YYYY-MM.md`.
- Domain: `ClinicalTrial`, `DiscoveryBatch`; `Paper` gains `journal`, `authors`,
  `publication_types`. Glossary: Candidate Paper, Clinical Trial, Literature Discovery,
  Topic Query, Discovery Batch, Spanish Translation.
- Repository hygiene: `README.md` (users + developers), `CHANGELOG.md`, `CONTRIBUTING.md`,
  `LICENSE` (MIT), `.editorconfig`, `Makefile`.
- Architectural docs: `docs/DECISIONS.md` (why KRA is different) and
  `docs/SECURITY_AND_PRIVACY.md`.
- Observability: `kra stats` — a one-glance dashboard of the knowledge base and runs.

### Fixed
- **Re-running discovery for a month no longer wipes its batch.** When every source failed
  (e.g. a scheduled run whose sandbox blocked PubMed and ClinicalTrials.gov), `discover`
  overwrote `sources/discovery/YYYY-MM/discovery.json` with an empty batch; the reviews and
  human decisions keyed on its papers dropped out, and the recalibration that followed
  replayed the topics without quality weights or rejections (PRP 0.60 → 0.71). The batch is
  now merged with what the month already found.
- Tests that use a temporary `KRA_ROOT` no longer write into a real Obsidian vault when
  `KRA_OBSIDIAN_DIR` is set in the shell (`test_persistence` wrote `TOPIC-X.md` there).
- `make test` now uses the same interpreter as `./kra` (one that has `pydantic`) and unsets
  `KRA_OBSIDIAN_DIR`.
- HTTPS works even on a Python built without `ssl` (e.g. pyenv after Homebrew replaced
  `openssl@3`): the source adapters fall back to the system `curl`.

## [0.2.0] — Knowledge that lives and reaches the person

### Added
- **Knowledge Consolidation Engine** (`src/core/consolidation/`): six deterministic
  components + orchestrating engine; models `Controversy`, `KnowledgeDelta`, Topic `version`.
  Design in `docs/knowledge/`.
- **Persistence**: canonical Living Topics in `knowledge/en/`, append-only **Knowledge
  Ledger** (`knowledge/ledger.jsonl`, ids `KD-YYYY-NNNNN`), Spanish `obsidian/` view.
  `kra consolidate-topic`.
- **ResearchRun** (`kra run research`): one command drives the whole pipeline, phased
  (Consolidation → Executive Report → Personal Insight), recorded under `runs/YYYY-MM/`.
- **Executive Report** (`kra report-month`) and **Personal Insight Engine**
  (`kra insights-month`, `src/core/insight/`), with the Patient Profile in `patient/`.
- `docs/RESEARCH_RUN.md`.

## [0.1.0] — Baseline: measured, key-free

### Added
- **Gold Standard v1.0**: 14 human-curated entries across 7 areas (controversy modelled on
  purpose); 3-part dataset (Papers / Reviews / Topics).
- **Benchmark**: providers behind an AI Provider port (`stub`, `fake`, `manual`, `claude`),
  Quality Gates, KPIs **GRSS / CDR / UCR** (decomposed), `kra benchmark`, `kra review-package`.
- **Evidence Classification** (stars / Consensus / Exploratory) so guidelines and scoping
  reviews are not wrongly rejected.
- First measured baseline (`docs/BASELINE_v0.1.md`) with the `manual` provider.

## [0.0.x] — Foundations

### Added
- Design & doctrine: problem statement, specification, domain model, architecture, glossary,
  `ADR-0001` (ten principles), Definition of Done, roadmap.
- Hexagonal `src/` codebase (Pydantic domain, ports, workflow framework), the `kra` CLI, and
  the manual MVP pipeline.
