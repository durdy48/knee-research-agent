#!/usr/bin/env python3
"""kra — the Knee Research Agent command line interface (MVP).

Reproduces the manual pipeline validated in RUN-2026-07-001:

    kra ingest --title "..." --doi 10.x/y --topic TOPIC-PRP
    kra review PAPER-2026-0002
    kra consolidate TOPIC-PRP
    kra report TOPIC-PRP
    kra insight TOPIC-PRP
    kra list
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Make the top-level packages (core, agents, workflows, cli) importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.pipeline import stages  # noqa: E402
from core.storage import registry  # noqa: E402


def cmd_ingest(args: argparse.Namespace) -> int:
    entry = stages.ingest(
        title=args.title,
        doi=args.doi,
        pmid=args.pmid,
        year=args.year,
        study_type=args.study_type,
        topics_list=args.topic,
    )
    print(f"Ingested {entry['paper_id']} (status: {entry['status']})")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    path = stages.review(args.paper_id)
    print(f"Reviewed {args.paper_id} -> {path}")
    return 0


def cmd_consolidate(args: argparse.Namespace) -> int:
    result = stages.consolidate(args.topic_id)
    print(
        f"Consolidated {args.topic_id}: "
        f"{len(result['papers_consolidated'])} paper(s) -> {result['current']}"
    )
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    path = stages.report(args.topic_id)
    print(f"Report for {args.topic_id} -> {path}")
    return 0


def cmd_insight(args: argparse.Namespace) -> int:
    path = stages.insight(args.topic_id)
    print(f"Insight for {args.topic_id} -> {path}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    reg = registry.load()
    if not reg["papers"]:
        print("(registry is empty)")
        return 0
    for p in reg["papers"]:
        print(f"{p['paper_id']}  [{p['status']:<12}]  {p.get('title', '')}")
    return 0


def cmd_run_paper(args: argparse.Namespace) -> int:
    from application.workflows import PaperIngestionWorkflow
    from infrastructure.ai.stub import StubAIReviewer
    from infrastructure.repositories.json_registry import JsonPaperRepository
    from infrastructure.repositories.file_review_store import FileReviewStore

    workflow = PaperIngestionWorkflow(JsonPaperRepository(), StubAIReviewer(), FileReviewStore())
    summary = workflow.run(
        doi=args.doi, title=args.title, pmid=args.pmid, year=args.year, topics=args.topic
    )
    for i, step in enumerate(summary["steps"], 1):
        print(f"{i}. {step}")
    print("")
    print(f"Workflow: {summary['state']} in {summary['duration_s']}s")
    print(f"Done: {summary['paper_id']} [{summary['status']}] — {summary['n_claims']} claim(s)")
    print(f"  review: {summary['review']}")
    print(f"  claims: {summary['claims']}")
    return 0


def cmd_review_package(args: argparse.Namespace) -> int:
    from pathlib import Path

    from benchmark import load_dataset
    from core.models import Paper
    from infrastructure.ai import build_review_package

    if args.discovery:
        from application.use_cases.discovery_review import emit_discovery_packages

        folder, ids = emit_discovery_packages(args.discovery)
        print(f"Wrote {len(ids)} review package(s) for Discovery {args.discovery} under {folder}/")
        if ids:
            print("Fill each answer as runs/manual/reviews/<paper_id>.json, then run: "
                  "./kra run research --no-discover")
        return 0
    gold = load_dataset(name=args.dataset)
    out = Path(args.out)
    n = 0
    for entry in gold.curated():
        paper = Paper(
            paper_id=entry.gold_id, title=entry.title, doi=entry.doi, pmid=entry.pmid,
            year=entry.year, abstract=entry.abstract or None, study_type=entry.study_type,
            topics=[entry.area],
        )
        build_review_package(paper, out)
        n += 1
    print(f"Wrote {n} review packages under {out}/<gold_id>/ (prompt.md, schema.json, metadata.json).")
    print("Fill each answer as runs/manual/reviews/<gold_id>.json (or a single reviews.json "
          "map), then run: kra benchmark --model manual")
    return 0


def cmd_report_month(args: argparse.Namespace) -> int:
    from datetime import date
    from application.use_cases.executive_report import generate_executive_report

    month = args.month or date.today().strftime("%Y-%m")
    out = generate_executive_report(month)
    print(f"Executive report written: {out}")
    return 0


def cmd_obsidian_sync(args: argparse.Namespace) -> int:
    from datetime import date
    from application.use_cases.obsidian_sync import sync_obsidian

    month = args.month or date.today().strftime("%Y-%m")
    out = sync_obsidian(month)
    print(f"Obsidian view synced to: {out}")
    print("Tip: set KRA_OBSIDIAN_DIR to a folder inside your vault to sync there directly.")
    return 0


def cmd_discover(args: argparse.Namespace) -> int:
    from datetime import date
    from application.use_cases.literature_discovery import (
        discover, load_batch, pending_translations, render_discovery_report)

    month = args.month or date.today().strftime("%Y-%m")
    total_failure = False
    if not args.render_only:
        print(f"Literature Discovery {month}: PubMed + ClinicalTrials.gov, last {args.days} days...")
        try:
            batch = discover(month, days=args.days, areas=args.area or None)
        except ValueError as e:
            print(f"Cannot run discovery: {e}")
            return 1
        print(f"  Candidate Papers : {len(batch.papers)}  ({len(batch.already_known)} already known, skipped)")
        print(f"  Clinical Trials  : {len(batch.trials)}  (recruiting / not yet recruiting, all countries)")
        for e in batch.errors:
            print(f"  ! {e}")
        print(f"Recorded: sources/discovery/{month}/discovery.json")
        total_failure = bool(batch.errors) and not (batch.papers or batch.trials)
    elif load_batch(month) is None:
        print(f"No Discovery Batch for {month}. Run: ./kra discover")
        return 1
    out = render_discovery_report(month)
    from application.use_cases.discovery_review import review_status
    st = review_status(month)
    if st["pending"]:
        print(f"Candidate Papers pending review: {st['pending']}/{st['candidates']} — "
              f"./kra review-package --discovery {month}")
    missing, total = pending_translations(month)
    print(f"Spanish digest: {out}")
    if missing:
        print(f"Spanish Translations pending: {missing}/{total} in sources/discovery/{month}/translations.es.json")
        print("  Fill them (e.g. ask Claude Code), then: ./kra discover --render-only")
    return 1 if total_failure else 0


def cmd_recalibrate(args: argparse.Namespace) -> int:
    from application.use_cases.recalibrate import recalibrate_topics
    from core.confidence import MODEL_VERSION

    results = recalibrate_topics(apply=args.apply)
    print(f"Confidence Model v{MODEL_VERSION} — {'APPLIED' if args.apply else 'dry run (use --apply)'}")
    for r in results:
        mark = "→ changes" if r.changed else "  same"
        print(f"  {r.topic_id:<44} {r.before:.2f} -> {r.after:.2f}  {mark}"
              + (f"  [{r.ledger_id}]" if r.ledger_id else ""))
        if args.verbose:
            for n in r.weights:
                print(f"      {n}")
    return 0


def cmd_fulltext(args: argparse.Namespace) -> int:
    from application.use_cases.full_text import fetch_and_package, flagged

    status = fetch_and_package(only=args.ids or None)
    if not status:
        print("No reviewed discovery needs full-text confirmation.")
    for pid, st in status.items():
        print(f"  {pid:<16} {st}")
    n = sum(1 for s in status.values() if s == "package")
    if n:
        print(f"{n} confirmation package(s) in runs/manual/packages/fulltext/ — the engine updates each "
              "review in place (see prompt.md), then ./kra obsidian-sync")
    for f_ in flagged():
        print(f"  ! {f_['paper_id']}: full text changes the reading — {f_['flag']}")
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    from application.use_cases import trial_watch as tw

    if args.remove:
        print(f"No longer watching: {', '.join(tw.remove(args.ids)) or '—'}")
    elif args.ids:
        print(f"Now watching: {', '.join(tw.add(args.ids, args.note or '')) or '— (already watched)'}")
    if args.check or args.ids and not args.remove:
        changes = tw.check()
        print(f"Checked {len(tw.load()['trials'])} watched trial(s); changed: {len(changes)}")
        for nct, chs in changes.items():
            print(f"  {nct}: {'; '.join(chs)}")
    note = tw.write_note()
    for nct, e in sorted(tw.load()["trials"].items()):
        s = e.get("snapshot") or {}
        print(f"  {nct}  {s.get('status', '?'):<22} results={'yes' if s.get('has_results') else 'no'}  {s.get('title', '')[:60]}")
    if note:
        print(f"Obsidian note: {note}")
    return 0


def cmd_approvals(args: argparse.Namespace) -> int:
    from application.use_cases.approvals import pending, sync_from_note, write_note

    ticked = sync_from_note()
    if ticked:
        print(f"Read {len(ticked)} decision(s) ticked in Obsidian.")
    note = write_note()
    todo = pending()
    print(f"Proposed changes awaiting your decision: {len(todo)} — note: {note}")
    for p in todo:
        print(f"  {p.paper.paper_id:<16} w={p.weight:<6} " + "; ".join(
            f"{a}: {s.split(':', 1)[0]}" for a, s in p.stances.items()))
    if todo:
        print("Tick Aprobar/Rechazar in Obsidian (or: ./kra approve|reject <id> ...), then ./kra run research")
    return 0


def cmd_decide(args: argparse.Namespace) -> int:
    from application.use_cases.approvals import APPROVED, REJECTED, pending, record

    ids = [p.paper.paper_id for p in pending()] if args.all else args.ids
    if not ids:
        print("Nothing to decide.")
        return 0
    n = record(ids, APPROVED if args.decision == "approve" else REJECTED, by="cli", note=args.note or "")
    print(f"{args.decision}d {n} proposal(s): {', '.join(ids)}")
    return 0


def cmd_consulta(args: argparse.Namespace) -> int:
    from application.use_cases.specialist_sheet import consult_texts, generate_specialist_sheet
    from infrastructure.repositories.text_translations import TextTranslations

    out = generate_specialist_sheet(month=args.month, areas=args.area or None, top=args.top)
    print(f"Specialist visit sheet (personal, local only): {out}")
    tr = TextTranslations()
    missing = [t for t in consult_texts() if not tr.has(t)]
    if missing:
        print(f"Study findings pending Spanish Translation: {len(missing)} — run ./kra translations")
    print("Print it, or in Obsidian use 'Export to PDF' after ./kra obsidian-sync.")
    return 0


def cmd_translations(args: argparse.Namespace) -> int:
    from application.use_cases.approvals import proposal_texts
    from application.use_cases.specialist_sheet import consult_texts
    from infrastructure.repositories.text_translations import TextTranslations, add_pending, view_texts

    from application.use_cases.full_text import flagged

    texts = list(dict.fromkeys(view_texts() + consult_texts() + proposal_texts() + [f["flag"] for f in flagged()]))
    added = add_pending(texts)
    tr = TextTranslations()
    missing = [t for t in texts if not tr.has(t)]
    print(f"Canonical texts shown in Spanish views: {len(texts)} — translated: {len(texts) - len(missing)}, "
          f"pending: {len(missing)} ({added} newly registered)")
    if missing:
        print("Fill them in knowledge/translations.es.json (e.g. ask Claude Code), then: "
              "./kra obsidian-sync && ./kra report-month")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    from application.use_cases.stats import format_stats, gather_stats

    print(format_stats(gather_stats()))
    return 0


def cmd_insights_month(args: argparse.Namespace) -> int:
    from datetime import date
    from application.use_cases.personal_insights import generate_personal_insights

    month = args.month or date.today().strftime("%Y-%m")
    out = generate_personal_insights(month)
    print(f"Personal insight written: {out}")
    return 0


def cmd_track(args: argparse.Namespace) -> int:
    from datetime import date
    from application.use_cases.personal_tracking import record_tracking

    month = args.month or date.today().strftime("%Y-%m")
    entry = record_tracking(
        month, weight_kg=args.weight, thigh_right_cm=args.thigh_right, thigh_left_cm=args.thigh_left,
        swelling=args.swelling, strength_note=args.strength or "", notes=args.notes or "",
    )
    print(f"Seguimiento {month} guardado en patient/tracking.jsonl: "
          + ", ".join(f"{k}={v}" for k, v in entry.items() if k not in ("month", "recorded_on")))
    return 0


def cmd_run_research(args: argparse.Namespace) -> int:
    from application.research_run import ResearchRun, default_areas

    areas = args.area or default_areas()
    discover_fn = None
    if not args.no_discover:
        from application.use_cases.discovery_review import discovery_phase
        discover_fn = discovery_phase
    print(f"ResearchRun over {len(areas)} area(s): {', '.join(areas)}"
          + ("" if discover_fn else "  (Literature Discovery skipped)"))
    manifest = ResearchRun(discover_fn=discover_fn).run(areas, resume=args.resume)
    print(f"Run {manifest['run_id']} — status: {manifest['status']}")
    d = manifest.get("discovery")
    if d:
        if "error" in d:
            print(f"  Discovery skipped: {d['error']}")
        else:
            print(f"  Discovery: {d['papers']} new paper(s), {d['trials']} recruiting trial(s); "
                  f"{d['packages']} review package(s) pending"
                  + (f" in {d['packages_dir']}/" if d.get("packages_dir") else ""))
            if d.get("translations_pending"):
                print(f"  Spanish Translations pending: {d['translations_pending']}/{d['translations_total']}")
    for s in manifest["stages"]:
        if s.get("status") == "completed":
            print(f"  {s['area']:<32} v{s.get('version','?')}  {s.get('deltas',0)} delta(s)"
                  f"{'' if s.get('changed') else '  (no change)'}")
        else:
            print(f"  {s['area']:<32} {s.get('status')}")
    print(f"Recorded: runs/{manifest['month']}/{manifest['run_id']}/ (manifest, metrics, logs, outputs)")
    return 0 if manifest["status"] == "completed" else 1


def cmd_consolidate_topic(args: argparse.Namespace) -> int:
    from application.use_cases.consolidate_knowledge import consolidate_topic_knowledge

    print("Reading validated reviews...")
    print("Merging evidence...")
    print("Updating consensus...")
    print("Updating controversies...")
    run = consolidate_topic_knowledge(args.area)
    if not run.changed:
        print(f"No new evidence for {run.topic_id} — nothing to consolidate (idempotent).")
        if run.skipped_gate:
            print(f"Skipped (failed Quality Gates): {', '.join(run.skipped_gate)}")
        return 0
    print(f"Confidence: {run.confidence_before} -> {run.confidence_after}")
    print(f"Knowledge Delta(s) created: {len(run.ledger_ids)}")
    print(f"Topic version: v{run.version}")
    print(f"Ledger entries: {', '.join(run.ledger_ids)}")
    print(f"Saved: knowledge/en/topics/{run.topic_id}/ (+ obsidian/{run.topic_id}.md)")
    if run.skipped_gate:
        print(f"Skipped (failed Quality Gates): {', '.join(run.skipped_gate)}")
    return 0


def cmd_benchmark(args: argparse.Namespace) -> int:
    from benchmark import BenchmarkRunner, load_dataset
    from benchmark.models import available, get_reviewer

    gold = load_dataset(name=args.dataset)
    try:
        if args.model == "manual":
            from pathlib import Path
            from infrastructure.ai import ManualAIProvider
            reviewer = ManualAIProvider(Path(args.reviews) if args.reviews else None)
        else:
            reviewer = get_reviewer(args.model)
        result = BenchmarkRunner(reviewer, args.model).run(gold)
    except (ValueError, RuntimeError) as e:
        print(f"Cannot run model '{args.model}': {e}")
        print(f"Available providers: {', '.join(available())}")
        return 1

    curated = len(gold.curated())
    reviewed = result.n_entries
    gv = getattr(gold, "gold_version", "?")
    print(f"Dataset: {gold.name} v{gv}  ({curated} curated / {len(gold.entries)} entries)")
    if result.pending:
        print(f"Reviewed: {reviewed}/{curated}  ({len(result.pending)} pending manual reviews)")
    print("")
    print("Headline KPI")
    print(f"  GRSS (Gold Review Similarity Score) : {result.grss * 100:5.1f}%")
    print(f"  CDR  (Controversy Detection Rate)   : {result.cdr * 100:5.1f}%")
    print(f"  UCR  (Unsupported Claim Rate)       : {result.ucr * 100:5.1f}%   (lower is better)")
    if result.grss_components:
        print("")
        print("  GRSS breakdown (where the reviewer succeeds/fails)")
        for k, v in result.grss_components.items():
            print(f"    {k:<18}: {v * 100:5.1f}%")
    print("")
    print("Supporting metrics")
    print(f"  Coverage        : {result.coverage * 100:5.1f}%")
    print(f"  Traceability    : {result.traceability * 100:5.1f}%")
    print(f"  Hallucinations  : {result.hallucinations}")
    print(f"  Quality gates   : {result.gate_pass_rate * 100:5.1f}% passed")
    print(f"  Cost / Time     : ${result.cost_usd:.3f} / {result.time_s:.4f}s")
    if args.model in ("stub", "fake"):
        print("")
        print(f"Note: '{args.model}' is a key-free provider (no real extraction). Use "
              "--model manual (Claude Code as engine) or --model claude (with an API key).")
    if result.pending:
        print("")
        print(f"Pending manual reviews: {', '.join(result.pending)}")
        print("Generate them with: kra review-package  (then fill runs/manual/reviews/).")
    if curated < 30:
        print("")
        print(f"Note: gold standard has {curated}/30 curated entries — expand only when the "
              "metrics reveal a gap (benchmark drives the corpus, not the other way around).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kra", description="Knee Research Agent (MVP)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest", help="register a paper (status: pending_review)")
    p.add_argument("--title", required=True)
    p.add_argument("--doi")
    p.add_argument("--pmid")
    p.add_argument("--year", type=int)
    p.add_argument("--study-type", dest="study_type")
    p.add_argument("--topic", action="append", default=[], help="related topic id (repeatable)")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("review", help="scaffold a Paper Review and mark it reviewed")
    p.add_argument("paper_id")
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("consolidate", help="consolidate reviewed papers into a Living Clinical Topic")
    p.add_argument("topic_id")
    p.set_defaults(func=cmd_consolidate)

    p = sub.add_parser("report", help="scaffold the monthly Executive Report")
    p.add_argument("topic_id")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("insight", help="scaffold a Personal Insight")
    p.add_argument("topic_id")
    p.set_defaults(func=cmd_insight)

    p = sub.add_parser("list", help="list the papers in the registry")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("run", help="run a full workflow (vertical slice)")
    runsub = p.add_subparsers(dest="target", required=True)
    pp = runsub.add_parser("paper", help="ingest one paper end to end")
    pp.add_argument("--doi")
    pp.add_argument("--title")
    pp.add_argument("--pmid")
    pp.add_argument("--year", type=int)
    pp.add_argument("--topic", action="append", default=[])
    pp.set_defaults(func=cmd_run_paper)

    pr = runsub.add_parser("research", help="ResearchRun: drive the whole pipeline (Phase 1)")
    pr.add_argument("--area", action="append", default=[], help="area to run (repeatable; default: all)")
    pr.add_argument("--resume", default=None, help="resume an existing run id, e.g. RUN-0001")
    pr.add_argument("--no-discover", action="store_true", help="skip Phase 0 Literature Discovery (offline)")
    pr.set_defaults(func=cmd_run_research)

    p = sub.add_parser("benchmark", help="benchmark the pipeline over a dataset")
    p.add_argument("--dataset", default="gold-standard")
    p.add_argument("--model", default="stub", help="stub | fake | manual | claude")
    p.add_argument("--reviews", default=None, help="reviews dir for --model manual")
    p.set_defaults(func=cmd_benchmark)

    p = sub.add_parser("review-package", help="emit review packages for manual (key-free) reviewing")
    p.add_argument("--dataset", default="gold-standard")
    p.add_argument("--out", default="runs/manual/packages")
    p.add_argument("--discovery", default=None, metavar="YYYY-MM",
                   help="emit packages for that month's unreviewed Candidate Papers instead of the gold")
    p.set_defaults(func=cmd_review_package)

    p = sub.add_parser("consolidate-topic", help="consolidate a topic's validated reviews into a Living Topic + Ledger")
    p.add_argument("area", help="clinical area, e.g. 'PRP' or 'Mesenchymal Stem Cells'")
    p.set_defaults(func=cmd_consolidate_topic)

    p = sub.add_parser("report-month", help="generate the monthly Executive Report from the Knowledge Ledger")
    p.add_argument("--month", default=None, help="YYYY-MM (default: current month)")
    p.set_defaults(func=cmd_report_month)

    p = sub.add_parser("insights-month", help="generate the monthly Personal Insight ('¿Ha cambiado algo para mí?')")
    p.add_argument("--month", default=None, help="YYYY-MM (default: current month)")
    p.set_defaults(func=cmd_insights_month)

    p = sub.add_parser("discover", help="Literature Discovery: new PubMed papers + recruiting trials -> Spanish digest")
    p.add_argument("--month", default=None, help="YYYY-MM label for the batch (default: current month)")
    p.add_argument("--days", type=int, default=30, help="search window in days (default: 30)")
    p.add_argument("--area", action="append", default=[], help="clinical area (repeatable; default: all)")
    p.add_argument("--render-only", action="store_true", help="re-render the Spanish digest (after translating)")
    p.set_defaults(func=cmd_discover)

    p = sub.add_parser("track", help="record your monthly measurements (weight, thigh, swelling) locally")
    p.add_argument("--month", default=None, help="YYYY-MM (default: current month)")
    p.add_argument("--weight", type=float, default=None, help="body weight in kg")
    p.add_argument("--thigh-right", type=float, default=None, help="right thigh circumference, cm, 10 cm above the patella")
    p.add_argument("--thigh-left", type=float, default=None, help="left thigh circumference, cm, same point")
    p.add_argument("--swelling", default=None, choices=["ninguna", "leve", "moderada", "alta"])
    p.add_argument("--strength", default=None, help="free-text note on strength")
    p.add_argument("--notes", default=None, help="free-text notes")
    p.set_defaults(func=cmd_track)

    p = sub.add_parser("fulltext", help="confirm abstract-only reviews with the open full text (PubMed Central)")
    p.add_argument("ids", nargs="*", help="only these paper ids (e.g. PMID-123)")
    p.set_defaults(func=cmd_fulltext)

    p = sub.add_parser("watch", help="follow specific clinical trials (personal, local): kra watch NCT...")
    p.add_argument("ids", nargs="*", help="NCT ids to watch (or to remove with --remove)")
    p.add_argument("--note", default=None, help="why you follow it (stays local)")
    p.add_argument("--remove", action="store_true")
    p.add_argument("--check", action="store_true", help="fetch the watched trials now and record changes")
    p.set_defaults(func=cmd_watch)

    p = sub.add_parser("approvals", help="proposed changes awaiting your decision (+ Obsidian note)")
    p.set_defaults(func=cmd_approvals)
    for name in ("approve", "reject"):
        p = sub.add_parser(name, help=f"{name} proposed changes by paper id (e.g. PMID-123)")
        p.add_argument("ids", nargs="*")
        p.add_argument("--all", action="store_true", help=f"{name} every pending proposal")
        p.add_argument("--note", default=None)
        p.set_defaults(func=cmd_decide, decision=name)

    p = sub.add_parser("consulta", help="printable sheet per treatment for the specialist visit (personal, local)")
    p.add_argument("--month", default=None, help="YYYY-MM label (default: current month)")
    p.add_argument("--area", action="append", default=[], help="clinical area (repeatable; default: all)")
    p.add_argument("--top", type=int, default=None, help="only the N topics that matter most to you")
    p.set_defaults(func=cmd_consulta)

    p = sub.add_parser("recalibrate", help="replay topic confidence with the current Confidence Model")
    p.add_argument("--apply", action="store_true", help="record Recalibration deltas (default: dry run)")
    p.add_argument("-v", "--verbose", action="store_true", help="show the weight of every evidence event")
    p.set_defaults(func=cmd_recalibrate)

    p = sub.add_parser("translations", help="register canonical texts that still need a Spanish Translation")
    p.set_defaults(func=cmd_translations)

    p = sub.add_parser("stats", help="show a one-glance dashboard of the knowledge base and runs")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("obsidian-sync", help="sync topic views + the month's report/insight to the Obsidian folder")
    p.add_argument("--month", default=None, help="YYYY-MM (default: current month)")
    p.set_defaults(func=cmd_obsidian_sync)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
