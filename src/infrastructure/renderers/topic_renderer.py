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


def render_timeline_es(topic_name: str, deltas: list, catalog=None, wikilinks: bool = True) -> list:
    """Evidence Timeline: a Mermaid line chart of confidence per version + a table of steps.

    ``deltas`` are the topic's Knowledge Deltas (Ledger dicts) in order.
    """
    if not deltas:
        return []
    first = deltas[0].get("confidence_before")
    points = [("v1" if deltas[0].get("from_version") in (None, 1) else f"v{deltas[0].get('from_version')}",
               first if first is not None else 0.5)]
    for d in deltas:
        points.append((f"v{d.get('to_version')}", d.get("confidence_after")))
    xs = ", ".join(f'"{x}"' for x, _ in points)
    ys = ", ".join(f"{float(y):.2f}" for _, y in points)
    title = topic_name.replace('"', "'")
    lines = ["## Evolución de la confianza", "", "```mermaid", "xychart-beta",
             f'    title "Confianza — {title}"', f"    x-axis [{xs}]",
             '    y-axis "Confianza" 0 --> 1', f"    line [{ys}]", "```", "",
             "| Versión | Fecha | Cambio | Estudio | Confianza |", "|---|---|---|---|---|"]
    for d in deltas:
        evs = d.get("evidence") or []
        study = "; ".join(catalog.format_es(e, wikilink=wikilinks) if catalog is not None else e for e in evs) \
            or "— (ajuste de método)"
        study = study.replace("|", "\\|")  # a wikilink's pipe would split an Obsidian table cell
        lines.append(f"| v{d.get('to_version')} | {d.get('date')} | {es(IMPACT_ES, d.get('impact'))} | {study} | "
                     f"{num(d.get('confidence_before'))} → {num(d.get('confidence_after'))} |")
    return lines + [""]


def render_topic_es(topic: ClinicalTopic, catalog=None, wikilinks: bool = True, deltas: list = None) -> str:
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
    ]
    if deltas:
        lines += render_timeline_es(topic.name, deltas, catalog, wikilinks)
    else:
        lines += [
            "## Cambios recientes",
            "",
            *([f"- {e.date}: {es(IMPACT_ES, e.impact)} (confianza {num(e.confidence_before)} → {num(e.confidence_after)})"
               for e in topic.events] or ["_Sin cambios todavía._"]),
            "",
        ]
    return "\n".join(lines)
