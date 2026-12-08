#!/usr/bin/env python3
"""Literature Discovery tests — PubMed / ClinicalTrials.gov adapters, batch, translations, view.

Fully offline: the adapters get injected fetchers that return fixture payloads, and the run
happens in a temporary KRA_ROOT. Run: python3 src/tests/test_discovery.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ESEARCH = json.dumps({"esearchresult": {"idlist": ["111", "222", "333"]}})
EFETCH = """<?xml version="1.0"?>
<PubmedArticleSet>
 <PubmedArticle>
  <MedlineCitation><PMID>111</PMID><Article>
   <Journal><JournalIssue><PubDate><Year>2026</Year></PubDate></JournalIssue><Title>Am J Sports Med</Title></Journal>
   <ArticleTitle>PRP versus saline for knee <i>osteoarthritis</i>: a meta-analysis.</ArticleTitle>
   <Abstract><AbstractText Label="BACKGROUND">Context.</AbstractText><AbstractText Label="RESULTS">No difference.</AbstractText></Abstract>
   <AuthorList><Author><LastName>Doe</LastName><Initials>J</Initials></Author></AuthorList>
   <PublicationTypeList><PublicationType>Journal Article</PublicationType></PublicationTypeList>
  </Article></MedlineCitation>
  <PubmedData><ArticleIdList><ArticleId IdType="doi">10.9/new</ArticleId></ArticleIdList></PubmedData>
 </PubmedArticle>
 <PubmedArticle>
  <MedlineCitation><PMID>222</PMID><Article>
   <Journal><JournalIssue><PubDate><MedlineDate>2025 Nov-Dec</MedlineDate></PubDate></JournalIssue><Title>JOCA</Title></Journal>
   <ArticleTitle>Already known trial</ArticleTitle>
   <PublicationTypeList><PublicationType>Randomized Controlled Trial</PublicationType></PublicationTypeList>
  </Article></MedlineCitation>
  <PubmedData><ArticleIdList><ArticleId IdType="doi">10.9/KNOWN</ArticleId></ArticleIdList></PubmedData>
 </PubmedArticle>
 <PubmedArticle>
  <MedlineCitation><PMID>333</PMID><Article>
   <Journal><JournalIssue><PubDate><Year>2026</Year></PubDate></JournalIssue><Title>Knee</Title></Journal>
   <ArticleTitle>Exercise for early knee OA</ArticleTitle>
   <PublicationTypeList><PublicationType>Randomized Controlled Trial</PublicationType></PublicationTypeList>
  </Article></MedlineCitation>
 </PubmedArticle>
