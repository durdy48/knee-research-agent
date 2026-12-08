"""Knowledge-evolution engine — pure domain logic (no AI, no storage).

Applies a knowledge event to a Living Clinical Topic: it moves the topic's confidence
according to the Impact Classification and records the event, preserving history.

Rules (ADR-0001): consensus/confidence change only when evidence warrants; nothing is
lost. Confidence rises for New/Reinforcement, falls for Contradiction, unchanged for
Irrelevant.
"""
from __future__ import annotations

from datetime import date as _date
from typing import Optional

from .models.enums import Impact
from .models.topic import ClinicalTopic, EvolutionEvent

from .confidence import BASE_STEP as _STEP  # noqa: F401  (kept for readers)
from .confidence import next_confidence


def apply_event(
    topic: ClinicalTopic,
    *,
    impact: Impact,
    papers_added: int = 1,
    summary: str = "",
    when: Optional[str] = None,
    weight: float = 1.0,
    contested: bool = False,
) -> EvolutionEvent:
    """Apply an evolution event to `topic` in place and return the recorded event.

    The move is base step × quality ``weight`` × √papers (CONFIDENCE_MODEL v0.2); when the
    topic is ``contested`` (an unresolved Controversy) confidence is capped at 0.75.
    """
    impact = Impact(impact)
    when = when or _date.today().isoformat()

    before = round(topic.confidence, 4)
    after = next_confidence(before, impact, weight, papers_added, contested)

    event = EvolutionEvent(
        topic_id=topic.topic_id,
        date=when,
        impact=impact,
        papers_added=papers_added,
        confidence_before=before,
        confidence_after=after,
        weight=weight,
        summary=summary,
    )

    topic.confidence = after
    topic.events.append(event)  # history is preserved (append-only)
    topic.last_updated = when
    return event


def recalibrate(topic: ClinicalTopic, new_confidence: float, *, summary: str = "",
                when: Optional[str] = None) -> EvolutionEvent:
    """Record a Confidence Model revision: no new evidence, history preserved."""
    when = when or _date.today().isoformat()
    event = EvolutionEvent(
        topic_id=topic.topic_id, date=when, impact=Impact.recalibration, papers_added=0,
        confidence_before=round(topic.confidence, 4), confidence_after=round(new_confidence, 4),
        summary=summary,
    )
    topic.confidence = round(new_confidence, 4)
    topic.events.append(event)
    topic.last_updated = when
    return event
