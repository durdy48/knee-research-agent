"""PmcFullTextSource — open full text from PubMed Central (NCBI E-utilities, free, no key).

`elink` maps a PMID to its PMC id; `efetch db=pmc` returns the article as JATS XML. When the
publisher allows it the XML has a <body>; we flatten title, abstract, section titles,
paragraphs and tables into readable text so a reviewer can confirm abstract-only claims.
Nothing is summarised or altered here.
"""
from __future__ import annotations

import json
import time
import xml.etree.ElementTree as ET
from typing import List, Optional, Tuple

from .http import Fetcher, http_get

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def _t(el) -> str:
    return " ".join("".join(el.itertext()).split()) if el is not None else ""


def jats_to_text(xml_text: str) -> Optional[str]:
    """Readable text of a JATS article, or None if it has no body (full text not allowed)."""
    root = ET.fromstring(xml_text)
    art = root.find(".//article") if root.tag != "article" else root
    if art is None or art.find(".//body") is None:
        return None
    out: List[str] = []
    title = art.find(".//article-meta/title-group/article-title")
    if title is not None:
        out += [f"# {_t(title)}", ""]
    abstract = art.find(".//article-meta/abstract")
    if abstract is not None:
        out += ["## Abstract", _t(abstract), ""]

    def walk(sec, depth: int) -> None:
        t = sec.find("title")
        if t is not None and _t(t):
            out.append(f"{'#' * min(6, depth)} {_t(t)}")
        for child in sec:
            if child.tag == "p":
                out.append(_t(child))
            elif child.tag == "sec":
                walk(child, depth + 1)
            elif child.tag in ("table-wrap", "fig"):
                cap = child.find("caption")
                label = _t(child.find("label"))
                out.append(f"[{label or child.tag}] {_t(cap)}")
                for tr in child.iter("tr"):
                    cells = [_t(c) for c in tr if c.tag in ("td", "th")]
                    if any(cells):
                        out.append(" | ".join(cells))
            elif child.tag == "list":
                out.extend(f"- {_t(li)}" for li in child.iter("list-item"))
        out.append("")

    body = art.find(".//body")
    for sec in body:
        if sec.tag == "sec":
            walk(sec, 2)
        elif sec.tag == "p":
            out.append(_t(sec))
    return "\n".join(out).strip() + "\n"


def license_of(xml_text: str) -> str:
    root = ET.fromstring(xml_text)
    lic = root.find(".//permissions/license")
    if lic is None:
        return ""
    href = next((v for k, v in lic.attrib.items() if k.endswith("href")), "")
    if not href:  # some publishers put the URL in a nested ext-link
        href = next((v for el in lic.iter() for k, v in el.attrib.items() if k.endswith("href")), "")
    if not href:
        import re
        m = re.search(r"https?://\S+?(?=[A-Z][a-z]|\s|$)", _t(lic))
        href = m.group(0) if m else ""
    return href or _t(lic)[:120]


class PmcFullTextSource:
    def __init__(self, fetch: Optional[Fetcher] = None, pause_s: float = 0.4) -> None:
        self.fetch = fetch or http_get
        self.pause_s = pause_s

    def pmcid_for(self, pmid: str) -> Optional[str]:
        data = json.loads(self.fetch(f"{EUTILS}/elink.fcgi", {
            "dbfrom": "pubmed", "db": "pmc", "id": pmid, "linkname": "pubmed_pmc",
            "retmode": "json", "tool": "kra"}))
        time.sleep(self.pause_s)
        ids = [l for ls in data.get("linksets", []) for db in ls.get("linksetdbs", []) for l in db.get("links", [])]
        return f"PMC{ids[0]}" if ids else None

    def full_text(self, pmcid: str) -> Tuple[Optional[str], str]:
        """(text or None if not allowed, license URL/text)."""
        xml_text = self.fetch(f"{EUTILS}/efetch.fcgi", {
            "db": "pmc", "id": pmcid.replace("PMC", ""), "retmode": "xml", "tool": "kra"})
        time.sleep(self.pause_s)
        return jats_to_text(xml_text), license_of(xml_text)
