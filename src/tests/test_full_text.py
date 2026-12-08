#!/usr/bin/env python3
"""Full-text confirmation tests — JATS flattening, PMC lookup, packages, flags, study note.

Offline (fake source) in a temporary KRA_ROOT. Run: python3 src/tests/test_full_text.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

JATS = """<pmc-articleset><article><front><article-meta>
<title-group><article-title>PRP <italic>vs</italic> HA</article-title></title-group>
<permissions><license xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="https://creativecommons.org/licenses/by/4.0/"/></permissions>
<abstract><p>Short abstract.</p></abstract></article-meta></front>
<body><sec><title>Results</title><p>WOMAC improved by 12.3 points (95% CI 8.1 to 16.5).</p>
<table-wrap><label>Table 2</label><caption><p>Outcomes</p></caption><table><tr><th>Group</th><th>VAS</th></tr>
<tr><td>PRP</td><td>3.1</td></tr></table></table-wrap>
<sec><title>Safety</title><p>No serious adverse events.</p></sec></sec></body></article></pmc-articleset>"""

NO_BODY = "<pmc-articleset><article><front><article-meta><title-group><article-title>T</article-title></title-group></article-meta></front></article></pmc-articleset>"


class FakePmc:
    def pmcid_for(self, pmid):
        return {"1": "PMC111", "2": "PMC222"}.get(pmid)

    def full_text(self, pmcid):
        from infrastructure.sources.pmc import jats_to_text, license_of
        xml = JATS if pmcid == "PMC111" else NO_BODY
        return jats_to_text(xml), license_of(xml)


def main() -> int:
    from infrastructure.sources.pmc import jats_to_text, license_of

    text = jats_to_text(JATS)
    for s in ["# PRP vs HA", "## Abstract", "## Results", "WOMAC improved by 12.3 points (95% CI 8.1 to 16.5).",
              "[Table 2] Outcomes", "PRP | 3.1", "### Safety"]:
        assert s in text, f"missing: {s}"
    assert jats_to_text(NO_BODY) is None  # publisher does not allow the full text
    assert license_of(JATS) == "https://creativecommons.org/licenses/by/4.0/"

    prev = os.environ.get("KRA_ROOT")
    with tempfile.TemporaryDirectory() as d:
        os.environ["KRA_ROOT"] = d
        # Never write into a real Obsidian vault configured in the shell (KRA_OBSIDIAN_DIR).
        os.environ.pop("KRA_OBSIDIAN_DIR", None)
        root = Path(d)
        from application.use_cases import full_text as ft
        from application.use_cases.literature_discovery import save_batch
        from core.models import DiscoveryBatch, Paper

        papers = [Paper(paper_id=f"PMID-{i}", title=f"P{i}", pmid=str(i), topics=["PRP"]) for i in (1, 2, 3, 4)]
        save_batch(DiscoveryBatch(batch_id="DISC-2026-12", month="2026-12", papers=papers))
        rdir = root / "runs" / "manual" / "reviews"
        rdir.mkdir(parents=True)
        claim = {"text": "c", "supporting_data": "s", "needs_full_text_confirmation": True}
        for i, extra in ((1, {}), (2, {}), (3, {"areas": []}), (4, {"full_text_checked": {"date": "x", "source": "PMC4"}})):
            (rdir / f"PMID-{i}.json").write_text(json.dumps({"claims": [claim], **extra}))

        status = ft.fetch_and_package(source=FakePmc(), today="2026-12-08")
        # 3 is off-topic and 4 already confirmed: nothing to do for them.
        assert status == {"PMID-1": "package", "PMID-2": "no-full-text"}, status
        cached = (root / "sources" / "fulltext" / "PMC111.txt").read_text()
        assert "12.3 points" in cached
        prompt = (root / "runs" / "manual" / "packages" / "fulltext" / "PMID-1" / "prompt.md").read_text()
        for s in ["sources/fulltext/PMC111.txt", "runs/manual/reviews/PMID-1.json", "Do NOT change",
                  '"full_text_checked": {"date": "2026-12-08", "source": "PMC111"}', "creativecommons"]:
            assert s in prompt, f"missing in prompt: {s}"

        # The engine confirms PMID-1 and flags a changed reading: it is no longer pending.
        (rdir / "PMID-1.json").write_text(json.dumps({"claims": [{**claim, "needs_full_text_confirmation": False}],
                                                      "full_text_checked": {"date": "2026-12-08", "source": "PMC111"},
                                                      "full_text_flag": "Effect only at 48 weeks"}))
        assert ft.fetch_and_package(source=FakePmc()) == {"PMID-2": "no-full-text"}
        assert ft.flagged() == [{"paper_id": "PMID-1", "flag": "Effect only at 48 weeks"}]
    if prev is None:
        os.environ.pop("KRA_ROOT", None)
    else:
        os.environ["KRA_ROOT"] = prev
    print("OK — full-text test passed (JATS + PMC lookup + packages + confirmation + flags)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
