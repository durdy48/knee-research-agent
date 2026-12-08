"""Recalibrate Living Topics after a Confidence Model revision (ADR-0002).

Replays each Topic's evidence history — the Knowledge Deltas in the Ledger, in order — with
the current model (quality-weighted steps + contested ceiling) and, when the result differs
from the stored confidence, records the difference as a *Recalibration* Knowledge Delta:
new Topic Version, Evidence Snapshot of the previous one, nothing erased (Golden Rule 7).

Dry-run by default (``apply=False``) so a human can see the before/after first.
Idempotent: once recalibrated, replay == stored confidence and nothing happens.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date as _date
from typing import Dict, List, Optional

from core.confidence import MODEL_VERSION, evidence_weight, replay
from core.knowledge_engine import recalibrate
from core.models import Impact, KnowledgeDelta, Paper, PaperReview
from core.storage import paths

TOLERANCE = 0.005


@dataclass
class Recalibration:
    topic_id: str
    before: float
    after: float
    events: int
    changed: bool = False
    ledger_id: Optional[str] = None
    weights: List[str] = field(default_factory=list)


def _ledger() -> List[dict]:
    f = paths.ledger_file()
    if not f.is_file():
        return []
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]


def reviews_by_label() -> Dict[str, PaperReview]:
    """Every validated review KRA holds, keyed by its evidence label (DOI / PMID, lowercase)."""
    from application.use_cases.discovery_review import _try_review, all_batches
    from benchmark import load_dataset
    from infrastructure.ai import ManualAIProvider

    provider = ManualAIProvider(paths.runs_dir() / "manual" / "reviews")
    out: Dict[str, PaperReview] = {}

    def put(paper: Paper) -> None:
        r = _try_review(provider, paper)
        if r is not None:
            for key in (paper.doi, paper.pmid):
                if key:
                    out.setdefault(str(key).lower(), r)

    for e in load_dataset(name="gold-standard").curated():
        put(Paper(paper_id=e.gold_id, title=e.title, doi=e.doi, pmid=e.pmid, year=e.year,
                  study_type=e.study_type, topics=[e.area]))
    for batch in all_batches():
        for p in batch.papers:
            put(p)
    return out


def recalibrate_topics(*, apply: bool = False, when: Optional[str] = None) -> List[Recalibration]:
    from infrastructure.repositories.knowledge_store import KnowledgeStore

    when = when or _date.today().isoformat()
    store = KnowledgeStore()
    reviews = reviews_by_label()
    ledger = _ledger()
    results: List[Recalibration] = []
    for topic_dir in sorted(paths.knowledge_en_dir().iterdir()) if paths.knowledge_en_dir().is_dir() else []:
        topic = store.load_topic(topic_dir.name)
        if topic is None:
            continue
        events, notes = [], []
        for d in ledger:
            if d.get("topic_id") != topic.topic_id or d.get("impact") in (
                    Impact.recalibration.value, Impact.irrelevant.value):
                continue
            pairs = [evidence_weight(reviews.get(str(ev).lower())) for ev in d.get("evidence", [])]
            w = round(sum(p[0] for p in pairs) / len(pairs), 4) if pairs else 1.0
            events.append((Impact(d["impact"]), w, max(1, len(pairs))))
            notes.append(f"{d.get('impact')} {', '.join(d.get('evidence', []))} w={w}")
        target = replay(events)
        rec = Recalibration(topic.topic_id, topic.confidence, target, len(events), weights=notes)
        rec.changed = abs(target - topic.confidence) >= TOLERANCE
        if rec.changed and apply:
            from_version = topic.version
            summary = (f"CONFIDENCE_MODEL v{MODEL_VERSION} replayed over {len(events)} evidence "
                       f"event(s): {'; '.join(notes)}")
            event = recalibrate(topic, target, summary=summary, when=when)
            topic.version = from_version + 1
            store.save_topic(topic)
            rec.ledger_id = store.append_delta(KnowledgeDelta(
                delta_id=f"{topic.topic_id}-v{topic.version}", topic_id=topic.topic_id, date=when,
                impact=Impact.recalibration,
                what_changed=f"confidence recalibrated (CONFIDENCE_MODEL v{MODEL_VERSION}, no new evidence)",
                why=summary, evidence=[], confidence_before=event.confidence_before,
                confidence_after=event.confidence_after, from_version=from_version,
                to_version=topic.version, produced_by=f"confidence-model:v{MODEL_VERSION}",
            ))
        results.append(rec)
    return results
