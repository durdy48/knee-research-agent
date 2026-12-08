"""Human approval of proposed changes before they reach a Living Topic (Golden Rule 5).

A reviewed Candidate Paper that takes a stance (reinforces / contradicts) on some topic is a
*proposed change*. It is consolidated only once a human approves it. Decisions are taken
where the person already reads: an `Aprobaciones.md` note in the Obsidian view with one
"Aprobar" / "Rechazar" checkbox pair per paper. KRA reads the ticked boxes back and records
each decision in `runs/manual/approvals.json` (versioned audit trail — no personal data).
Neutral and off-topic reviews change nothing, so they need no approval.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

from core.confidence import evidence_weight
from core.models import Paper, PaperReview
from core.storage import paths

NOTE_NAME = "Aprobaciones.md"
APPROVED, REJECTED = "approved", "rejected"
_BOX = re.compile(r"^\s*[-*]\s*\[([ xX])\]\s*(Aprobar|Rechazar)\b.*?`([A-Za-z0-9_.:-]+)`")


def approvals_file() -> Path:
    return paths.runs_dir() / "manual" / "approvals.json"


def load_decisions() -> Dict[str, dict]:
    f = approvals_file()
    return json.loads(f.read_text(encoding="utf-8")).get("decisions", {}) if f.is_file() else {}


def record(paper_ids: List[str], decision: str, *, by: str, note: str = "",
           when: Optional[str] = None) -> int:
    """Record (or change) decisions. Returns how many changed."""
    assert decision in (APPROVED, REJECTED)
    f = approvals_file()
    data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    decisions = data.get("decisions", {})
    changed = 0
    for pid in paper_ids:
        prev = decisions.get(pid, {})
        if prev.get("decision") == decision:
            continue
        decisions[pid] = {"decision": decision, "by": by, "date": when or date.today().isoformat(),
                          **({"note": note} if note else {}),
                          **({"previous": prev.get("decision")} if prev else {})}
        changed += 1
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"_note": "Human decisions on proposed changes (Candidate Paper reviews "
                                      "with a stance). Only 'approved' ones are consolidated.",
                             "decisions": dict(sorted(decisions.items()))},
                            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return changed


def is_approved(paper_id: str) -> bool:
    return load_decisions().get(paper_id, {}).get("decision") == APPROVED


@dataclass
class Proposal:
    paper: Paper
    review: PaperReview
    stances: Dict[str, str] = field(default_factory=dict)  # area -> "reinforces: …" / "contradicts: …"
    weight: float = 1.0
    reasons: List[str] = field(default_factory=list)


def proposals() -> List[Proposal]:
    """Reviewed Candidate Papers whose review would change at least one topic."""
    from application.use_cases.discovery_review import _provider, _stance_for, _try_review, all_batches

    provider = _provider()
    out: List[Proposal] = []
    seen = set()
    for batch in all_batches():
        for paper in batch.papers:
            if paper.paper_id in seen:
                continue
            review = _try_review(provider, paper)
            if review is None or not review.clinical_topics:
                continue
            raw = provider.load_raw(paper.paper_id)
            stances = {}
            for area in review.clinical_topics:
                r = _stance_for(review, raw, area)
                if (r.contradicts_existing or "").strip():
                    stances[area] = f"contradicts: {r.contradicts_existing.strip()}"
                elif (r.reinforces_existing or "").strip():
                    stances[area] = f"reinforces: {r.reinforces_existing.strip()}"
            if stances:
                w, why = evidence_weight(review)
                out.append(Proposal(paper, review, stances, w, why))
                seen.add(paper.paper_id)
    return out


def pending() -> List[Proposal]:
    decided = load_decisions()
    return [p for p in proposals() if p.paper.paper_id not in decided]


def read_note_decisions(text: str) -> Dict[str, str]:
    """Ticked checkboxes in the note -> {paper_id: approved|rejected}. Rejection wins a tie."""
    out: Dict[str, str] = {}
    for line in text.splitlines():
        m = _BOX.match(line)
        if m and m.group(1).lower() == "x":
            pid, kind = m.group(3), m.group(2)
            if kind == "Rechazar" or out.get(pid) != REJECTED:
                out[pid] = REJECTED if kind == "Rechazar" else APPROVED
    return out


def sync_from_note() -> Dict[str, str]:
    """Record the decisions ticked in the Obsidian note (if any). Returns what it read."""
    note = paths.obsidian_dir() / NOTE_NAME
    if not note.is_file():
        return {}
    found = read_note_decisions(note.read_text(encoding="utf-8"))
    for pid, decision in found.items():
        record([pid], decision, by="obsidian")
    return found


def render_note() -> str:
    from infrastructure.renderers.discovery_renderer import AREA_ES
    from infrastructure.renderers.labels_es import STUDY_TYPE_ES, num, reason_es
    from infrastructure.repositories.evidence_catalog import EvidenceCatalog

    from infrastructure.repositories.knowledge_store import KnowledgeStore

    from application.use_cases.full_text import flagged

    catalog = EvidenceCatalog()
    todo = pending()
    flags = {f_["paper_id"]: f_["flag"] for f_ in flagged()}
    store = KnowledgeStore()
    tdir = paths.knowledge_en_dir()
    in_topics = set()
    for d in tdir.iterdir() if tdir.is_dir() else []:
        t = store.load_topic(d.name)
        if t is not None:
            in_topics.update(str(x).lower() for x in t.supporting_evidence + t.contradicting_evidence)
    L = ["# Aprobaciones — cambios propuestos", "",
         "> Cada estudio de esta lista **cambiaría** al menos un tema. Marca **Aprobar** o **Rechazar** "
         "(basta con tocar la casilla). En la próxima ejecución de KRA solo se consolidan los aprobados. "
         "Los estudios neutros o fuera de tema no aparecen: no cambian nada.", ""]
    if not todo:
        L += ["_No hay cambios pendientes de aprobar._", ""]
    for p in todo:
        label = p.paper.doi or p.paper.pmid or p.paper.paper_id
        L += [f"## {catalog.format_es(label)}", ""]
        if str(label).lower() in in_topics:
            L.append("> **Ya incorporado** antes de existir este paso (revisado por Claude, sin "
                     "confirmación humana). Aprobar lo confirma; rechazar lo retira del tema.")
            L.append("")
        kind = STUDY_TYPE_ES.get(str(p.review.study_type or ""), str(p.review.study_type or "—"))
        L.append(f"- **Diseño:** {kind} · **peso de calidad** {num(p.weight)} "
                 f"({'; '.join(reason_es(r) for r in p.reasons)})")
        for area, stance in p.stances.items():
            verb = "⚠️ Cuestiona" if stance.startswith("contradicts") else "✅ Refuerza"
            L.append(f"- {verb} **{AREA_ES.get(area, area)}**: {catalog.es(stance.split(': ', 1)[1])}")
        if p.review.primary_findings:
            L.append(f"- **Hallazgo:** {catalog.es(p.review.primary_findings)}")
        if p.paper.paper_id in flags:
            L.append(f"- ⚠️ **Al leer el texto completo:** {catalog.es(flags[p.paper.paper_id])}")
        L += ["", f"- [ ] Aprobar `{p.paper.paper_id}`", f"- [ ] Rechazar `{p.paper.paper_id}`", ""]
    decided_now = load_decisions()
    re_look = [(pid, flag) for pid, flag in flags.items() if pid in decided_now]
    if re_look:
        L += ["## Revisar de nuevo: el texto completo cambia la lectura", "",
              "> Estos estudios ya tienen tu decisión, pero el texto completo matiza su resumen. "
              "Si cambias de opinión, marca la casilla contraria.", ""]
        for pid, flag in re_look:
            L += [f"- `{pid}`: {catalog.es(flag)}", f"  - [ ] Aprobar `{pid}`", f"  - [ ] Rechazar `{pid}`"]
        L.append("")
    decided = load_decisions()
    if decided:
        L += ["## Decisiones registradas", ""]
        es = {APPROVED: "aprobado", REJECTED: "rechazado"}
        L += [f"- `{pid}` — {es.get(d['decision'], d['decision'])} ({d.get('by')}, {d.get('date')})"
              for pid, d in sorted(decided.items(), key=lambda x: x[1].get("date", ""), reverse=True)]
        L.append("")
    return "\n".join(L)


def write_note() -> Path:
    """Rewrite the note — after reading back any box the person ticked, so none is lost."""
    sync_from_note()
    out = paths.obsidian_dir() / NOTE_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_note(), encoding="utf-8")
    return out


def proposal_texts() -> List[str]:
    """Reviewer stance texts shown in the note, for Spanish Translation."""
    return list(dict.fromkeys(s.split(": ", 1)[1] for p in pending() for s in p.stances.values()))