</PubmedArticleSet>"""


def _study(nct, title, posted, countries=("Spain", "Wakanda"), phases=("PHASE2",)):
    return {"protocolSection": {
        "identificationModule": {"nctId": nct, "briefTitle": title},
        "statusModule": {"overallStatus": "RECRUITING", "studyFirstPostDateStruct": {"date": posted},
                         "startDateStruct": {"date": "2026-01"}},
        "designModule": {"phases": list(phases), "studyType": "INTERVENTIONAL",
                         "enrollmentInfo": {"count": 80}},
        "conditionsModule": {"conditions": ["Knee Osteoarthritis"]},
        "armsInterventionsModule": {"interventions": [{"name": "PRP", "type": "BIOLOGICAL"}]},
        "contactsLocationsModule": {"locations": [{"country": c} for c in countries]},
        "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Uni"}},
        "descriptionModule": {"briefSummary": "  The goal is   to compare PRP. "},
    }}


TRIALS = json.dumps({"studies": [_study("NCT001", "PRP trial", "2026-11-20"),
                                 _study("NCT002", "Old trial", "2024-01-01", countries=(), phases=("NA",)),
                                 {"protocolSection": {}}]})


def pubmed_fetch(url, params):
    assert "NOT (animals[mh] NOT humans[mh])" in params.get("term", "x NOT (animals[mh] NOT humans[mh])")
    return ESEARCH if url.endswith("esearch.fcgi") else EFETCH


def trials_fetch(url, params):
    assert params["filter.overallStatus"] == "RECRUITING,NOT_YET_RECRUITING"
    return TRIALS


def failing_fetch(url, params):
    raise RuntimeError("network down")


def main() -> int:
    prev = os.environ.get("KRA_ROOT")
    with tempfile.TemporaryDirectory() as d:
        os.environ["KRA_ROOT"] = d
        # Never write into a real Obsidian vault configured in the shell (KRA_OBSIDIAN_DIR).
        os.environ.pop("KRA_OBSIDIAN_DIR", None)
        root = Path(d)
        (root / "sources").mkdir()
        (root / "sources" / "topic_queries.json").write_text(json.dumps({"areas": {
            "PRP": {"pubmed": "knee AND prp", "high_evidence_only": True,
                    "trials": {"condition": "knee osteoarthritis", "intervention": "prp"}},
            "Early Knee Osteoarthritis": {"pubmed": "early oa", "high_evidence_only": False,
                                          "trials": {"condition": "early oa", "term": "knee"}},
        }}), encoding="utf-8")
        (root / "papers").mkdir()
        (root / "papers" / "registry.json").write_text(json.dumps({"papers": [
            {"paper_id": "PAPER-1", "doi": "10.9/known", "pmid": None}]}), encoding="utf-8")

        from application.use_cases import literature_discovery as ld
        from infrastructure.renderers.discovery_renderer import render_discovery_es
        from infrastructure.sources.clinicaltrials import ClinicalTrialsGovSearcher
        from infrastructure.sources.pubmed import PubMedSearcher, parse_efetch

        # 1) Adapter parsing: real fields only, inline tags flattened, labelled abstract,
        #    study design from publication type or (if not indexed yet) the title.
        ps = {p.pmid: p for p in parse_efetch(EFETCH, "PRP")}
        p1 = ps["111"]
        assert p1.title == "PRP versus saline for knee osteoarthritis: a meta-analysis.", p1.title
        assert p1.doi == "10.9/new" and p1.year == 2026 and p1.journal == "Am J Sports Med"
        assert p1.abstract == "BACKGROUND: Context.\nRESULTS: No difference."
        assert p1.study_type == "Meta-analysis" and p1.status == "discovered"
        assert ps["222"].year == 2025 and ps["222"].study_type == "Randomized Controlled Trial"
        searcher = PubMedSearcher(fetch=pubmed_fetch, pause_s=0)
        assert "meta-analysis[pt]" in searcher.build_term("q") and "meta-analysis[pt]" not in \
            searcher.build_term("q", high_evidence_only=False)

        # 2) A full discovery: known papers skipped, cross-area duplicates merged.
        batch = ld.discover("2026-12", days=30, literature=searcher,
                            trials=ClinicalTrialsGovSearcher(fetch=trials_fetch),
                            today=date(2026, 12, 8))
        assert batch.batch_id == "DISC-2026-12" and batch.window_start == "2026-11-08"
        assert {p.pmid for p in batch.papers} == {"111", "333"}, batch.papers
        assert batch.already_known == ["222"]
        assert all(p.topics == ["PRP", "Early Knee Osteoarthritis"] for p in batch.papers)
        assert [t.nct_id for t in batch.trials] == ["NCT001", "NCT002"]
        assert batch.trials[0].topics == ["PRP", "Early Knee Osteoarthritis"]
        assert batch.trials[0].brief_summary == "The goal is to compare PRP."
        assert batch.trials[0].interventions == ["PRP (BIOLOGICAL)"]
        assert not batch.errors

        bdir = root / "sources" / "discovery" / "2026-12"
        assert ld.load_batch("2026-12") == batch
        tr = json.loads((bdir / "translations.es.json").read_text(encoding="utf-8"))
        assert set(tr["items"]) == {"PMID-111", "PMID-333", "NCT001", "NCT002"}
        assert ld.pending_translations("2026-12") == (6, 6)

        # 3) Spanish view: labels translated, untranslated free text flagged, safety notice.
        text = render_discovery_es(batch, ld.load_translations("2026-12"))
        for s in ["# Novedades de la investigación — 2026-12", "Esto son candidatos, no conocimiento",
                  "Reclutando", "Fase 2", "Sin fase", "España, Wakanda", "PRP (biológico)",
                  "pendiente de traducir", "Metaanálisis ★★★★★", "🆕",
                  "https://clinicaltrials.gov/study/NCT001", "https://pubmed.ncbi.nlm.nih.gov/111/",
                  "no diagnostica, no prescribe"]:
            assert s in text, f"missing in digest: {s}"
        assert text.count(" 🆕\n") == 1  # only the trial first posted inside the window

        # 4) Spanish Translations: used when present, original kept; survive a re-run.
        tr["items"]["NCT001"]["title_es"] = "Ensayo de PRP"
        tr["items"]["NCT001"]["summary_es"] = "El objetivo es comparar el PRP."
        (bdir / "translations.es.json").write_text(json.dumps(tr, ensure_ascii=False), encoding="utf-8")
        out = ld.render_discovery_report("2026-12")
        text = out.read_text(encoding="utf-8")
        assert "#### Ensayo de PRP 🆕" in text and "_Título original: PRP trial_" in text
        assert "El objetivo es comparar el PRP." in text
        ld.discover("2026-12", literature=searcher, trials=ClinicalTrialsGovSearcher(fetch=trials_fetch),
                    today=date(2026, 12, 8))
        assert ld.load_translations("2026-12")["NCT001"]["title_es"] == "Ensayo de PRP"
        assert ld.pending_translations("2026-12") == (4, 6)

        # 5) Executive Report gets a trials section from the batch.
        from application.use_cases.executive_report import _trials_section
        sec = "\n".join(_trials_section("2026-12"))
        assert "## Ensayos clínicos que reclutan" in sec and "Ensayo de PRP" in sec
        assert "NCT002" not in sec  # not new in the window
        assert _trials_section("1999-01") == []

        # 6) A failing source is recorded, never fatal.
        b2 = ld.discover("2026-11", literature=PubMedSearcher(fetch=failing_fetch, pause_s=0),
                         trials=ClinicalTrialsGovSearcher(fetch=failing_fetch), today=date(2026, 11, 30))
        assert len(b2.errors) == 4 and not b2.papers and not b2.trials
        assert "Incidencias de las fuentes" in render_discovery_es(b2)
        # ...and a failing re-run of a month keeps what that month already found.
        b3 = ld.discover("2026-12", literature=PubMedSearcher(fetch=failing_fetch, pause_s=0),
                         trials=ClinicalTrialsGovSearcher(fetch=failing_fetch), today=date(2026, 12, 9))
        assert len(b3.errors) == 4
        assert {p.pmid for p in b3.papers} == {"111", "333"} and len(b3.trials) == 2
        assert ld.load_batch("2026-12").papers == b3.papers
        assert ld.load_translations("2026-12")["NCT001"]["title_es"] == "Ensayo de PRP"

        # 7) Unknown areas are rejected clearly.
        try:
            ld.load_topic_queries(["Nope"])
            raise AssertionError("expected ValueError")
        except ValueError as e:
            assert "Nope" in str(e)

    if prev is None:
        os.environ.pop("KRA_ROOT", None)
    else:
        os.environ["KRA_ROOT"] = prev
    print("OK — discovery test passed (adapters + batch + dedup + translations + Spanish view + report)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
