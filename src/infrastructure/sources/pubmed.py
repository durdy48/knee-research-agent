"""PubMedSearcher — Candidate Papers from PubMed (NCBI E-utilities, free, no key).

Implements the ``LiteratureSearcher`` port. ``esearch`` finds PMIDs added to PubMed within
the search window (Entrez date); ``efetch`` returns their real metadata and abstract. The
adapter only *collects*: it never reviews, scores or summarises (Literature Collector role).
"""
from __future__ import annotations

import json
import time
import xml.etree.ElementTree as ET
from datetime import date
from typing import List, Optional

from core.models import Paper, PaperStatus, StudyType
from core.ports.services import LiteratureSearcher

from .http import Fetcher, http_get

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

# Appended to a Topic Query when it asks for high-evidence publication types only.
# Brand-new records are often not yet indexed with publication types, so the title words
# are matched too.
HIGH_EVIDENCE_FILTER = (
    "(meta-analysis[pt] OR systematic review[pt] OR randomized controlled trial[pt] "
    "OR practice guideline[pt] OR guideline[pt] OR meta-analy*[ti] OR systematic review[ti] "
    "OR randomized[ti] OR randomised[ti] OR guideline*[ti])"
)

# Always applied: drop animal-only studies (standard PubMed hedge).
HUMANS_FILTER = "NOT (animals[mh] NOT humans[mh])"

# PubMed publication type -> StudyType, in priority order (first match wins).
_PT_TO_STUDY_TYPE = [
    ("Meta-Analysis", StudyType.meta_analysis),
    ("Systematic Review", StudyType.systematic_review),
    ("Randomized Controlled Trial", StudyType.rct),
    ("Practice Guideline", StudyType.guideline),
    ("Guideline", StudyType.guideline),
    ("Consensus Development Conference", StudyType.guideline),
]


# Fallback for records not yet indexed: the study design as stated in the real title.
_TITLE_TO_STUDY_TYPE = [
    ("meta-analy", StudyType.meta_analysis),
    ("systematic review", StudyType.systematic_review),
    ("randomized", StudyType.rct),
    ("randomised", StudyType.rct),
    ("guideline", StudyType.guideline),
]


def study_type_from_publication_types(pub_types: List[str], title: str = "") -> str:
    for pt, st in _PT_TO_STUDY_TYPE:
        if pt in pub_types:
            return st.value
    low = title.lower()
    for word, st in _TITLE_TO_STUDY_TYPE:
        if word in low:
            return st.value
    return StudyType.other.value


def _text(el: Optional[ET.Element]) -> str:
    return " ".join("".join(el.itertext()).split()) if el is not None else ""


def parse_efetch(xml_text: str, topic: str) -> List[Paper]:
    """Parse an efetch XML payload into Candidate Papers (real fields only)."""
    papers: List[Paper] = []
    root = ET.fromstring(xml_text)
    for art in root.findall("PubmedArticle"):
        mc = art.find("MedlineCitation")
        if mc is None:
            continue
        pmid = _text(mc.find("PMID"))
        a = mc.find("Article")
        if not pmid or a is None:
            continue
        parts = []
        for at in a.findall("Abstract/AbstractText"):
            label = at.get("Label")
            body = _text(at)
            parts.append(f"{label}: {body}" if label else body)
        year_txt = _text(a.find("Journal/JournalIssue/PubDate/Year")) or \
            _text(a.find("Journal/JournalIssue/PubDate/MedlineDate"))[:4]
        authors = []
        for au in a.findall("AuthorList/Author"):
            name = " ".join(x for x in (_text(au.find("LastName")), _text(au.find("Initials"))) if x)
            authors.append(name or _text(au.find("CollectiveName")))
        pub_types = [_text(pt) for pt in a.findall("PublicationTypeList/PublicationType")]
        doi = None
        for aid in art.findall("PubmedData/ArticleIdList/ArticleId"):
            if aid.get("IdType") == "doi":
                doi = _text(aid)
        title = _text(a.find("ArticleTitle"))
        papers.append(Paper(
            paper_id=f"PMID-{pmid}",
            title=title,
            pmid=pmid,
            doi=doi,
            year=int(year_txt) if year_txt.isdigit() else None,
            abstract="\n".join(p for p in parts if p) or None,
            journal=_text(a.find("Journal/Title")) or None,
            authors=[x for x in authors if x],
            publication_types=pub_types,
            study_type=study_type_from_publication_types(pub_types, title),
            status=PaperStatus.discovered,
            topics=[topic],
            discovered_at=date.today().isoformat(),
        ))
    return papers


class PubMedSearcher(LiteratureSearcher):
    def __init__(self, *, days: int = 30, max_results: int = 15, high_evidence_only: bool = True,
                 fetch: Optional[Fetcher] = None, pause_s: float = 0.4) -> None:
        self.days = days
        self.max_results = max_results
        self.high_evidence_only = high_evidence_only
        self.fetch = fetch or http_get
        self.pause_s = pause_s  # NCBI allows ~3 requests/s without an API key

    def build_term(self, query: str, high_evidence_only: Optional[bool] = None) -> str:
        hi = self.high_evidence_only if high_evidence_only is None else high_evidence_only
        term = f"({query}) AND {HIGH_EVIDENCE_FILTER}" if hi else f"({query})"
        return f"{term} {HUMANS_FILTER}"

    def search(self, topic_id: str, query: str = "", *, high_evidence_only: Optional[bool] = None) -> List[Paper]:
        if not query:
            return []
        found = json.loads(self.fetch(f"{EUTILS}/esearch.fcgi", {
            "db": "pubmed", "term": self.build_term(query, high_evidence_only),
            "reldate": str(self.days), "datetype": "edat", "retmax": str(self.max_results),
            "sort": "pub_date", "retmode": "json", "tool": "kra",
        }))
        ids = found.get("esearchresult", {}).get("idlist", [])
        if not ids:
            return []
        time.sleep(self.pause_s)
        xml_text = self.fetch(f"{EUTILS}/efetch.fcgi", {
            "db": "pubmed", "id": ",".join(ids), "retmode": "xml", "tool": "kra",
        })
        time.sleep(self.pause_s)
        return parse_efetch(xml_text, topic_id)
