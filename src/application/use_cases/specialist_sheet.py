"""Specialist visit sheet — one printable page per treatment, to take to the consultation.

Brings together, per Clinical Topic: why it is on *your* sheet, the state of the evidence
and how it evolved, the strongest studies for and against (with their main finding in
Spanish), recruiting trials and the questions worth raising — plus room for notes.

It uses the Patient Profile only to order topics and word the reasons (Golden Rule 3: the
science shown is the same for everyone), so the sheet is personal and stays local
(`reports/YYYY-MM-consulta.md`, gitignored). It never prescribes (Golden Rule 5).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Iterable, List, Optional

from core.confidence import evidence_weight
from core.insight import DISCLAIMER, personal_match
from core.models import ClinicalTopic, PaperReview
from core.storage import paths


def _topics() -> List[ClinicalTopic]:
    from infrastructure.repositories.knowledge_store import KnowledgeStore

    store = KnowledgeStore()
    tdir = paths.knowledge_en_dir()
    out = []
    for d in sorted(tdir.iterdir()) if tdir.is_dir() else []:
        t = store.load_topic(d.name)
        if t is not None and (t.supporting_evidence or t.contradicting_evidence):
            out.append(t)
    return out


def _ranked(labels: Iterable[str], reviews: dict, catalog) -> List[tuple]:
    """(weight, year, label, review) — strongest and most recent first."""
    rows = []
    for label in labels:
        r: Optional[PaperReview] = reviews.get(str(label).lower())
        w, _ = evidence_weight(r)
        ref = catalog.get(label)
        rows.append((w, (ref.year if ref else 0) or 0, label, r))
    return sorted(rows, key=lambda x: (x[0], x[1]), reverse=True)


def consult_texts() -> List[str]:
    """Canonical English texts the sheet shows (main findings), for Spanish Translation."""
    from application.use_cases.recalibrate import reviews_by_label

    reviews = reviews_by_label()
    texts = []
    for t in _topics():
        for label in t.supporting_evidence + t.contradicting_evidence:
            r = reviews.get(str(label).lower())
            if r is not None and r.primary_findings:
                texts.append(r.primary_findings)
    return list(dict.fromkeys(texts))


def _trials_for(area: str) -> List[str]:
    from application.use_cases.discovery_review import all_batches
    from application.use_cases.literature_discovery import load_translations
    from infrastructure.renderers.discovery_renderer import PHASE_ES, STATUS_ES, _countries

    batches = all_batches()
    if not batches:
        return []
    batch = batches[-1]
    tr = load_translations(batch.month)
    trials = [t for t in batch.trials if area in t.topics]
    trials.sort(key=lambda t: t.first_posted, reverse=True)
    out = []
    for t in trials[:3]:
        title = ((tr.get(t.nct_id) or {}).get("title_es") or "").strip() or t.title
        phase = ", ".join(PHASE_ES.get(p, p) for p in t.phases) or "—"
        out.append(f"- **{title}** — {STATUS_ES.get(t.status, t.status)} · {phase} · "
                   f"{_countries(t.countries, 3)} · [{t.nct_id}]({t.url})")
    return out


def render_sheet(today: str, topics: List[ClinicalTopic], ctx, reviews: dict, catalog) -> str:
    from infrastructure.renderers.discovery_renderer import AREA_ES
    from infrastructure.renderers.labels_es import RESOLUTION_ES, es, num

    band = lambda c: "alta" if c >= 0.75 else "moderada" if c >= 0.4 else "baja"  # noqa: E731
    L = [f"# Hoja para tu consulta — {today}", "",
         "> Resumen de la evidencia para llevar a tu especialista. Imprímela o, en Obsidian, usa "
         "*Exportar a PDF*. Los temas van ordenados por lo que más te afecta.", ""]
    for i, t in enumerate(topics, start=1):
        name = AREA_ES.get(t.name, t.name)
        _, why, on_treatment = personal_match(t, ctx)
        controversy = t.controversies[0] if t.controversies else None
        L += [f"## {i}. {name}", ""]
        L.append(f"**Por qué está en tu hoja:** {'; '.join(why) if why else 'tema que KRA sigue para ti'}.")
        state = (f"**Estado de la evidencia:** confianza {num(t.confidence)} ({band(t.confidence)}) · "
                 f"{len(t.supporting_evidence)} estudio(s) a favor, {len(t.contradicting_evidence)} en contra")
        if controversy is not None:
            state += f" · controversia {es(RESOLUTION_ES, controversy.resolution_level)}"
        L.append(state)
        if t.events:
            path = " → ".join(num(e.confidence_after) for e in t.events)
            L.append(f"**Evolución de la confianza:** {num(t.events[0].confidence_before)} → {path} (v{t.version})")
        L += ["", "### Lo que dicen los estudios más sólidos", ""]
        for title, labels, limit in (("A favor", t.supporting_evidence, 4), ("En contra", t.contradicting_evidence, 3)):
            rows = _ranked(labels, reviews, catalog)[:limit]
            if not rows:
                continue
            L.append(f"**{title}**")
            for _, _, label, r in rows:
                finding = catalog.es(r.primary_findings) if r is not None and r.primary_findings else ""
                L.append(f"- {catalog.format_es(label, wikilink=True)}" + (f"  \n  {finding}" if finding else ""))
            L.append("")
        if controversy is not None:
            L += [f"**La controversia:** {catalog.es(controversy.question)}", ""]
        trials = _trials_for(t.name)
        if trials:
            L += ["### Ensayos que reclutan ahora", ""] + trials + [""]
        questions = ["¿Cómo encaja esta evidencia con mi caso concreto?"]
        if on_treatment:
            questions.append("A la vista de estos estudios, ¿sigue siendo adecuado lo que estoy haciendo?")
        if controversy is not None:
            questions.append("Sobre la controversia abierta, ¿qué peso le das tú en mi caso?")
        questions += [catalog.es(q) for q in t.open_questions[-3:]]
        L += ["### Preguntas y puntos para tu especialista", ""] + [f"- {q}" for q in questions]
        L += ["", "### Notas de la consulta", "", "Fecha: ____________ · Especialista: ______________________", "",
              "- ", "- ", "- ", "", "---", ""]
    L += [f"> {DISCLAIMER}", ""]
    return "\n".join(L)


def generate_specialist_sheet(*, month: Optional[str] = None, areas: Optional[List[str]] = None,
                              top: Optional[int] = None, out_dir: Optional[Path] = None) -> Path:
    from application.use_cases.personal_insights import load_context
    from application.use_cases.recalibrate import reviews_by_label
    from infrastructure.repositories.evidence_catalog import EvidenceCatalog

    month = month or date.today().strftime("%Y-%m")
    ctx = load_context()
    topics = _topics()
    if areas:
        topics = [t for t in topics if t.name in areas]
    # Personal match first, then the strength of the evidence.
    topics.sort(key=lambda t: (personal_match(t, ctx)[0], t.confidence), reverse=True)
    if top:
        topics = topics[:top]
    text = render_sheet(date.today().isoformat(), topics, ctx, reviews_by_label(), EvidenceCatalog())
    dest = paths.ensure(out_dir if out_dir is not None else paths.root() / "reports")
    out = dest / f"{month}-consulta.md"
    out.write_text(text, encoding="utf-8")
    return out
