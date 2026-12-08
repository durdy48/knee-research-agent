"""Quality-weighted confidence (CONFIDENCE_MODEL v0.2) — pure, deterministic domain logic.

How much one piece of evidence may move a Topic's confidence depends on its quality:

- a **base weight** from the Evidence Level (1–5) or, failing that, the Evidence
  Classification (guidelines summarise rather than add independent evidence; exploratory
  work counts little);
- **modifiers** read from the reviewer's recorded limitations (pilot/feasibility designs,
  effects below the minimal clinically important difference, no placebo / no blinding);
- a **ceiling**: while a Topic has an unresolved Controversy its confidence stays in the
  moderate band (≤ 0.75), as CONFIDENCE_MODEL always required.

See docs/knowledge/CONFIDENCE_MODEL.md and docs/adr/ADR-0002-quality-weighted-confidence.md.
"""
from __future__ import annotations

from typing import Iterable, List, Optional, Sequence, Tuple

from .models.enums import EvidenceClass, Impact
from .models.paper import PaperReview

MODEL_VERSION = "0.2"
CONTESTED_CEILING = 0.75
START_CONFIDENCE = 0.5

BASE_STEP = {
    Impact.new: 0.10,
    Impact.reinforcement: 0.08,
    Impact.contradiction: -0.12,
    Impact.irrelevant: 0.0,
    Impact.recalibration: 0.0,
}

LEVEL_WEIGHT = {5: 1.0, 4: 0.75, 3: 0.5, 2: 0.3, 1: 0.15}
CLASS_WEIGHT = {
    EvidenceClass.five_star.value: 1.0, EvidenceClass.four_star.value: 0.75,
    EvidenceClass.three_star.value: 0.5, EvidenceClass.two_star.value: 0.3,
    EvidenceClass.one_star.value: 0.15, EvidenceClass.consensus.value: 0.5,
    EvidenceClass.exploratory.value: 0.25, EvidenceClass.unclassified.value: 0.25,
}

# (keywords in the recorded limitations, multiplier, reason). Matched case-insensitively.
MODIFIERS: Sequence[Tuple[Tuple[str, ...], float, str]] = (
    (("pilot", "feasibility"), 0.6, "pilot/feasibility design"),
    (("minimal clinically important", "mcid"), 0.7, "effect below the minimal clinically important difference"),
    (("no placebo", "not blinded", "open-label", "open label", "unblinded"), 0.85, "no placebo / not blinded"),
)


def evidence_weight(review: Optional[PaperReview]) -> Tuple[float, List[str]]:
    """Quality weight in (0, 1] for one review, with the reasons that shaped it."""
    if review is None:
        return 1.0, ["unknown evidence: neutral weight"]
    level = int(review.evidence_level) if review.evidence_level is not None else None
    if level in LEVEL_WEIGHT:
        w, reasons = LEVEL_WEIGHT[level], [f"evidence level {level}"]
    else:
        cls = str(review.evidence_class or EvidenceClass.unclassified.value)
        w, reasons = CLASS_WEIGHT.get(cls, 0.25), [f"evidence class {cls}"]
    text = " ".join(review.main_limitations).lower()
    for keywords, factor, reason in MODIFIERS:
        if any(k in text for k in keywords):
            w *= factor
            reasons.append(reason)
    return round(w, 4), reasons


def mean_weight(reviews: Iterable[PaperReview]) -> Tuple[float, List[str]]:
    pairs = [evidence_weight(r) for r in reviews]
    if not pairs:
        return 1.0, []
    w = round(sum(p[0] for p in pairs) / len(pairs), 4)
    reasons = sorted({r for _, rs in pairs for r in rs})
    return w, reasons


def step(impact: Impact, weight: float, papers: int = 1) -> float:
    """Signed confidence move: base step × quality weight × √papers (diminishing returns)."""
    impact = Impact(impact)
    if impact in (Impact.irrelevant, Impact.recalibration):
        return 0.0
    return BASE_STEP[impact] * weight * max(1, papers) ** 0.5


def next_confidence(current: float, impact: Impact, weight: float, papers: int = 1,
                    contested: bool = False) -> float:
    value = max(0.0, min(1.0, current + step(impact, weight, papers)))
    if contested:
        value = min(value, CONTESTED_CEILING)
    return round(value, 4)


def replay(events: Iterable[Tuple[Impact, float, int]], start: float = START_CONFIDENCE) -> float:
    """Confidence after applying (impact, weight, papers) events in order from ``start``.

    A Contradiction opens a Controversy, so from then on the contested ceiling applies —
    exactly what incremental consolidation does.
    """
    c, contested = start, False
    for impact, weight, papers in events:
        impact = Impact(impact)
        if impact in (Impact.irrelevant, Impact.recalibration):
            continue
        contested = contested or impact is Impact.contradiction
        c = next_confidence(c, impact, weight, papers, contested)
    return c
