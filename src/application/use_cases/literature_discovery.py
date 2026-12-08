"""Literature Discovery — collect new Candidate Papers and recruiting Clinical Trials.

Role: Literature Collector. For each clinical area it runs the Topic Query against PubMed
(``LiteratureSearcher``) and ClinicalTrials.gov (``TrialSearcher``), deduplicates across
areas, skips papers the system already knows (registry + Gold Standard) and records a
Discovery Batch under ``sources/discovery/YYYY-MM/``. It collects only: nothing it finds
becomes knowledge until it is reviewed, gated and consolidated (ADR-0001).

Patient-facing output: a Spanish digest at ``reports/YYYY-MM-descubrimientos.md``. Titles and
summaries are shown in Spanish when ``translations.es.json`` has a Spanish Translation;
otherwise the English original is shown and flagged (never machine-invented here).
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from core.models import ClinicalTrial, DiscoveryBatch, Paper
from core.ports.services import LiteratureSearcher, TrialSearcher
from core.storage import paths, registry

TRANSLATIONS_FILE = "translations.es.json"
BATCH_FILE = "discovery.json"


# ---------------------------------------------------------------- inputs

def load_topic_queries(areas: Optional[Iterable[str]] = None) -> Dict[str, dict]:
    data = json.loads(paths.topic_queries_file().read_text(encoding="utf-8"))
    all_areas: Dict[str, dict] = data.get("areas", {})
    if not areas:
        return all_areas
    wanted = list(areas)
    unknown = [a for a in wanted if a not in all_areas]
    if unknown:
        raise ValueError(f"no Topic Query for: {', '.join(unknown)} "
                         f"(known: {', '.join(all_areas)})")
    return {a: all_areas[a] for a in wanted}


def known_identifiers(exclude_month: Optional[str] = None) -> set:
    """PMIDs and DOIs the system already holds (registry, Gold Standard, other batches)."""
    ids: set = set()
    root = paths.root() / "sources" / "discovery"
    if root.is_dir():
        for f in root.glob("*/" + BATCH_FILE):
            if f.parent.name == exclude_month:
                continue
            for p in json.loads(f.read_text(encoding="utf-8")).get("papers", []):
                ids.update(str(x).lower() for x in (p.get("pmid"), p.get("doi")) if x)
    try:
        for p in registry.load().get("papers", []):
            ids.update(x.lower() for x in (p.get("pmid"), p.get("doi")) if x)
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    gold = paths.root() / "benchmark" / "gold_standard" / "dataset.json"
    if gold.is_file():
        for e in json.loads(gold.read_text(encoding="utf-8")).get("entries", []):
            ids.update(str(x).lower() for x in (e.get("pmid"), e.get("doi")) if x)
    return ids


# ---------------------------------------------------------------- discovery

def _merge_papers(found: List[Paper], into: Dict[str, Paper]) -> None:
    for p in found:
        key = p.pmid or p.doi or p.paper_id
        if key in into:
            prev = into[key]
            into[key] = prev.model_copy(update={"topics": prev.topics + [t for t in p.topics if t not in prev.topics]})
        else:
            into[key] = p


def _merge_trials(found: List[ClinicalTrial], into: Dict[str, ClinicalTrial]) -> None:
    for t in found:
        if t.nct_id in into:
            prev = into[t.nct_id]
            into[t.nct_id] = prev.model_copy(update={"topics": prev.topics + [x for x in t.topics if x not in prev.topics]})
        else:
            into[t.nct_id] = t


def discover(month: str, *, days: int = 30, areas: Optional[Iterable[str]] = None,
             literature: Optional[LiteratureSearcher] = None,
             trials: Optional[TrialSearcher] = None,
             today: Optional[date] = None) -> DiscoveryBatch:
    """Query the sources for every area and persist the month's Discovery Batch."""
    if literature is None or trials is None:
        from infrastructure.sources import ClinicalTrialsGovSearcher, PubMedSearcher
        literature = literature or PubMedSearcher(days=days)
        trials = trials or ClinicalTrialsGovSearcher()

    queries = load_topic_queries(areas)
    known = known_identifiers(exclude_month=month)
    papers: Dict[str, Paper] = {}
    found_trials: Dict[str, ClinicalTrial] = {}
    skipped: List[str] = []
    errors: List[str] = []

    for area, q in queries.items():
        if q.get("pubmed"):
            try:
                kwargs = {}
                if "high_evidence_only" in q and hasattr(literature, "high_evidence_only"):
                    kwargs["high_evidence_only"] = bool(q["high_evidence_only"])
                found = literature.search(area, q["pubmed"], **kwargs)
                fresh = []
                for p in found:
                    ids = {x.lower() for x in (p.pmid, p.doi) if x}
                    if ids & known:
                        skipped.append(p.pmid or p.doi or p.paper_id)
                    else:
                        fresh.append(p)
                _merge_papers(fresh, papers)
            except Exception as e:  # a failing source must not abort the whole discovery
                errors.append(f"PubMed [{area}]: {e}")
        tq = q.get("trials")
        if tq:
            try:
                _merge_trials(trials.search_trials(area, tq.get("condition", ""), tq.get("intervention", ""),
                                                   tq.get("term", "")),
                              found_trials)
            except Exception as e:
                errors.append(f"ClinicalTrials.gov [{area}]: {e}")

    # Re-running a month never loses what it already found: a failing source (no network,
    # a blocked host) would otherwise overwrite the batch with an empty one, and the reviews
    # and human decisions keyed on its papers would silently drop out of the knowledge.
    previous = load_batch(month)
    if previous is not None:
        merged: Dict[str, Paper] = {}
        _merge_papers(previous.papers, merged)
        _merge_papers(list(papers.values()), merged)
        papers = merged
        for t in previous.trials:  # fresh trial data (status) wins; vanished ones are kept
            found_trials.setdefault(t.nct_id, t)

    end = today or date.today()
    batch = DiscoveryBatch(
        batch_id=f"DISC-{month}",
        month=month,
        generated=datetime.now().isoformat(timespec="seconds"),
        window_start=(end - timedelta(days=days)).isoformat(),
        window_end=end.isoformat(),
        sources=["PubMed (NCBI E-utilities)", "ClinicalTrials.gov (API v2)"],
        queries=queries,
        papers=list(papers.values()),
        trials=list(found_trials.values()),
        already_known=sorted(set(skipped)),
        errors=errors,
    )
    save_batch(batch)
    return batch


