"""Personal Insight generation — the monthly '¿Ha cambiado algo para mí?' view.

Application orchestration: load the Patient Profile (infrastructure/disk), the consolidated
topics and the month's Knowledge Deltas, run the pure Personal Insight Engine (core), and
render a Spanish, patient-facing Markdown to reports/YYYY-MM-insights.md.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from core.insight import PersonalInsightEngine, PersonalInsightReport
from core.models import PersonalContext
from core.storage import paths
from infrastructure.repositories.knowledge_store import KnowledgeStore


def load_context() -> PersonalContext:
    f = paths.root() / "patient" / "profile.json"
    if not f.is_file():
        return PersonalContext()
    return PersonalContext.model_validate(json.loads(f.read_text(encoding="utf-8")))


def _month_deltas_by_topic(month: str) -> Dict[str, List[dict]]:
    out: Dict[str, List[dict]] = {}
    f = paths.ledger_file()
    if not f.is_file():
        return out
    for line in f.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        if (d.get("date") or "").startswith(month):
            out.setdefault(d["topic_id"], []).append(d)
    return out


_STANCE_ES = {"Contradiction": "⚠️ Lo cuestiona", "New": "🆕 Primera evidencia",
              "Reinforcement": "✅ Lo refuerza"}


def _relevance_es(r: float) -> str:
    return "alta" if r >= 0.75 else "media" if r >= 0.55 else "baja"


def _render_item(i: int, it, catalog, topic, names) -> List[str]:
    """One topic, citing the studies behind the change (never prescribing)."""
    from infrastructure.renderers.labels_es import RESOLUTION_ES, es, num

    tr = catalog.es if catalog is not None else (lambda x: x)
    name = names.get(it.topic, it.topic)
    out = [f"### {i}. {name} — relevancia {_relevance_es(it.relevance)} ({num(it.relevance)})", ""]
    if it.why:
        out.append(f"**Por qué te importa:** {'; '.join(it.why)}.")
    if it.confidence_before is not None and it.confidence_after is not None:
        ver = (f" (versión {it.version_from} → {it.version_to})"
               if it.version_from is not None and it.version_to is not None else "")
        out.append(f"**Qué ha pasado:** la confianza del tema pasó de {num(it.confidence_before)} a "
                   f"{num(it.confidence_after)}{ver}, con {len(it.evidence)} estudio(s) nuevo(s):")
    out.append("")
    for impact, label in it.evidence:
        ref = catalog.format_es(label, wikilink=True) if catalog is not None else f"`{label}`"
        out.append(f"- {_STANCE_ES.get(impact, impact)}: {ref}")
    if topic is not None and topic.controversies:
        c = topic.controversies[0]
        out.append(f"- Controversia: {tr(c.question)} — estado **{es(RESOLUTION_ES, c.resolution_level)}** "
                   f"({len(c.supporting_studies)} a favor, {len(c.contradicting_studies)} en contra).")
    out.append("")
    contradicted = any(imp == "Contradiction" for imp, _ in it.evidence)
    if contradicted:
        reading = ("La evidencia está dividida: este mes hay estudios en ambos sentidos. Ninguno, por sí "
                   "solo, justifica cambiar lo que ya hablaste con tu especialista.")
    else:
        reading = ("La evidencia nueva va en la misma dirección que lo ya consolidado; refuerza, no cambia, "
                   "el panorama.")
    out.append(f"**Lectura prudente:** {reading}")
    questions: List[str] = []
    if it.touches_treatment:
        questions.append(f"Con estos estudios sobre {name}, ¿sigue siendo adecuado en mi caso lo que estoy haciendo?")
    if topic is not None:
        questions += [tr(q) for q in topic.open_questions[-2:]]
    if questions:
        out += ["", "**Puntos para comentar con tu especialista:**"] + [f"- {q}" for q in questions]
    out.append("")
    return out


def _render_es(rep: PersonalInsightReport, catalog=None, topics: Optional[dict] = None) -> str:
    from infrastructure.renderers.discovery_renderer import AREA_ES
    from infrastructure.renderers.labels_es import num

    topics = topics or {}
    lines = [
        f"# ¿Ha cambiado algo para mí? — {rep.month}",
        "",
        f"**{rep.state_message}**",
        "",
        "## Lo más relevante para ti este mes",
        "",
    ]
    if rep.items:
        lines += ["_Ordenado por relevancia para tu caso. Los estudios nuevos se revisaron a partir de "
                  "su resumen y están pendientes de confirmar con el texto completo._", ""]
        for n, it in enumerate(rep.items, start=1):
            lines += _render_item(n, it, catalog, topics.get(it.topic_id), AREA_ES)
    else:
        lines.append("- No hay cambios en la evidencia que afecten a tu caso este mes.")
    if rep.recalibrations:
        lines += ["", "## Ajustes de método (sin evidencia nueva)", "",
                  "_KRA ahora pondera cada estudio por su calidad. Estos temas cambian de confianza por "
                  "ese ajuste, no por estudios nuevos._", ""]
        lines += [f"- {AREA_ES.get(r.topic, r.topic)}: {num(r.confidence_before)} → {num(r.confidence_after)}"
                  for r in rep.recalibrations]
    from application.use_cases.personal_tracking import render_tracking_section
    from application.use_cases.trial_watch import render_section as render_watched
    lines += [""] + render_watched(since=f"{rep.month}-01")
    lines += render_tracking_section(rep.month)
    lines += ["## Acciones sugeridas", ""]
    lines += [f"- {a}" for a in rep.suggested_actions]
    lines += [
        "",
        "## Confianza para ti",
        "",
        ("_Pendiente de cálculo (Confidence for You): una confianza específica para tu perfil, "
         "distinta de la del tema._" if rep.per_profile_confidence is None
         else f"{rep.per_profile_confidence:.2f}"),
        "",
        "---",
        "",
        f"> {rep.disclaimer}",
        "",
    ]
    return "\n".join(lines)


def generate_personal_insights(month: str, *, out_dir: Optional[Path] = None) -> Path:
    store = KnowledgeStore()
    ctx = load_context()
    by_topic = _month_deltas_by_topic(month)
    topics = [t for t in (store.load_topic(tid) for tid in by_topic) if t is not None]

    report = PersonalInsightEngine().generate(month, topics, by_topic, ctx)

    from infrastructure.repositories.evidence_catalog import EvidenceCatalog

    dest = paths.ensure(out_dir if out_dir is not None else paths.root() / "reports")
    out = dest / f"{month}-insights.md"
    out.write_text(_render_es(report, EvidenceCatalog(), {t.topic_id: t for t in topics}), encoding="utf-8")
    return out
