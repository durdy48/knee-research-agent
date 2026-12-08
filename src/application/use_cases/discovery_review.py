"""From Candidate Paper to Evidence — review packages and validated reviews for discoveries.

Bridges Literature Discovery and Knowledge Consolidation without shortcuts (ADR-0001):

  Discovery Batch -> review package (real abstract + the topic's current knowledge)
                  -> engine fills runs/manual/reviews/PMID-<pmid>.json (manual provider)
                  -> Quality Gates -> Knowledge Consolidation (consolidate_knowledge)

The package carries the Living Topic's current claims and open controversies so the reviewer
can judge the stance (reinforces / contradicts / neither). The reviewer may also narrow the
clinical ``areas`` a paper bears on; ``[]`` marks it off-topic and it never reaches a topic.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from core.models import DiscoveryBatch, Paper, PaperReview
from core.storage import paths


def _reviews_dir() -> Path:
    return paths.runs_dir() / "manual" / "reviews"


def _provider(reviews_dir: Optional[Path] = None):
    from infrastructure.ai import ManualAIProvider

    return ManualAIProvider(reviews_dir or _reviews_dir())


def all_batches() -> List[DiscoveryBatch]:
    """Every recorded Discovery Batch, oldest month first."""
    root = paths.root() / "sources" / "discovery"
    if not root.is_dir():
        return []
    out = []
    for f in sorted(root.glob("*/discovery.json")):
        out.append(DiscoveryBatch.model_validate_json(f.read_text(encoding="utf-8")))
    return out


def _try_review(provider, paper: Paper) -> Optional[PaperReview]:
    from infrastructure.ai.manual import ReviewPendingError

    try:
        return provider.review(paper)
    except ReviewPendingError:
        return None


def pending_candidates(month: str, reviews_dir: Optional[Path] = None) -> List[Paper]:
    """Candidate Papers of the month's batch that have no review yet."""
    from application.use_cases.literature_discovery import load_batch

    batch = load_batch(month)
    if batch is None:
        return []
    provider = _provider(reviews_dir)
    return [p for p in batch.papers if _try_review(provider, p) is None]


def discovered_reviews_for(area: str, reviews_dir: Optional[Path] = None) -> List[Tuple[Paper, PaperReview]]:
    """Reviewed Candidate Papers (all months, chronological) that bear on ``area``."""
    provider = _provider(reviews_dir)
    out: List[Tuple[Paper, PaperReview]] = []
    seen: set = set()
    for batch in all_batches():
        for paper in sorted(batch.papers, key=lambda p: p.paper_id):
            if paper.paper_id in seen:
                continue
            # The review's areas (reviewer judgement) decide, not the area that found it.
            review = _try_review(provider, paper)
            if review is not None and area in review.clinical_topics:
                out.append((paper, _stance_for(review, provider.load_raw(paper.paper_id), area)))
                seen.add(paper.paper_id)
    return out


def _stance_for(review: PaperReview, raw: Optional[dict], area: str) -> PaperReview:
    """Apply a per-area stance (``by_area``) when one paper bears differently on two topics."""
    override = ((raw or {}).get("by_area") or {}).get(area)
    if not override:
        return review
    return review.model_copy(update={
        "reinforces_existing": override.get("reinforces_existing"),
        "contradicts_existing": override.get("contradicts_existing"),
    })


# ---------------------------------------------------------------- topic context

def _gold_reviews(area: str, provider) -> List[PaperReview]:
    from benchmark import load_dataset

    out = []
    for e in load_dataset(name="gold-standard").curated():
        if e.area != area:
            continue
        r = _try_review(provider, Paper(paper_id=e.gold_id, title=e.title, doi=e.doi, pmid=e.pmid,
                                        year=e.year, study_type=e.study_type, topics=[e.area]))
        if r is not None:
            out.append(r)
    return out


