"""Personal monthly tracking — the patient's own measurements over time.

Stored locally in `patient/tracking.jsonl` (one JSON object per month, gitignored like the
Patient Profile). It records what the person measures (weight, thigh circumference, swelling,
notes) so the monthly Personal Insight can show *change* alongside the scientific news.

It never changes a scientific conclusion (Golden Rule 3) and never prescribes (Golden Rule 5):
it only renders the person's own numbers and their month-to-month difference.
"""
from __future__ import annotations

import json
from datetime import date
from typing import Dict, List, Optional

from core.storage import paths

SWELLING_LEVELS = ("ninguna", "leve", "moderada", "alta")


def _file():
    return paths.root() / "patient" / "tracking.jsonl"


def load_tracking() -> List[dict]:
    f = _file()
    if not f.is_file():
        return []
    rows = [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
    return sorted(rows, key=lambda r: r["month"])


def record_tracking(month: str, *, weight_kg: Optional[float] = None,
                    thigh_right_cm: Optional[float] = None, thigh_left_cm: Optional[float] = None,
                    swelling: Optional[str] = None, strength_note: str = "",
                    notes: str = "") -> dict:
    """Upsert the entry for `month` (YYYY-MM). Only the fields given are changed."""
    if swelling is not None and swelling not in SWELLING_LEVELS:
        raise ValueError(f"swelling must be one of {SWELLING_LEVELS}")
    rows: Dict[str, dict] = {r["month"]: r for r in load_tracking()}
    entry = rows.get(month, {"month": month})
    updates = {
        "weight_kg": weight_kg, "thigh_right_cm": thigh_right_cm,
        "thigh_left_cm": thigh_left_cm, "swelling": swelling,
        "strength_note": strength_note or None, "notes": notes or None,
    }
    entry.update({k: v for k, v in updates.items() if v is not None})
    entry["recorded_on"] = date.today().isoformat()
    rows[month] = entry

    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("".join(json.dumps(rows[m], ensure_ascii=False) + "\n" for m in sorted(rows)),
                 encoding="utf-8")
    return entry


def _delta(cur, prev, key) -> str:
    if cur is None or prev is None or prev.get(key) is None or cur.get(key) is None:
        return ""
    d = round(float(cur[key]) - float(prev[key]), 1)
    sign = "+" if d > 0 else ""
    return f" ({sign}{d} vs mes anterior)"


def render_tracking_section(month: str) -> List[str]:
    """Markdown lines for the '## Seguimiento personal' section, or [] if no entry for month."""
    rows = load_tracking()
    cur = next((r for r in rows if r["month"] == month), None)
    if cur is None:
        return []
    prev_rows = [r for r in rows if r["month"] < month]
    prev = prev_rows[-1] if prev_rows else None

    lines = ["## Seguimiento personal", ""]
    if cur.get("weight_kg") is not None:
        lines.append(f"- Peso: {cur['weight_kg']} kg{_delta(cur, prev, 'weight_kg')}")
    if cur.get("thigh_right_cm") is not None or cur.get("thigh_left_cm") is not None:
        r = cur.get("thigh_right_cm")
        l = cur.get("thigh_left_cm")
        lines.append(f"- Contorno de muslo (10 cm sobre la rótula): derecho {r if r is not None else '—'} cm"
                     f"{_delta(cur, prev, 'thigh_right_cm')}, izquierdo {l if l is not None else '—'} cm"
                     f"{_delta(cur, prev, 'thigh_left_cm')}")
        if r is not None and l is not None:
            lines.append(f"- Diferencia derecha–izquierda: {round(l - r, 1)} cm")
    if cur.get("swelling"):
        lines.append(f"- Hinchazón de rodilla: {cur['swelling']}")
    if cur.get("strength_note"):
        lines.append(f"- Fuerza: {cur['strength_note']}")
    if cur.get("notes"):
        lines.append(f"- Notas: {cur['notes']}")
    lines += ["", "_Datos introducidos por ti; KRA solo los muestra y compara, no los interpreta._", ""]
    return lines
