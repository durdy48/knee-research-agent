"""Confirm abstract-only reviews against the open full text (PubMed Central).

Reviews of Candidate Papers come from abstracts, so every claim carries
`needs_full_text_confirmation: true`. For papers whose full text is open in PubMed Central,
`kra fulltext` downloads it to a local cache (`sources/fulltext/`, gitignored: licences vary)
and emits a confirmation package per review. The engine then checks each claim against the
full text, fixes `supporting_data` with the exact figures, sets the flag to false for
confirmed claims and records `full_text_checked`. If the full text changes the review's
stance, the engine must NOT edit the stance: it writes `full_text_flag` and the paper is
listed for the person to look at again (Aprobaciones).
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

from core.storage import paths

PROMPT = """# Full-text confirmation: {paper_id}

You confirm an existing abstract-only review against the article's open full text.
Fidelity over everything: never invent; quote numbers exactly as the full text gives them.

- Full text: `{text_path}` ({pmcid}{lic})
- Review to update in place: `{review_path}`

For each claim in the review:
1. Find where the full text supports it. If it does, set `needs_full_text_confirmation`
   to false and make `supporting_data` cite the exact result (numbers, CI, p, n, follow-up).
2. If the full text does not support it, correct the claim text faithfully or remove it; say
   why in `ai_review_notes`.
Also update `main_limitations` with limitations the full text states (use the words "pilot",
"feasibility", "below the minimal clinically important difference (MCID)", "no placebo",
"not blinded" when they apply) and `evidence_level` if the design differs from the abstract.

Do NOT change `reinforces_existing`, `contradicts_existing`, `areas` or `by_area`. If the full
text changes what the paper means for a topic, add `"full_text_flag": "<one-sentence reason>"`
— the person will be asked to look at it again.

Finally add `"full_text_checked": {{"date": "{today}", "source": "{pmcid}"}}` and keep the
file valid JSON.
"""


def cache_dir() -> Path:
    return paths.root() / "sources" / "fulltext"


def _discovered_reviews() -> Dict[str, dict]:
    """paper_id -> {'paper': Paper, 'review_path': Path, 'data': dict} for reviewed discoveries."""
    from application.use_cases.discovery_review import all_batches

    out: Dict[str, dict] = {}
    rdir = paths.runs_dir() / "manual" / "reviews"
    for batch in all_batches():
        for p in batch.papers:
            f = rdir / f"{p.paper_id}.json"
            if f.is_file() and p.pmid and p.paper_id not in out:
                out[p.paper_id] = {"paper": p, "review_path": f, "data": json.loads(f.read_text(encoding="utf-8"))}
    return out


def needs_confirmation(data: dict) -> bool:
    on_topic = data.get("areas") is None or bool(data.get("areas"))
    return on_topic and not data.get("full_text_checked") and any(
        c.get("needs_full_text_confirmation", True) for c in data.get("claims", []))


def fetch_and_package(source=None, today: Optional[str] = None,
                      only: Optional[List[str]] = None) -> Dict[str, str]:
    """Download open full texts for reviews that need confirmation and emit packages.

    Returns {paper_id: status} with status 'package', 'no-pmc', 'no-full-text' or 'error: …'.
    """
    if source is None:
        from infrastructure.sources.pmc import PmcFullTextSource
        source = PmcFullTextSource()
    today = today or date.today().isoformat()
    cache = cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    index_f = cache / "index.json"
    index = json.loads(index_f.read_text(encoding="utf-8")) if index_f.is_file() else {}
    pkg_root = paths.runs_dir() / "manual" / "packages" / "fulltext"
    status: Dict[str, str] = {}
    for pid, item in _discovered_reviews().items():
        if only and pid not in only:
            continue
        if not needs_confirmation(item["data"]):
            continue
        try:
            pmcid = index.get(pid, {}).get("pmcid") or source.pmcid_for(item["paper"].pmid)
            if not pmcid:
                index[pid] = {"pmcid": None, "checked": today}
                status[pid] = "no-pmc"
                continue
            text_path = cache / f"{pmcid}.txt"
            lic = index.get(pid, {}).get("license", "")
            if not text_path.is_file():
                text, lic = source.full_text(pmcid)
                if not text:
                    index[pid] = {"pmcid": pmcid, "full_text": False, "checked": today}
                    status[pid] = "no-full-text"
                    continue
                text_path.write_text(text, encoding="utf-8")
            index[pid] = {"pmcid": pmcid, "full_text": True, "license": lic, "checked": today}
            folder = pkg_root / pid
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "prompt.md").write_text(PROMPT.format(
                paper_id=pid, text_path=text_path.relative_to(paths.root()), pmcid=pmcid,
                lic=f", licence {lic}" if lic else "", review_path=item["review_path"].relative_to(paths.root()),
                today=today), encoding="utf-8")
            status[pid] = "package"
        except Exception as e:  # one unreachable article must not stop the others
            status[pid] = f"error: {e}"
    index_f.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return status


def flagged() -> List[dict]:
    """Reviews where the full text changed what the paper means (person should re-look)."""
    return [{"paper_id": pid, "flag": it["data"]["full_text_flag"]}
            for pid, it in _discovered_reviews().items() if it["data"].get("full_text_flag")]
