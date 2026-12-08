#!/usr/bin/env python3
"""Discovery -> review -> consolidation tests (Candidate Paper to Evidence, no shortcuts).

Offline, in a temporary KRA_ROOT seeded with the real Gold Standard and its manual reviews.
Run: python3 src/tests/test_discovery_review.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
REPO = Path(__file__).resolve().parents[2]


def _review(stance: dict, areas=None, supported=True) -> dict:
    data = {
        "study_type": "Randomized Controlled Trial", "evidence_level": 4,
        "primary_findings": "From the abstract.", "main_limitations": ["Abstract only."],
        "open_questions": [],
        "claims": [{"text": "PRP improved WOMAC versus saline at 12 months.",
                    "supporting_data": "WOMAC difference reported in the abstract." if supported else "",
                    "evidence_level": 4, "needs_full_text_confirmation": True}],
        **stance,
    }
    if areas is not None:
        data["areas"] = areas
    return data


def main() -> int:
    prev = os.environ.get("KRA_ROOT")
    with tempfile.TemporaryDirectory() as d:
        os.environ["KRA_ROOT"] = d
        # Never write into a real Obsidian vault configured in the shell (KRA_OBSIDIAN_DIR).
        os.environ.pop("KRA_OBSIDIAN_DIR", None)
        root = Path(d)
        (root / "benchmark" / "gold_standard").mkdir(parents=True)
        shutil.copy(REPO / "benchmark" / "gold_standard" / "dataset.json",
                    root / "benchmark" / "gold_standard" / "dataset.json")
        reviews = root / "runs" / "manual" / "reviews"
        reviews.mkdir(parents=True)
        shutil.copy(REPO / "runs" / "manual" / "reviews" / "reviews.json", reviews / "reviews.json")

        from application.use_cases import discovery_review as dr
        from application.use_cases.consolidate_knowledge import consolidate_topic_knowledge
        from application.use_cases.literature_discovery import known_identifiers, save_batch
        from core.models import DiscoveryBatch, Paper

        def cand(pmid, doi=None):
            return Paper(paper_id=f"PMID-{pmid}", title=f"Paper {pmid}", pmid=pmid, doi=doi,
                         year=2026, abstract=f"Real abstract {pmid}.", study_type="Randomized Controlled Trial",
                         status="discovered", topics=["PRP"])

        save_batch(DiscoveryBatch(batch_id="DISC-2026-12", month="2026-12", window_start="2026-11-08",
                                  window_end="2026-12-08", queries={"PRP": {}},
                                  papers=[cand("1", "10.9/one"), cand("2"), cand("3"), cand("4")]))
        save_batch(DiscoveryBatch(batch_id="DISC-2026-11", month="2026-11", papers=[cand("9")]))

        # Cross-month dedup: other batches count as known, the month itself does not.
        known = known_identifiers(exclude_month="2026-12")
        assert "9" in known and "1" not in known

        # 1) Packages: one per pending candidate, with abstract + the topic's current knowledge.
        assert [p.paper_id for p in dr.pending_candidates("2026-12")] == ["PMID-1", "PMID-2", "PMID-3", "PMID-4"]
        folder, ids = dr.emit_discovery_packages("2026-12")
        assert ids == ["PMID-1", "PMID-2", "PMID-3", "PMID-4"]
        prompt = (folder / "PMID-1" / "prompt.md").read_text(encoding="utf-8")
        for s in ["Real abstract 1.", "## Current knowledge — PRP", "Claims already consolidated",
                  "`areas`", "needs_full_text_confirmation=true"]:
            assert s in prompt, f"missing in package: {s}"
        assert "areas" in json.loads((folder / "PMID-1" / "schema.json").read_text(encoding="utf-8"))

        # 2) The engine answers: reinforcing (1), off-topic (2), untraceable (3); 4 stays pending.
        (reviews / "PMID-1.json").write_text(json.dumps(_review({"reinforces_existing": "Supports PRP benefit."})))
        (reviews / "PMID-2.json").write_text(json.dumps(_review({"reinforces_existing": "x"}, areas=[])))
        (reviews / "PMID-3.json").write_text(json.dumps(_review({"contradicts_existing": "Is PRP better?"},
                                                                supported=False)))
        assert dr.review_status("2026-12") == {"candidates": 4, "reviewed": 3, "pending": 1, "off_topic": 1}
        assert [p.paper_id for p, _ in dr.discovered_reviews_for("PRP")] == ["PMID-1", "PMID-3"]
        assert dr.discovered_reviews_for("Mesenchymal Stem Cells") == []

        # Per-area stance: one paper contradicting PRP but supporting MSC.
        from application.use_cases.discovery_review import _stance_for
        base = dr._try_review(dr._provider(), cand("1"))
        raw = {"by_area": {"Mesenchymal Stem Cells": {"reinforces_existing": "MSC pain benefit",
                                                       "contradicts_existing": None}}}
        msc = _stance_for(base.model_copy(update={"contradicts_existing": "PRP no better"}), raw,
                          "Mesenchymal Stem Cells")
        assert msc.reinforces_existing == "MSC pain benefit" and msc.contradicts_existing is None
        assert _stance_for(base, raw, "PRP") is base

        # 3) Human approval first: a stance-taking discovery waits until it is approved.
        from application.use_cases import approvals as ap
        before = consolidate_topic_knowledge("PRP", when="2026-12-08")
        assert {"PMID-1", "PMID-3"} <= set(before.awaiting_approval)
        assert not any(x.get("produced_by") == "manual:discovery" for x in
                       (json.loads(l) for l in (root / "knowledge" / "ledger.jsonl").read_text().splitlines()))
        assert [p_.paper.paper_id for p_ in ap.pending()] == ["PMID-1", "PMID-3"]  # off-topic PMID-2 needs none
        note = ap.write_note()  # the Obsidian note with Aprobar / Rechazar boxes
        text = note.read_text(encoding="utf-8")
        assert "- [ ] Aprobar `PMID-1`" in text and "- [ ] Rechazar `PMID-3`" in text
        # The person ticks the boxes in Obsidian; KRA reads them back (rewriting keeps them).
        note.write_text(text.replace("- [ ] Aprobar `PMID-1`", "- [x] Aprobar `PMID-1`")
                            .replace("- [ ] Aprobar `PMID-3`", "- [x] Aprobar `PMID-3`"), encoding="utf-8")
        ap.write_note()
        assert ap.is_approved("PMID-1") and ap.is_approved("PMID-3") and ap.pending() == []
        assert ap.load_decisions()["PMID-1"]["by"] == "obsidian"
        assert ap.read_note_decisions("- [x] Aprobar `PMID-9`\n- [x] Rechazar `PMID-9`") == {"PMID-9": "rejected"}

        # Consolidation: gold first, then the approved discovery; gates still apply.
        run = consolidate_topic_knowledge("PRP", when="2026-12-08")
        assert run.changed and "PMID-3" in run.skipped_gate and run.awaiting_approval == []
        ledger = [json.loads(x) for x in (root / "knowledge" / "ledger.jsonl").read_text().splitlines()]
        disc = [x for x in ledger if x.get("produced_by") == "manual:discovery"]
        assert len(disc) == 1 and disc[0]["evidence"] == ["10.9/one"], disc
        assert disc[0]["impact"] == "Reinforcement"
        assert not any("PMID-2" in json.dumps(x) for x in ledger)  # off-topic never reaches a topic

        ap.record(["PMID-4"], ap.REJECTED, by="test")
        (reviews / "PMID-4.json").write_text(json.dumps(_review({"contradicts_existing": "Rejected claim"})))
        rej = consolidate_topic_knowledge("PRP", when="2026-12-08")
        assert "PMID-4" in rej.awaiting_approval and not rej.changed

        # Idempotent: nothing new on a re-run.
        again = consolidate_topic_knowledge("PRP", when="2026-12-08")
        assert not again.changed and again.ledger_ids == []

        # Spanish views show the study behind each id (title, design, year, link), in Spanish.
        from application.use_cases.executive_report import generate_executive_report
        from infrastructure.renderers.topic_renderer import render_topic_es
        from infrastructure.repositories.evidence_catalog import EvidenceCatalog
        from infrastructure.repositories.knowledge_store import KnowledgeStore

        catalog = EvidenceCatalog()
        assert catalog.format_es("10.9/one") == \
            "*Paper 1* (Ensayo controlado aleatorizado, 2026) · [10.9/one](https://doi.org/10.9/one)"
        assert catalog.format_es("10.0/unknown") == "`10.0/unknown`"
        view = render_topic_es(KnowledgeStore().load_topic("TOPIC-PRP"), catalog)
        for s in ["## Estudios", "[[Estudios/10.9_one|Paper 1]] (Ensayo controlado aleatorizado, 2026)",
                  "Refuerzo", "Contradicción", "Estado: **"]:
            assert s in view, f"missing in topic view: {s}"
        report = generate_executive_report("2026-12", out_dir=root / "tmp-report").read_text(encoding="utf-8")
        for s in ["**Refuerzo** — la nueva evidencia refuerza", "  - Estudio: *Paper 1*", "### PRP (plasma rico en plaquetas)"]:
            assert s in report, f"missing in report: {s}"

        # The Personal Insight cites the studies behind each change (no profile: neutral).
        from application.use_cases.personal_insights import generate_personal_insights
        ins = generate_personal_insights("2026-12", out_dir=root / "tmp-insight").read_text(encoding="utf-8")
        for s_ in ["### 1. PRP (plasma rico en plaquetas)", "✅ Lo refuerza: [[Estudios/10.9_one|Paper 1]]", "**Lectura prudente:**",
                   "no diagnostica, no prescribe"]:
            assert s_ in ins, f"missing in insight: {s_}"

        # Specialist visit sheet: strongest studies, questions, room for notes; stays local.
        from application.use_cases.specialist_sheet import consult_texts, generate_specialist_sheet
        sheet = generate_specialist_sheet(month="2026-12", out_dir=root / "tmp-sheet").read_text(encoding="utf-8")
        for s_ in ["# Hoja para tu consulta", "## 1. PRP (plasma rico en plaquetas)", "### Lo que dicen los estudios más sólidos",
                   "[[Estudios/10.9_one|Paper 1]]", "### Preguntas y puntos para tu especialista", "### Notas de la consulta",
                   "no diagnostica, no prescribe"]:
            assert s_ in sheet, f"missing in sheet: {s_}"
        assert "From the abstract." in consult_texts()  # findings are registered for translation

        # Evidence Timeline: chart + table from the Ledger; wikilink pipes escaped in the table.
        from infrastructure.renderers.topic_renderer import render_timeline_es
        tl = "\n".join(render_timeline_es("PRP", [
            {"from_version": 1, "to_version": 2, "date": "2026-07-11", "impact": "New", "evidence": ["10.9/one"],
             "confidence_before": 0.5, "confidence_after": 0.6},
            {"from_version": 2, "to_version": 3, "date": "2026-12-08", "impact": "Recalibration", "evidence": [],
             "confidence_before": 0.6, "confidence_after": 0.55}], catalog))
        for s_ in ["xychart-beta", 'x-axis ["v1", "v2", "v3"]', "line [0.50, 0.60, 0.55]",
                   "[[Estudios/10.9_one\\|Paper 1]]", "| v3 | 2026-12-08 | Recalibración | — (ajuste de método) | 0,60 → 0,55 |"]:
            assert s_ in tl, f"missing in timeline: {s_}"

        # One Obsidian note per study, linked to its topics and to the Deltas it caused.
        from application.use_cases.study_notes import write_study_notes
        notes = {p_.name: p_.read_text(encoding="utf-8") for p_ in write_study_notes()}
        one = notes["10.9_one.md"]
        for s_ in ['aliases: ["Paper 1"]', "# Paper 1", "[[TOPIC-PRP|PRP (plasma rico en plaquetas)]] — lo apoya",
                   "**Refuerzo** (confianza", "**Peso de calidad en KRA:** 0,75 (nivel de evidencia 4)"]:
            assert s_ in one, f"missing in study note: {s_}"

        # Canonical texts: registered as pending, then shown in Spanish once translated.
        from infrastructure.repositories.text_translations import add_pending, view_texts
        texts = view_texts()
        q = KnowledgeStore().load_topic("TOPIC-PRP").controversies[0].question
        assert q in texts and add_pending(texts) == len(texts) and add_pending(texts) == 0
        tf = root / "knowledge" / "translations.es.json"
        data = json.loads(tf.read_text(encoding="utf-8"))
        data["items"][q] = "Pregunta en español"
        tf.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        assert "### Pregunta en español" in render_topic_es(KnowledgeStore().load_topic("TOPIC-PRP"), EvidenceCatalog())

        # 4) The package context now includes the discovered claim (the topic evolved).
        ctx = dr.topic_context(["PRP"])
        assert "[10.9/one]" in ctx and "Open controversies" in ctx

        # A human later rejects already-consolidated evidence: it is withdrawn, history kept.
        from application.use_cases.recalibrate import recalibrate_topics
        n_ledger = len((root / "knowledge" / "ledger.jsonl").read_text().splitlines())
        ap.record(["PMID-1"], ap.REJECTED, by="test", note="on reflection, too weak")
        res = {r.topic_id: r for r in recalibrate_topics(apply=True, when="2026-12-09")}["TOPIC-PRP"]
        assert res.changed and res.withdrawn == ["10.9/one"]
        t_after = KnowledgeStore().load_topic("TOPIC-PRP")
        assert "10.9/one" not in t_after.supporting_evidence
        lines = (root / "knowledge" / "ledger.jsonl").read_text().splitlines()
        assert len(lines) == n_ledger + 1  # earlier Deltas untouched, one new Recalibration
        assert "withdrawn after human review (10.9/one)" in json.loads(lines[-1])["what_changed"]
        assert all(not r.changed for r in recalibrate_topics(apply=True))  # idempotent

        # 5) ResearchRun Phase 0: recorded when given; a failure never blocks the run.
        from application.research_run import ResearchRun
        from application.use_cases.consolidate_knowledge import ConsolidationRun

        def ok(area):
            return ConsolidationRun(topic_id="T", area=area, reviewed=0, confidence_before=0.5,
                                    confidence_after=0.5, version=1)

        stub = lambda month, **_: root / f"{month}.md"  # noqa: E731
        when = datetime(2026, 12, 8)
        m = ResearchRun(ok, report_fn=stub, insight_fn=stub, now=when,
                        discover_fn=lambda month: {"papers": 2, "trials": 3, "packages": 1, "errors": []}
                        ).run(["PRP"])
        assert m["status"] == "completed" and m["discovery"]["papers"] == 2

        def boom(month):
            raise RuntimeError("no network")

        m2 = ResearchRun(ok, report_fn=stub, insight_fn=stub, now=when, discover_fn=boom).run(["PRP"])
        assert m2["status"] == "completed" and "no network" in m2["discovery"]["error"]
        m3 = ResearchRun(ok, report_fn=stub, insight_fn=stub, now=when).run(["PRP"])
        assert "discovery" not in m3  # offline by default (tests, --no-discover)
        metrics = json.loads((root / "runs" / "2026-12" / m["run_id"] / "metrics.json").read_text())
        assert metrics["discovery"] == {"papers": 2, "trials": 3, "packages": 1}

    if prev is None:
        os.environ.pop("KRA_ROOT", None)
    else:
        os.environ["KRA_ROOT"] = prev
    print("OK — discovery review test passed (packages + areas + gates + consolidation + Phase 0)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
