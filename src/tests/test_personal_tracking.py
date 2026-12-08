#!/usr/bin/env python3
"""Personal tracking tests — monthly measurements are stored, upserted, compared and rendered.

Runs against a temporary KRA_ROOT so the person's real patient/tracking.jsonl is never touched.
Run: python3 src/tests/test_personal_tracking.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["KRA_ROOT"] = tmp
        # Never write into a real Obsidian vault configured in the shell (KRA_OBSIDIAN_DIR).
        os.environ.pop("KRA_OBSIDIAN_DIR", None)
        (Path(tmp) / "patient").mkdir()

        from application.use_cases import personal_tracking as pt

        # Empty: nothing rendered.
        assert pt.render_tracking_section("2026-10") == []

        pt.record_tracking("2026-10", weight_kg=85, thigh_right_cm=50.0, thigh_left_cm=52.0,
                           swelling="moderada")
        # Upsert: a later update to the same month only changes the given fields.
        pt.record_tracking("2026-11", weight_kg=83)
        pt.record_tracking("2026-11", thigh_right_cm=49.0, thigh_left_cm=52.5)
        rows = pt.load_tracking()
        assert [r["month"] for r in rows] == ["2026-10", "2026-11"]
        nov = rows[1]
        assert nov["weight_kg"] == 83 and nov["thigh_right_cm"] == 49.0
        assert "swelling" not in nov  # not overwritten or invented

        # Comparison against the previous month and asymmetry.
        text = "\n".join(pt.render_tracking_section("2026-11"))
        assert "Peso: 83 kg (-2.0 vs mes anterior)" in text
        assert "derecho 49.0 cm (-1.0 vs mes anterior)" in text
        assert "Diferencia derecha–izquierda: 3.5 cm" in text

        # Invalid swelling level is rejected.
        try:
            pt.record_tracking("2026-11", swelling="enorme")
            raise AssertionError("invalid swelling accepted")
        except ValueError:
            pass

        # Integration: the Personal Insight report includes the tracking section.
        from application.use_cases.personal_insights import _render_es
        from core.insight import PersonalInsightReport
        md = _render_es(PersonalInsightReport(month="2026-11", state="green",
                                              state_message="🟢 ok"))
        assert "## Seguimiento personal" in md
        assert "## Acciones sugeridas" in md

    print("OK — personal tracking test passed (store, upsert, comparison, report section)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
