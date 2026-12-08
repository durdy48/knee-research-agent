<!--
WORKFLOW — the concrete, executable form of `monthly-research.md` for an AI agent (e.g. the
local scheduled task "kra-monthly" in the Claude Desktop Code tab:
folder ~/personal/knee-research-agent, no worktree, cron `0 8 1 * *`; it uses the user's
sandbox allow-list for PubMed and ClinicalTrials.gov — Cowork/cloud tasks block those
hosts. If the Mac sleeps through the 1st, Desktop starts one catch-up run on wake, within
seven days, provided the app is open). It sequences KRA commands and the agent's own
engine work (translation, review). Follows ADR-0001 and CLAUDE.md. Versioned on purpose:
change the monthly behaviour here, not in the scheduler.
-->

# Workflow — Monthly autopilot

## Purpose

Once a month, without the person doing anything: find new studies and recruiting trials,
translate and review them, prepare the proposed changes for **human approval**, refresh every
view (report, insight, visit sheet, Obsidian) and deliver a short Spanish summary.

## Hard rules

- **Never approve or reject a Proposed Change.** Prepare `Aprobaciones.md` and stop; the
  person decides in Obsidian. Approved changes are consolidated on the next run.
- Never invent data. Reviews and translations follow the rules below; when unsure, leave
  the field empty (a review stance null, a translation slot empty).
- Never push to GitHub (the repository is public). Commit locally only, never personal files
  (`patient/`, `*-insights.md`, `*-consulta.md` are gitignored — do not force-add them).
- If a source is blocked (network or allow-list error), never disable the sandbox or look for
  another way out: continue — the month's Discovery Batch is kept — and report the error in
  the summary.
- Never give medical advice. Every summary ends with: KRA no sustituye el criterio de un
  profesional sanitario.

## Steps

Run everything from the project root (`/Users/antonioduarteruiz/personal/knee-research-agent`,
or the mounted `knee-research-agent` folder). Use `./kra` (it finds a Python with pydantic).
If the Obsidian vault is mounted, export `KRA_OBSIDIAN_DIR` to
`<vault>/obsidian/Personal/knee-research-agent`; otherwise the in-repo `obsidian/` is used.
`M` below is the current month, `YYYY-MM`.

1. **Run the pipeline**: `./kra run research`.
   Phase 0 discovers new PubMed papers and recruiting ClinicalTrials.gov trials (a network
   failure is logged, not fatal), then approvals ticked in Obsidian are read, approved
   changes consolidated, rejected evidence withdrawn, and report/insight/vault refreshed.

2. **Translate the discovery** — `sources/discovery/M/translations.es.json`: fill every empty
   `title_es` / `summary_es` with a FAITHFUL Spanish (Spain) translation of the matching
   `*_en` (no summarising, adding, omitting or reinterpreting; keep numbers, doses, drug and
   device names, acronyms; Spanish medical terms: "artrosis de rodilla", "plasma rico en
   plaquetas", "ensayo controlado aleatorizado", "rotura de menisco"; full accents).

3. **Review each pending Candidate Paper** — packages in `runs/manual/packages/discovery/M/`
   (`./kra review-package --discovery M` re-creates them). For each `<PAPER_ID>/prompt.md`
   write `runs/manual/reviews/<PAPER_ID>.json` following `schema.json` and the prompt:
   - Abstract only: every claim has `supporting_data` from the abstract and
     `needs_full_text_confirmation: true`; 1–4 atomic claims.
   - `evidence_level` on the GLOSSARY scale: 5 meta-analysis/systematic review of RCTs,
     4 RCT, 3 cohort or syntheses of mostly non-randomised studies, 2 case series,
     1 expert opinion; null for protocols, narrative or bibliometric work. A protocol
     without results is `study_type: "Other"`.
   - Record limitations with the words the Confidence Model reads: "pilot" / "feasibility",
     "below the minimal clinically important difference (MCID)", "no placebo" / "not blinded".
   - Stance, conservatively: `reinforces_existing` / `contradicts_existing` only if the
     paper's OWN results bear on a consolidated claim listed in the package; otherwise both
     null. `areas`: only the topics it really bears on, `[]` if off-topic. `by_area` when it
     supports one topic and contradicts another.

3b. **Confirm with the open full text**: `./kra fulltext`, then for every package in
   `runs/manual/packages/fulltext/<PAPER_ID>/prompt.md` update that review in place exactly as
   the prompt says (never change stance/areas; flag instead).

4. **Translate canonical texts**: `./kra translations`, then fill the empty values in
   `knowledge/translations.es.json` (same rules as step 2).

5. **Prepare the human decision**: `./kra approvals` (writes `Aprobaciones.md`). Do not
   approve anything.

6. **Refresh every view**:
   `./kra discover --render-only --month M && ./kra report-month --month M &&
   ./kra insights-month --month M && ./kra consulta --month M && ./kra obsidian-sync --month M`

7. **Verify**: `make test` must pass. If it does not, stop and report the failure.

8. **Commit locally (no push)** the knowledge changes: `git add sources/discovery runs
   knowledge obsidian reports` (gitignore keeps personal files out) and
   `git commit -m "monthly run M"` — only if there are staged changes.

## Deliver (Spanish, short and warm)

- The 🟢/🟡/🔴 state of `reports/M-insights.md` and its one-line meaning.
- New this month: N studies found (M off-topic), K recruiting trials (🆕 new), and
  **P proposed changes waiting in Obsidian → Aprobaciones** (one line each: study → topic,
  refuerza/cuestiona).
- What changed in the topics (from changes approved earlier), or "nada ha cambiado".
- Watched trials (`./kra watch --check` output / the insight's "Ensayos que sigues"): any
  status change and, above all, **results posted** — say it can become evidence once reviewed.
- One line of `./kra stats`; confirm the vault was updated; remind that the visit sheet
  (`Consulta-M`) is ready.
- End: KRA mejora tu comprensión de la evidencia; no sustituye el criterio de un profesional
  sanitario.

## Mid-month

When the person has ticked approvals, `make apply` (or asking "aplica mis aprobaciones")
consolidates them without a new discovery.
