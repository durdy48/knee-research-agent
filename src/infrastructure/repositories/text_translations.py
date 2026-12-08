"""Spanish Translations of canonical English text shown in the Spanish views.

The canonical knowledge stays in English (`knowledge/en/`). Short canonical texts that reach
the patient-facing views — study titles, controversy questions, open questions — are
translated once and stored in `knowledge/translations.es.json` as {english: spanish}. Views
look them up and fall back to the original when a translation is missing. A translation never
replaces, summarises or reinterprets the source (see GLOSSARY: Spanish Translation).
"""
from __future__ import annotations

import json
from typing import Dict, Iterable, List

from core.storage import paths

INSTRUCTIONS = (
    "Spanish Translations of canonical English texts shown in the Spanish views. Fill each "
    "empty value with a FAITHFUL Spanish translation of its key (do not summarise, add, omit "
    "or reinterpret; keep numbers, names and acronyms). Leave empty if unsure. Then run "
    "./kra obsidian-sync (and ./kra report-month) to re-render."
)


def _file():
    return paths.root() / "knowledge" / "translations.es.json"


class TextTranslations:
    def __init__(self) -> None:
        f = _file()
        data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
        self.items: Dict[str, str] = data.get("items", {})

    def es(self, text: str) -> str:
        return (self.items.get(text) or "").strip() or text

    def has(self, text: str) -> bool:
        return bool((self.items.get(text) or "").strip())


def view_texts() -> List[str]:
    """Canonical English texts the Spanish views display (titles, controversies, questions)."""
    from infrastructure.repositories.knowledge_store import KnowledgeStore

    texts: List[str] = []
    gold = paths.root() / "benchmark" / "gold_standard" / "dataset.json"
    if gold.is_file():
        texts += [e.get("title", "") for e in json.loads(gold.read_text(encoding="utf-8")).get("entries", [])]
    tdir = paths.knowledge_en_dir()
    store = KnowledgeStore()
    for d in sorted(tdir.iterdir()) if tdir.is_dir() else []:
        t = store.load_topic(d.name)
        if t is None:
            continue
        texts += [c.question for c in t.controversies] + list(t.open_questions)
    reviews = paths.runs_dir() / "manual" / "reviews"
    for f in sorted(reviews.glob("*.json")) if reviews.is_dir() else []:
        data = json.loads(f.read_text(encoding="utf-8"))
        for r in (data.values() if f.name == "reviews.json" else [data]):
            texts += list(r.get("open_questions") or [])
    seen, out = set(), []
    for t in texts:
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def add_pending(texts: Iterable[str]) -> int:
    """Register untranslated texts (empty value) without touching existing translations."""
    f = _file()
    data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    items: Dict[str, str] = data.get("items", {})
    added = 0
    for t in texts:
        if t not in items:
            items[t] = ""
            added += 1
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"_instructions": INSTRUCTIONS, "items": items}, ensure_ascii=False, indent=2) + "\n",
                 encoding="utf-8")
    return added
