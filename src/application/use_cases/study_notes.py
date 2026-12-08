"""One Obsidian note per study (Spanish view) — `Estudios/<id>.md`.

For every study that supports or questions a Living Topic: its title (Spanish when
translated, original kept), design, year, link, main finding, its quality weight and why,
and how it changed KRA (each Knowledge Delta that cites it, linked to the topic). Topic notes
link back, so Obsidian's graph connects studies and topics. Not personal: versioned.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

from core.confidence import evidence_weight
from core.storage import paths

FOLDER = "Estudios"


def note_name(label: str) -> str:
    """File-safe, stable note name for an evidence label (DOI / PMID)."""
    return str(label).replace("/", "_").replace(":", "_")


def _ledger_by_label() -> Dict[str, List[dict]]:
    out: Dict[str, List[dict]] = {}
    f = paths.ledger_file()
    if f.is_file():
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                for ev in d.get("evidence", []):
                    out.setdefault(str(ev).lower(), []).append(d)
    return out


def write_study_notes(out_dir: Path = None) -> List[Path]:
    from application.use_cases.recalibrate import reviews_by_label
    from infrastructure.renderers.discovery_renderer import AREA_ES
    from infrastructure.renderers.labels_es import IMPACT_ES, STUDY_TYPE_ES, es, num, reason_es
    from infrastructure.repositories.evidence_catalog import EvidenceCatalog
    from infrastructure.repositories.knowledge_store import KnowledgeStore

    folder = (out_dir or paths.obsidian_dir()) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    catalog, reviews, ledger, store = EvidenceCatalog(), reviews_by_label(), _ledger_by_label(), KnowledgeStore()
    topics = []
    tdir = paths.knowledge_en_dir()
    for d in sorted(tdir.iterdir()) if tdir.is_dir() else []:
        t = store.load_topic(d.name)
        if t is not None:
            topics.append(t)
    names = {t.topic_id: AREA_ES.get(t.name, t.name) for t in topics}

    from application.use_cases.full_text import _discovered_reviews

    raw_by_label = {}
    for it in _discovered_reviews().values():
        for k in (it["paper"].doi, it["paper"].pmid):
            if k:
                raw_by_label[str(k).lower()] = it["data"]

    written: List[Path] = []
    labels = list(dict.fromkeys(e for t in topics for e in t.supporting_evidence + t.contradicting_evidence))
    for label in labels:
        ref = catalog.get(label)
        review = reviews.get(str(label).lower())
        title = (ref.title_es or ref.title) if ref else str(label)
        kind = STUDY_TYPE_ES.get(ref.study_type, ref.study_type) if ref and ref.study_type else "—"
        in_topics = [t for t in topics if label in t.supporting_evidence + t.contradicting_evidence]
        safe_title = title.replace('"', "'")
        L = ["---", f'aliases: ["{safe_title}"]', f"tipo: {kind}", f"año: {ref.year if ref and ref.year else ''}",
             "tags: [estudio" + "".join(f", {t.topic_id.lower()}" for t in in_topics) + "]", "---", "",
             f"# {title}", ""]
        if ref and ref.title_es and ref.title_es != ref.title:
            L += [f"_Título original: {ref.title}_", ""]
        L.append(f"- **Diseño:** {kind}" + (f" · **Año:** {ref.year}" if ref and ref.year else ""))
        if ref and ref.url:
            L.append(f"- **Enlace:** [{label}]({ref.url})")
        raw = raw_by_label.get(str(label).lower())
        if raw is not None:
            ftc = raw.get("full_text_checked")
            L.append(f"- **Texto completo:** ✔ afirmaciones confirmadas con el texto completo ({ftc.get('source')}, "
                     f"{ftc.get('date')})" if ftc else "- **Texto completo:** revisado solo a partir del resumen")
            if raw.get("full_text_flag"):
                L.append(f"- ⚠️ **Al leer el texto completo:** {catalog.es(raw['full_text_flag'])}")
        if review is not None:
            w, why = evidence_weight(review)
            L.append(f"- **Peso de calidad en KRA:** {num(w)} ({'; '.join(reason_es(r) for r in why)})")
            if review.primary_findings:
                L += ["", "## Hallazgo principal", "", catalog.es(review.primary_findings)]
        L += ["", "## En qué temas cuenta", ""]
        for t in in_topics:
            side = "lo cuestiona" if label in t.contradicting_evidence else "lo apoya"
            L.append(f"- [[{t.topic_id}|{names[t.topic_id]}]] — {side}")
        L += ["", "## Cómo cambió KRA", ""]
        for d in ledger.get(str(label).lower(), []):
            tid = d.get("topic_id", "")
            L.append(f"- {d.get('date')}: [[{tid}|{names.get(tid, tid)}]] — **{es(IMPACT_ES, d.get('impact'))}** "
                     f"(confianza {num(d.get('confidence_before'))} → {num(d.get('confidence_after'))})")
        if not ledger.get(str(label).lower()):
            L.append("_Sin cambios registrados todavía._")
        L.append("")
        out = folder / f"{note_name(label)}.md"
        out.write_text("\n".join(L), encoding="utf-8")
        written.append(out)
    return written
