"""EvidenceCatalog — resolve an evidence label (DOI / PMID) to what a person can read.

Knowledge Deltas and Living Topics cite evidence by stable identifier (Traceability). The
Spanish views use this catalog to show the study behind each identifier: title (Spanish when
a Spanish Translation exists, the original otherwise), study design, year and a link. Built
from the Gold Standard and every Discovery Batch (+ its translations). Read-only.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Dict, Optional

from core.storage import paths
from infrastructure.ai.normalize import normalize_study_type
from infrastructure.renderers.labels_es import STUDY_TYPE_ES


@dataclass
class EvidenceRef:
    label: str
    title: str
    title_es: str = ""
    study_type: str = ""
    year: Optional[int] = None
    doi: Optional[str] = None
    pmid: Optional[str] = None

    @property
    def url(self) -> str:
        if self.doi:
            return f"https://doi.org/{self.doi}"
        if self.pmid:
            return f"https://pubmed.ncbi.nlm.nih.gov/{self.pmid}/"
        return ""


class EvidenceCatalog:
    def __init__(self) -> None:
        from infrastructure.repositories.text_translations import TextTranslations

        self._tr = TextTranslations()
        self._by_key: Dict[str, EvidenceRef] = {}
        self._load_gold()
        self._load_discovery()

    def _add(self, ref: EvidenceRef) -> None:
        for key in (ref.doi, ref.pmid, ref.label):
            if key:
                self._by_key.setdefault(str(key).lower(), ref)

    def _load_gold(self) -> None:
        f = paths.root() / "benchmark" / "gold_standard" / "dataset.json"
        if not f.is_file():
            return
        for e in json.loads(f.read_text(encoding="utf-8")).get("entries", []):
            self._add(EvidenceRef(label=e.get("doi") or e.get("pmid") or e.get("gold_id"),
                                  title=e.get("title", ""),
                                  title_es=self._tr.items.get(e.get("title", ""), "").strip(),
                                  study_type=normalize_study_type(e.get("study_type")) or "",
                                  year=e.get("year"), doi=e.get("doi"), pmid=e.get("pmid")))

    def _load_discovery(self) -> None:
        root = paths.root() / "sources" / "discovery"
        if not root.is_dir():
            return
        for batch_file in sorted(root.glob("*/discovery.json")):
            tr_file = batch_file.parent / "translations.es.json"
            tr = json.loads(tr_file.read_text(encoding="utf-8")).get("items", {}) if tr_file.is_file() else {}
            reviews = paths.runs_dir() / "manual" / "reviews"
            for p in json.loads(batch_file.read_text(encoding="utf-8")).get("papers", []):
                # The reviewer's study design beats the source's indexing (e.g. a network
                # meta-analysis indexed only as "Systematic Review").
                rf = reviews / f"{p.get('paper_id')}.json"
                reviewed = json.loads(rf.read_text(encoding="utf-8")).get("study_type") if rf.is_file() else None
                self._add(EvidenceRef(
                    label=p.get("doi") or p.get("pmid") or p.get("paper_id"), title=p.get("title", ""),
                    title_es=((tr.get(p.get("paper_id")) or {}).get("title_es") or "").strip(),
                    study_type=normalize_study_type(reviewed) or p.get("study_type") or "", year=p.get("year"),
                    doi=p.get("doi"), pmid=p.get("pmid")))

    def es(self, text: str) -> str:
        """Spanish Translation of a canonical text, or the text itself."""
        return self._tr.es(text)

    def get(self, label: str) -> Optional[EvidenceRef]:
        return self._by_key.get(str(label).lower())

    def format_es(self, label: str, wikilink: bool = False) -> str:
        """Markdown for a Spanish view: title, design, year and link (falls back to the id).

        ``wikilink`` (Obsidian views only) links the title to the study's own note.
        """
        ref = self.get(label)
        if ref is None:
            return f"`{label}`"
        if wikilink:
            title = (ref.title_es or ref.title).replace("|", "-").replace("[", "(").replace("]", ")")
            note = str(label).replace("/", "_").replace(":", "_")
            meta = ", ".join(x for x in (STUDY_TYPE_ES.get(ref.study_type, ref.study_type), str(ref.year or "")) if x)
            return f"[[Estudios/{note}|{title}]]" + (f" ({meta})" if meta else "")
        meta = ", ".join(x for x in (STUDY_TYPE_ES.get(ref.study_type, ref.study_type), str(ref.year or "")) if x)
        link = f" · [{label}]({ref.url})" if ref.url else f" · `{label}`"
        return f"*{ref.title_es or ref.title}*" + (f" ({meta})" if meta else "") + link
