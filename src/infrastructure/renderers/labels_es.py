"""Spanish labels for the patient-facing views (deterministic, no free-text translation).

Domain values stay in English in the canonical knowledge; these maps only change how they
are *shown* in Spanish views. Unknown values fall through unchanged.
"""
from __future__ import annotations

STUDY_TYPE_ES = {
    "Meta-analysis": "Metaanálisis", "Systematic Review": "Revisión sistemática",
    "Randomized Controlled Trial": "Ensayo controlado aleatorizado",
    "Cohort Study": "Estudio de cohortes", "Case-Control Study": "Estudio de casos y controles",
    "Case Series": "Serie de casos", "Clinical Guideline": "Guía clínica",
    "Expert Opinion": "Opinión de expertos", "Other": "Otro tipo de estudio",
}

IMPACT_ES = {
    "New": "Nuevo", "Reinforcement": "Refuerzo", "Contradiction": "Contradicción",
    "Irrelevant": "Sin efecto", "Recalibration": "Recalibración",
}

# What a Knowledge Delta of each impact means, in plain Spanish.
IMPACT_MEANING_ES = {
    "New": "se establece una primera conclusión consolidada",
    "Reinforcement": "la nueva evidencia refuerza lo que ya se sabía",
    "Contradiction": "la nueva evidencia cuestiona lo que se sabía; baja la confianza",
    "Irrelevant": "sin efecto sobre el conocimiento",
    "Recalibration": "se recalcula la confianza con el modelo de calidad v0.2 (sin evidencia nueva)",
}

RESOLUTION_ES = {
    "open": "abierta", "emerging": "emergente (crece la evidencia en contra)",
    "contested": "disputada", "resolving": "resolviéndose", "resolved": "resuelta",
}


def num(value) -> str:
    """A confidence/score for a Spanish view: two decimals, decimal comma ("0,64")."""
    if value is None or value == "":
        return "—"
    return f"{float(value):.2f}".replace(".", ",")


def es(table: dict, value) -> str:
    return table.get(str(value), str(value))
