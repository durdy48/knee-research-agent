"""Watched Clinical Trials — follow specific trials and flag what changed.

The person picks trials to follow (`kra watch NCT…`). Each check fetches them from
ClinicalTrials.gov and compares with the last snapshot: status, results posted (the moment a
trial can become Evidence), primary completion date and enrollment. Which trials someone
follows reveals their interests, so the list lives in `patient/watched_trials.json`
(gitignored) and the Obsidian note `Ensayos vigilados.md` is local too.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Callable, Dict, List, Optional

from core.models import ClinicalTrial
from core.storage import paths

NOTE_NAME = "Ensayos vigilados.md"
TRACKED = ("status", "has_results", "primary_completion_date", "enrollment")


def watch_file() -> Path:
    return paths.root() / "patient" / "watched_trials.json"


def load() -> dict:
    f = watch_file()
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {"trials": {}}


def save(data: dict) -> None:
    f = watch_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def add(nct_ids: List[str], note: str = "") -> List[str]:
    data = load()
    added = []
    for n in nct_ids:
        n = n.strip().upper()
        if n and n not in data["trials"]:
            data["trials"][n] = {"since": date.today().isoformat(), "note": note, "snapshot": None, "changes": []}
            added.append(n)
    save(data)
    return added


def remove(nct_ids: List[str]) -> List[str]:
    data = load()
    gone = [n.upper() for n in nct_ids if data["trials"].pop(n.upper(), None) is not None]
    save(data)
    return gone


def _snapshot(t: ClinicalTrial) -> dict:
    return {"title": t.title, "status": t.status, "has_results": t.has_results,
            "results_first_posted": t.results_first_posted,
            "primary_completion_date": t.primary_completion_date, "enrollment": t.enrollment,
            "last_updated": t.last_updated, "url": t.url}


def check(fetch_trial: Optional[Callable[[str], Optional[ClinicalTrial]]] = None,
          today: Optional[str] = None) -> Dict[str, List[str]]:
    """Fetch every watched trial, record changes since the last snapshot. {nct: [changes]}."""
    if fetch_trial is None:
        from infrastructure.sources.clinicaltrials import fetch_trial as _fetch
        fetch_trial = _fetch
    today = today or date.today().isoformat()
    data = load()
    found: Dict[str, List[str]] = {}
    for nct, entry in data["trials"].items():
        try:
            t = fetch_trial(nct)
        except Exception as e:  # one unreachable trial must not stop the others
            entry["last_error"] = f"{today}: {e}"
            continue
        if t is None:
            continue
        new, old = _snapshot(t), entry.get("snapshot")
        changes = []
        if old:
            for k in TRACKED:
                if old.get(k) != new.get(k):
                    changes.append(f"{k}: {old.get(k)} -> {new.get(k)}")
        entry.update(snapshot=new, checked=today)
        entry.pop("last_error", None)
        if changes:
            entry.setdefault("changes", []).append({"date": today, "changes": changes})
            found[nct] = changes
    save(data)
    return found


def render_section(since: Optional[str] = None) -> List[str]:
    """Spanish lines for the watched trials (latest changes first). [] if none watched."""
    from infrastructure.renderers.discovery_renderer import STATUS_ES

    data = load()
    if not data["trials"]:
        return []
    labels = {"status": "estado", "has_results": "resultados publicados",
              "primary_completion_date": "fecha estimada del resultado principal", "enrollment": "participantes"}

    def val(k, v):
        if k == "status":
            return STATUS_ES.get(v, {"COMPLETED": "Completado", "TERMINATED": "Interrumpido",
                                     "WITHDRAWN": "Retirado", "SUSPENDED": "Suspendido"}.get(v, v))
        if k == "has_results":
            return "sí" if v in (True, "True") else "no"
        return v

    L = ["## Ensayos que sigues", ""]
    for nct, e in sorted(data["trials"].items()):
        s = e.get("snapshot") or {}
        head = f"- **{s.get('title') or nct}** · [{nct}]({s.get('url') or f'https://clinicaltrials.gov/study/{nct}'})"
        if s:
            head += f" — {val('status', s.get('status'))}"
            if s.get("has_results"):
                head += " · 📄 **resultados publicados**"
        L.append(head)
        recent = [c for c in e.get("changes", []) if not since or c["date"] >= since]
        for c in recent[-3:]:
            for ch in c["changes"]:
                k, rest = ch.split(": ", 1)
                a, b = rest.split(" -> ", 1)
                L.append(f"  - {c['date']}: {labels.get(k, k)} {val(k, a)} → **{val(k, b)}**")
        if e.get("note"):
            L.append(f"  - _Tu nota: {e['note']}_")
    return L + [""]


def write_note() -> Optional[Path]:
    lines = render_section()
    if not lines:
        return None
    out = paths.obsidian_dir() / NOTE_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(["# Ensayos vigilados", "",
                              "> Ensayos que has elegido seguir (`kra watch NCT…`). KRA los revisa cada mes y "
                              "avisa si cambian de estado o publican resultados — un ensayo no es evidencia "
                              "hasta que publica resultados y se revisan.", ""] + lines[2:]), encoding="utf-8")
    return out
