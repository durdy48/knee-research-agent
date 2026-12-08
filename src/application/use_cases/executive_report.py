"""Executive Report generator — a reproducible monthly view over the Knowledge Ledger.

Reads the month's Knowledge Deltas (knowledge/ledger.jsonl), the current Living Topics
(knowledge/en/) and, if given, the ResearchRun metrics, and writes reports/YYYY-MM.md in
Spanish (patient-facing). Five fixed sections: resumen, cambios por tema, controversias,
preguntas de investigación, métricas — plus "Ensayos clínicos que reclutan" when the month
has a Discovery Batch (`kra discover`). Deterministic — same inputs, same report.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

from application.use_cases.consolidate_knowledge import area_to_topic_id
from benchmark import load_dataset
from core.models import Paper
from core.storage import paths
from infrastructure.ai import ManualAIProvider
from infrastructure.repositories.knowledge_store import KnowledgeStore


def _read_ledger(month: str) -> List[dict]:
    f = paths.ledger_file()
    if not f.is_file():
        return []
    out = []
    for line in f.read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            if (d.get("date") or "").startswith(month):
                out.append(d)
    return out


def _open_questions_for(area: str, provider: ManualAIProvider, gold) -> List[str]:
    qs: List[str] = []
    for e in gold.curated():
        if e.area != area:
            continue
        review = provider.review(Paper(paper_id=e.gold_id, title=e.title, doi=e.doi,
                                       pmid=e.pmid, study_type=e.study_type, topics=[e.area]))
        for q in review.open_questions:
            if q and q not in qs:
                qs.append(q)
    return qs


def _trials_section(month: str) -> List[str]:
    """Recruiting Clinical Trials from the month's Discovery Batch (empty if none)."""
    from application.use_cases.literature_discovery import load_batch, load_translations
    from infrastructure.renderers.discovery_renderer import AREA_ES, PHASE_ES, STATUS_ES

    batch = load_batch(month)
    if batch is None:
        return []
    tr = load_translations(month)
    new = sorted((t for t in batch.trials if t.first_posted and t.first_posted >= batch.window_start),
                 key=lambda t: t.first_posted, reverse=True)
    lines = ["## Ensayos clínicos que reclutan", "",
             f"Entre {batch.window_start} y {batch.window_end} KRA encontró **{len(batch.trials)} ensayos** "
             f"reclutando o a punto de reclutar (todos los países), **{len(new)} registrados en esa "
             f"ventana**, y **{len(batch.papers)} publicaciones nuevas** candidatas a revisión. "
             "Son investigación en curso, no evidencia. Detalle completo en "
             f"`reports/{month}-descubrimientos.md` (en Obsidian: [[Descubrimientos-{month}]]).", ""]
    for t in new[:8]:
        title = ((tr.get(t.nct_id) or {}).get("title_es") or "").strip() or t.title
        phase = ", ".join(PHASE_ES.get(x, x) for x in t.phases) or "—"
        area = AREA_ES.get(t.topics[0], t.topics[0]) if t.topics else "—"
        lines.append(f"- **{title}** — {area} · {STATUS_ES.get(t.status, t.status)} · {phase} · "
                     f"[{t.nct_id}]({t.url})")
    if new:
        lines.append("")
    return lines