# ---------------------------------------------------------------- persistence

def save_batch(batch: DiscoveryBatch) -> Path:
    d = paths.ensure(paths.discovery_dir(batch.month))
    out = d / BATCH_FILE
    out.write_text(batch.model_dump_json(indent=2), encoding="utf-8")
    _update_translation_skeleton(batch, d / TRANSLATIONS_FILE)
    return out


def load_batch(month: str) -> Optional[DiscoveryBatch]:
    f = paths.discovery_dir(month) / BATCH_FILE
    if not f.is_file():
        return None
    return DiscoveryBatch.model_validate_json(f.read_text(encoding="utf-8"))


def load_translations(month: str) -> Dict[str, dict]:
    f = paths.discovery_dir(month) / TRANSLATIONS_FILE
    if not f.is_file():
        return {}
    data = json.loads(f.read_text(encoding="utf-8"))
    return data.get("items", {})


def _update_translation_skeleton(batch: DiscoveryBatch, f: Path) -> None:
    """One entry per item in the batch (English source + Spanish slot).

    Existing Spanish Translations are kept when their English source is unchanged; entries
    for items no longer in the batch are dropped.
    """
    data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    old: Dict[str, dict] = data.get("items", {})
    items: Dict[str, dict] = {}

    def keep(key: str, entry: dict) -> dict:
        prev = old.get(key, {})
        for field in ("title", "summary"):
            if f"{field}_en" in entry and prev.get(f"{field}_en") == entry[f"{field}_en"]:
                entry[f"{field}_es"] = prev.get(f"{field}_es", "")
        return entry

    for p in batch.papers:
        items[p.paper_id] = keep(p.paper_id, {"title_en": p.title, "title_es": ""})
    for t in batch.trials:
        items[t.nct_id] = keep(t.nct_id, {"title_en": t.title, "title_es": "",
                                          "summary_en": t.brief_summary, "summary_es": ""})
    out = {
        "_instructions": (
            "Spanish Translations for the patient-facing digest. Fill every *_es field with a "
            "FAITHFUL Spanish translation of the matching *_en text: do not summarise, add, "
            "omit or reinterpret; keep numbers, drug names and acronyms. Leave empty if unsure. "
            "Then run: ./kra discover --render-only"
        ),
        "month": batch.month,
        "items": items,
    }
    f.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


def pending_translations(month: str) -> Tuple[int, int]:
    """(missing, total) Spanish slots for the month's batch."""
    items = load_translations(month)
    total = missing = 0
    for v in items.values():
        for k in ("title_es", "summary_es"):
            if k in v:
                total += 1
                if not (v.get(k) or "").strip():
                    missing += 1
    return missing, total


# ---------------------------------------------------------------- patient-facing view

def render_discovery_report(month: str, *, out_dir: Optional[Path] = None) -> Optional[Path]:
    from infrastructure.renderers.discovery_renderer import render_discovery_es

    batch = load_batch(month)
    if batch is None:
        return None
    dest = paths.ensure(out_dir if out_dir is not None else paths.root() / "reports")
    out = dest / f"{month}-descubrimientos.md"
    out.write_text(render_discovery_es(batch, load_translations(month)), encoding="utf-8")
    return out
