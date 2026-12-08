#!/usr/bin/env python3
"""Confidence Model v0.2 tests — quality weights, modifiers, contested ceiling, replay and
Recalibration (ADR-0002). Pure-domain checks plus one recalibration in a temp KRA_ROOT.

Run: python3 src/tests/test_confidence_model.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
REPO = Path(__file__).resolve().parents[2]

from core.confidence import (  # noqa: E402
    CONTESTED_CEILING, evidence_weight, next_confidence, replay, step)
from core.knowledge_engine import apply_event  # noqa: E402
from core.models import ClinicalTopic, Impact, PaperReview  # noqa: E402


def review(level=None, study_type=None, limitations=()):
    return PaperReview(title="t", evidence_level=level, study_type=study_type,
                       main_limitations=list(limitations))


def test_weights() -> None:
    assert evidence_weight(review(5))[0] == 1.0
    assert evidence_weight(review(4))[0] == 0.75
    assert evidence_weight(review(2))[0] == 0.3
    # No level: fall back to the Evidence Classification (guidelines corroborate, scoping is weak).
    g = PaperReview(title="g", evidence_class="Consensus")
    assert evidence_weight(g)[0] == 0.5
    assert evidence_weight(PaperReview(title="s", evidence_class="Exploratory"))[0] == 0.25
    # Modifiers from the recorded limitations multiply.
    w, why = evidence_weight(review(4, limitations=["Pilot RCT", "Differences below the minimal clinically important difference"]))
    assert w == round(0.75 * 0.6 * 0.7, 4) and "pilot/feasibility design" in why
    assert evidence_weight(review(4, limitations=["No placebo injection; participants were not blinded"]))[0] == round(0.75 * 0.85, 4)
    assert evidence_weight(None)[0] == 1.0  # unknown evidence: neutral, never invented


def test_steps_and_ceiling() -> None:
    # Contradiction still outweighs reinforcement at equal quality (preserve uncertainty).
    assert abs(step(Impact.contradiction, 1.0)) > step(Impact.reinforcement, 1.0)
    # A weak study moves confidence less than a strong one.
    assert step(Impact.reinforcement, 0.3) < step(Impact.reinforcement, 1.0)
    assert step(Impact.irrelevant, 1.0) == 0 and step(Impact.recalibration, 1.0) == 0
    # Contested topics cannot leave the moderate band.
    assert next_confidence(0.74, Impact.reinforcement, 1.0, contested=True) == CONTESTED_CEILING
    assert next_confidence(0.74, Impact.reinforcement, 1.0) == 0.82


def test_replay_matches_incremental() -> None:
    events = [(Impact.new, 1.0, 1), (Impact.reinforcement, 1.0, 1), (Impact.contradiction, 0.75, 1),
              (Impact.reinforcement, 0.5, 1), (Impact.reinforcement, 1.0, 1)]
    t = ClinicalTopic(topic_id="T", name="T")
    contested = False
    for impact, w, n in events:
        contested = contested or impact is Impact.contradiction
        apply_event(t, impact=impact, papers_added=n, weight=w, contested=contested)
    assert t.confidence == replay(events)
    assert t.events[-1].weight == 1.0  # the weight is recorded on the event


def test_recalibration_end_to_end() -> None:
    prev = os.environ.get("KRA_ROOT")
    with tempfile.TemporaryDirectory() as d:
        os.environ["KRA_ROOT"] = d
        # Never write into a real Obsidian vault configured in the shell (KRA_OBSIDIAN_DIR).
        os.environ.pop("KRA_OBSIDIAN_DIR", None)
        root = Path(d)
        (root / "benchmark" / "gold_standard").mkdir(parents=True)
        shutil.copy(REPO / "benchmark" / "gold_standard" / "dataset.json", root / "benchmark" / "gold_standard")
        (root / "runs" / "manual" / "reviews").mkdir(parents=True)
        shutil.copy(REPO / "runs" / "manual" / "reviews" / "reviews.json", root / "runs" / "manual" / "reviews")

        from application.use_cases.consolidate_knowledge import consolidate_topic_knowledge
        from application.use_cases.recalibrate import recalibrate_topics
        from infrastructure.repositories.knowledge_store import KnowledgeStore

        consolidate_topic_knowledge("PRP", when="2026-07-11")
        store = KnowledgeStore()
        topic = store.load_topic("TOPIC-PRP")
        # Consolidated with v0.2 already, so replay agrees: nothing to recalibrate.
        assert all(not r.changed for r in recalibrate_topics())

        # Simulate a topic computed by the old model: inflate the stored confidence.
        topic.confidence = 0.9
        store.save_topic(topic)
        dry = {r.topic_id: r for r in recalibrate_topics()}
        assert dry["TOPIC-PRP"].changed and dry["TOPIC-PRP"].ledger_id is None  # dry run writes nothing
        version = topic.version
        done = {r.topic_id: r for r in recalibrate_topics(apply=True, when="2026-12-08")}
        r = done["TOPIC-PRP"]
        assert r.changed and r.ledger_id and r.after <= CONTESTED_CEILING
        t2 = store.load_topic("TOPIC-PRP")
        assert t2.version == version + 1 and t2.confidence == r.after
        assert t2.events[-1].impact == "Recalibration"
        last = json.loads((root / "knowledge" / "ledger.jsonl").read_text().splitlines()[-1])
        assert last["impact"] == "Recalibration" and last["evidence"] == []
        assert last["produced_by"] == "confidence-model:v0.2" and "replayed over" in last["why"]
        assert any((root / "knowledge" / "en" / "topics" / "TOPIC-PRP" / "history").iterdir())
        # Idempotent.
        assert all(not x.changed for x in recalibrate_topics(apply=True))
    if prev is None:
        os.environ.pop("KRA_ROOT", None)
    else:
        os.environ["KRA_ROOT"] = prev


def main() -> int:
    test_weights()
    test_steps_and_ceiling()
    test_replay_matches_incremental()
    test_recalibration_end_to_end()
    print("OK — confidence model test passed (weights + modifiers + ceiling + replay + recalibration)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