def generate_executive_report(month: str, *, run_dir: Optional[Path] = None,
                              out_dir: Optional[Path] = None) -> Path:
    gold = load_dataset(name="gold-standard")
    provider = ManualAIProvider(paths.runs_dir() / "manual" / "reviews")
    store = KnowledgeStore()
    id_to_area = {area_to_topic_id(a): a for a in {e.area for e in gold.curated()}}

    deltas = _read_ledger(month)
    by_topic: Dict[str, List[dict]] = {}
    for d in deltas:
        by_topic.setdefault(d["topic_id"], []).append(d)

    from infrastructure.renderers.discovery_renderer import AREA_ES
    from infrastructure.renderers.labels_es import IMPACT_ES, IMPACT_MEANING_ES, RESOLUTION_ES, es, num
    from infrastructure.repositories.evidence_catalog import EvidenceCatalog

    catalog = EvidenceCatalog()
    topics = {tid: store.load_topic(tid) for tid in by_topic}
    n_topics = len(by_topic)
    n_deltas = len(deltas)
    papers = sorted({e for d in deltas for e in d.get("evidence", [])})
    controversies = [(tid, c) for tid, t in topics.items() if t
                     for c in t.controversies]

    lines: List[str] = [f"# Informe ejecutivo — {month}", "",
                        "_Generado por KRA a partir del Knowledge Ledger (fuente de verdad: `knowledge/en/`)._", ""]

    # 1. Resumen ejecutivo
    lines += ["## Resumen ejecutivo", ""]
    resumen = [f"En {month} se actualizaron **{n_topics} temas** con **{n_deltas} cambios de "
               f"conocimiento** (Knowledge Deltas), sobre **{len(papers)} estudios**."]
    if controversies:
        resumen.append(f"Se mantienen **{len(controversies)} controversia(s) abierta(s)**, "
                       "que el sistema preserva en lugar de resolver prematuramente.")
    else:
        resumen.append("No hay controversias abiertas este mes.")
    resumen.append("Cada cambio es trazable a su evidencia y a la regla de confianza aplicada.")
    lines += [" ".join(resumen), ""]

    # 2. Cambios por tema
    lines += ["## Cambios por tema", ""]
    for tid, ds in by_topic.items():
        t = topics.get(tid)
        name = AREA_ES.get(t.name, t.name) if t else tid
        ver = f" (v{t.version})" if t else ""
        lines.append(f"### {name}{ver}")
        for d in ds:
            cb, ca = d.get("confidence_before"), d.get("confidence_after")
            impact = d.get("impact")
            lines.append(f"- **{es(IMPACT_ES, impact)}** — {IMPACT_MEANING_ES.get(impact, d.get('what_changed'))} "
                         f"(confianza {num(cb)} → {num(ca)})")
            for ev in d.get("evidence", []):
                lines.append(f"  - Estudio: {catalog.format_es(ev)}")
            for ch in d.get("controversy_changes", []):
                m = re.search(r"-> (\w+)", ch)
                state = es(RESOLUTION_ES, m.group(1)) if m else "abierta"
                lines.append(f"  - Controversia: {state}")
        lines.append("")

    # 3. Controversias abiertas
    lines += ["## Controversias abiertas", ""]
    if controversies:
        for tid, c in controversies:
            name = AREA_ES.get(topics[tid].name, topics[tid].name) if topics.get(tid) else tid
            lines += [f"### {name}: {catalog.es(c.question)}",
                      f"- Estado: **{es(RESOLUTION_ES, c.resolution_level)}**",
                      f"- A favor: {len(c.supporting_studies)} · En contra: {len(c.contradicting_studies)}",
                      ""]
    else:
        lines += ["_Ninguna._", ""]

    # 4. Preguntas de investigación
    lines += ["## Preguntas de investigación", ""]
    open_qs: List[str] = []
    for tid in by_topic:
        area = id_to_area.get(tid)
        if area:
            open_qs += [q for q in _open_questions_for(area, provider, gold) if q not in open_qs]
        t = topics.get(tid)  # questions raised by reviewed discoveries live on the topic
        open_qs += [q for q in (t.open_questions if t else []) if q not in open_qs]
    if open_qs:
        lines += [f"- {catalog.es(q)}" for q in open_qs] + [""]
    else:
        lines += ["_Ninguna registrada._", ""]

    # Optional: recruiting trials from the month's Literature Discovery.
    lines += _trials_section(month)

    # 5. Métricas de la ejecución
    lines += ["## Métricas de la ejecución", ""]
    lines += [f"- Temas actualizados: {n_topics}",
              f"- Knowledge Deltas: {n_deltas}",
              f"- Estudios implicados: {len(papers)}"]
    if run_dir is not None:
        mf = run_dir / "manifest.json"
        if mf.is_file():
            m = json.loads(mf.read_text(encoding="utf-8"))
            lines.append(f"- Ejecución: {m.get('run_id')} ({m.get('started')} → {m.get('finished')})")
    lines += ["- Coste: $0.00 · Proveedor: manual", ""]

    dest = paths.ensure(out_dir if out_dir is not None else paths.root() / "reports")
    out = dest / f"{month}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
