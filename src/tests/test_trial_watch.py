#!/usr/bin/env python3
"""Watched trials tests — add/remove, change detection (status, results posted), Spanish view.

Offline (injected fetch) in a temporary KRA_ROOT. Run: python3 src/tests/test_trial_watch.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    prev = os.environ.get("KRA_ROOT")
    with tempfile.TemporaryDirectory() as d:
        os.environ["KRA_ROOT"] = d
        # Never write into a real Obsidian vault configured in the shell (KRA_OBSIDIAN_DIR).
        os.environ.pop("KRA_OBSIDIAN_DIR", None)
        from application.use_cases import trial_watch as tw
        from core.models import ClinicalTrial
        from infrastructure.sources.clinicaltrials import parse_study

        # The adapter reads results fields from a single-study payload.
        t = parse_study({"hasResults": True, "protocolSection": {
            "identificationModule": {"nctId": "NCT9", "briefTitle": "X"},
            "statusModule": {"overallStatus": "COMPLETED", "resultsFirstPostDateStruct": {"date": "2027-03-01"}}}}, "")
        assert t.has_results and t.results_first_posted == "2027-03-01" and t.topics == []

        registry = {"NCT1": ClinicalTrial(nct_id="NCT1", title="PRP trial", status="RECRUITING",
                                          primary_completion_date="2028-07", enrollment=100)}
        fetch = lambda n: registry.get(n)  # noqa: E731

        assert tw.add(["nct1", "NCT2"], note="interesa") == ["NCT1", "NCT2"]
        assert tw.add(["NCT1"]) == []  # already watched
        assert tw.check(fetch, today="2027-01-01") == {}  # first snapshot: nothing to compare yet
        assert tw.load()["trials"]["NCT1"]["snapshot"]["status"] == "RECRUITING"

        registry["NCT1"] = registry["NCT1"].model_copy(update={"status": "COMPLETED", "has_results": True})
        changes = tw.check(fetch, today="2027-02-01")
        assert changes == {"NCT1": ["status: RECRUITING -> COMPLETED", "has_results: False -> True"]}

        text = "\n".join(tw.render_section(since="2027-02-01"))
        for s in ["## Ensayos que sigues", "**PRP trial**", "📄 **resultados publicados**",
                  "estado Reclutando → **Completado**", "resultados publicados no → **sí**", "_Tu nota: interesa_"]:
            assert s in text, f"missing: {s}"
        note = tw.write_note()
        assert note is not None and note.name == "Ensayos vigilados.md" and "# Ensayos vigilados" in note.read_text()
        assert tw.check(fetch, today="2027-03-01") == {}  # no change since the last check

        assert tw.remove(["NCT2"]) == ["NCT2"] and list(tw.load()["trials"]) == ["NCT1"]
        # Personal: the list lives under patient/ (gitignored in the repo).
        assert tw.watch_file() == Path(d) / "patient" / "watched_trials.json"
    if prev is None:
        os.environ.pop("KRA_ROOT", None)
    else:
        os.environ["KRA_ROOT"] = prev
    print("OK — trial watch test passed (add/remove + changes + results posted + Spanish view)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
