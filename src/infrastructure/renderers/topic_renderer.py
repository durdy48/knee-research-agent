"""Living Topic renderers — the canonical English view and the Spanish Obsidian view.

The ClinicalTopic object is the source of truth. ``render_topic_en`` is the canonical
knowledge/en/ view; ``render_topic_es`` is the human-facing Obsidian view (Spanish section
structure). Obsidian is a view, never the source of truth (per the design conversation).
"""
from __future__ import annotations

from core.models import ClinicalTopic

from .labels_es import IMPACT_ES, RESOLUTION_ES, es, num


def _confidence_band(c: float) -> str:
    if c >= 0.75:
        return "high"
    if c >= 0.4:
        return "moderate"
    return "low"


def render_topic_en(topic: ClinicalTopic) -> str:
    lines = [
        f"# {topic.name}",
        "",
        f"**Topic:** {topic.topic_id}  ",
        f"**Version:** v{topic.version}  ",
        f"**Confidence:** {topic.confidence:.2f} ({_confidence_band(topic.confidence)})  ",
        f"**Last updated:** {topic.last_updated or ''}",
        "",
        "## Consensus",
        "",
        topic.current_scientific_consensus or topic.consensus or "_Not yet established._",
        "",
        "## Controversies",
        "",
    ]
    if topic.controversies:
        for c in topic.controversies:
            lines += [
                f"### {c.question}",
                f"- Resolution level: **{c.resolution_level}**",
                f"- Supporting: {', '.join(c.supporting_studies) or '—'}",
                f"- Contradicting: {', '.join(c.contradicting_studies) or '—'}",
                (f"- Possible explanations: {', '.join(c.possible_explanations)}"
                 if c.possible_explanations else ""),
                "",
            ]
    else:
        lines += ["_No open controversies._", ""]
    lines += [
        "## Supporting evidence",
        "",
        *([f"- {s}" for s in topic.supporting_evidence] or ["_None yet._"]),
        "",
        "## Contradicting evidence",
        "",
        *([f"- {s}" for s in topic.contradicting_evidence] or ["_None yet._"]),
        "",
        "## Open questions",
        "",
        *([f"- {q}" for q in topic.open_questions] or ["_None tracked._"]),
        "",
        "## Recent changes",
        "",
        *([f"- {e.date}: {e.impact} (confidence {e.confidence_before} -> {e.confidence_after})"
           for e in topic.events] or ["_No changes yet._"]),
        "",
    ]
    return "\n".join(x for x in lines if x is not None)


def render_topic_es(topic: ClinicalTopic, catalog=None, wikilinks: bool = True) -> str:
    """Spanish Obsidian view. Section structure per the Clinical Topic template (Spanish);
    data is carried over from the canonical topic. ``catalog`` (an EvidenceCatalog) turns
    each evidence id into the study's title, design, year and link. Free-text prose from the
    canonical topic (consensus, controversy questions) stays in its original language until a
    Spanish Translation exists — it must never change the scientific conclusion."""
    band = {"high": "alta", "moderate": "moderada", "low": "baja"}[_confidence_band(topic.confidence)]

    def ref(label: str) -> str:
        return catalog.format_es(label, wikilink=wikilinks) if catalog is not None else label

    def tr(text: str) -> str:
        return catalog.es(text) if catalog is not None else text

    lines = [
        f"# {topic.name}",
        "",
        f"> Vista en español (Obsidian). La fuente de verdad es `knowledge/en/`.",
        "",
        f"**Tema:** {topic.topic_id} · **Versión:** v{topic.version} · "
        f"**Confianza:** {num(topic.confidence)} ({band})",
        "",
        "## Consenso",
        "",
        topic.current_scientific_consensus or topic.consensus or "_Aún no establecido._",
        "",
        "## Controversias",
        "",
    ]
    if topic.controversies:
        for c in topic.controversies:
            lines += [f"### {tr(c.question)}", "",
                      f"- Estado: **{es(RESOLUTION_ES, c.resolution_level)}** · "
                      f"{len(c.supporting_studies)} estudio(s) a favor, {len(c.contradicting_studies)} en contra",
                      "- A favor:", *[f"  - {ref(s)}" for s in c.supporting_studies],
                      "- En contra:", *[f"  - {ref(s)}" for s in c.contradicting_studies], ""]
    else:
        lines += ["_Sin controversias abiertas._", ""]
    lines += [
        "## Estudios",
        "",
        "### Apoyan lo consolidado",
        "",
        *([f"- {ref(s)}" for s in topic.supporting_evidence] or ["_Ninguno todavía._"]),
        "",
        "### Lo cuestionan",
        "",
        *([f"- {ref(s)}" for s in topic.contradicting_evidence] or ["_Ninguno._"]),
        "",
        "## Preguntas abiertas",
        "",
        *([f"- {tr(q)}" for q in topic.open_questions] or ["_Ninguna en seguimiento._"]),
        "",
        "## Cambios recientes",
        "",
        *([f"- {e.date}: {es(IMPACT_ES, e.impact)} (confianza {num(e.confidence_before)} → {num(e.confidence_after)})"
           for e in topic.events] or ["_Sin cambios todavía._"]),
        "",
    ]
    return "\n".join(lines)