def topic_context(areas: Iterable[str], reviews_dir: Optional[Path] = None) -> str:
    """Markdown: what the knowledge base currently holds for each area (claims + controversies)."""
    from application.use_cases.consolidate_knowledge import area_to_topic_id
    from infrastructure.repositories.knowledge_store import KnowledgeStore

    provider = _provider(reviews_dir)
    store = KnowledgeStore()
    lines: List[str] = []
    for area in areas:
        tid = area_to_topic_id(area)
        topic = store.load_topic(tid)
        head = f"## Current knowledge — {area} ({tid}"
        head += f", v{topic.version}, confidence {topic.confidence:.2f})" if topic else ", not consolidated yet)"
        lines += [head, "", "Claims already consolidated (source in brackets):"]
        reviews = _gold_reviews(area, provider) + [r for _, r in discovered_reviews_for(area, reviews_dir)]
        claims = [(c.text, r.doi or r.pmid or r.paper_id) for r in reviews for c in r.claims if c.text]
        lines += [f"- {t} [{src}]" for t, src in claims[:20]] or ["- (none yet)"]
        if topic and topic.controversies:
            lines += ["", "Open controversies:"]
            lines += [f"- {c.question} (resolution: {c.resolution_level}; for: "
                      f"{len(c.supporting_studies)}, against: {len(c.contradicting_studies)})"
                      for c in topic.controversies]
        lines.append("")
    lines += [
        "## How to judge this paper against the knowledge above",
        "",
        "- `reinforces_existing`: the paper's OWN results support one of the claims above — say which.",
        "- `contradicts_existing`: its own results conflict with them (e.g. null vs favourable) — "
        "state the disputed claim as a question-like sentence.",
        "- Leave both null when it does neither (different question, protocol without results, "
        "narrative or bibliometric review, methods paper).",
        "- `areas`: only the clinical areas whose claims its results bear on; `[]` if off-topic "
        "(not the knee, not these topics, animal/laboratory only, protocol without results).",
        "- `by_area` (optional): when the paper bears DIFFERENTLY on two areas (e.g. contradicts "
        "one, supports another), give the stance per area: "
        "{\"<area>\": {\"reinforces_existing\": ..., \"contradicts_existing\": ...}}. It "
        "overrides the top-level stance for that area.",
        "- Abstract only: set needs_full_text_confirmation=true on every claim; never add numbers "
        "that are not in the abstract.",
    ]
    return "\n".join(lines) + "\n"


def emit_discovery_packages(month: str, out_dir: Optional[Path] = None,
                            reviews_dir: Optional[Path] = None) -> Tuple[Path, List[str]]:
    """Write a review package per pending Candidate Paper. Returns (folder, paper ids)."""
    from infrastructure.ai import build_review_package

    out = out_dir or (paths.runs_dir() / "manual" / "packages" / "discovery" / month)
    ids: List[str] = []
    cache: Dict[Tuple[str, ...], str] = {}
    for paper in pending_candidates(month, reviews_dir):
        key = tuple(paper.topics)
        if key not in cache:
            cache[key] = topic_context(paper.topics, reviews_dir)
        build_review_package(paper, out, context=cache[key])
        ids.append(paper.paper_id)
    if ids:
        (out / "README.md").write_text(
            f"# Review packages — Discovery {month}\n\n"
            f"{len(ids)} Candidate Paper(s). For each folder, read prompt.md and write the JSON "
            f"answer (schema.json) to runs/manual/reviews/<paper_id>.json. Then run "
            f"`./kra run research --no-discover` (or `kra consolidate-topic <area>`).\n",
            encoding="utf-8")
    return out, ids


def review_status(month: str, reviews_dir: Optional[Path] = None) -> Dict[str, int]:
    """Counts for the month's batch: candidates, reviewed, pending, off-topic."""
    from application.use_cases.literature_discovery import load_batch

    batch = load_batch(month)
    if batch is None:
        return {"candidates": 0, "reviewed": 0, "pending": 0, "off_topic": 0}
    provider = _provider(reviews_dir)
    reviewed = off = 0
    for p in batch.papers:
        r = _try_review(provider, p)
        if r is not None:
            reviewed += 1
            off += 0 if r.clinical_topics else 1
    return {"candidates": len(batch.papers), "reviewed": reviewed,
            "pending": len(batch.papers) - reviewed, "off_topic": off}


def discovery_phase(month: str) -> Dict[str, object]:
    """ResearchRun Phase 0: discover, render the Spanish digest, emit review packages."""
    from application.use_cases.literature_discovery import (
        discover, pending_translations, render_discovery_report)

    batch = discover(month)
    render_discovery_report(month)
    watched_changes: Dict[str, List[str]] = {}
    try:  # watched trials (personal list) — never fatal
        from application.use_cases import trial_watch

        if trial_watch.load()["trials"]:
            watched_changes = trial_watch.check()
    except Exception as e:
        batch.errors.append(f"Watched trials: {e}")
    folder, ids = emit_discovery_packages(month)
    missing, total = pending_translations(month)
    return {
        "batch": batch.batch_id, "papers": len(batch.papers), "trials": len(batch.trials),
        "errors": batch.errors, "packages": len(ids),
        "packages_dir": str(folder.relative_to(paths.root())) if ids else None,
        "translations_pending": missing, "translations_total": total,
        "watched_trial_changes": len(watched_changes),
    }
