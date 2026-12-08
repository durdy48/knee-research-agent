"""Spanish digest of a Discovery Batch (patient-facing view, rendered from the object).

Structural labels (status, phase, study type, countries, topic names) are translated here
deterministically. Free text (titles, registry summaries) comes from the Spanish
Translations file; when a translation is missing the English original is shown and flagged.
The original title is always kept next to a translation for Traceability.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from core.models import ClinicalTrial, DiscoveryBatch, Paper, classify_evidence

AREA_ES = {
    "PRP": "PRP (plasma rico en plaquetas)",
    "Mesenchymal Stem Cells": "Células madre mesenquimales",
    "Cartilage Regeneration": "Regeneración del cartílago",
    "Meniscus Repair / Scaffold": "Menisco: reparación y scaffolds",
    "Exercise & Rehabilitation": "Ejercicio y rehabilitación",
    "Early Knee Osteoarthritis": "Artrosis de rodilla temprana",
    "Clinical Guidelines & Systematic Reviews": "Guías clínicas y revisiones sistemáticas",
}

STATUS_ES = {
    "RECRUITING": "Reclutando",
    "NOT_YET_RECRUITING": "Aún no recluta (empezará pronto)",
    "ENROLLING_BY_INVITATION": "Solo por invitación",
    "ACTIVE_NOT_RECRUITING": "Activo, ya no recluta",
}

PHASE_ES = {
    "EARLY_PHASE1": "Fase 1 temprana", "PHASE1": "Fase 1", "PHASE2": "Fase 2",
    "PHASE3": "Fase 3", "PHASE4": "Fase 4", "NA": "Sin fase (procedimiento, dispositivo o ejercicio)",
}

TYPE_ES = {"INTERVENTIONAL": "Intervencional", "OBSERVATIONAL": "Observacional",
           "EXPANDED_ACCESS": "Acceso expandido"}

STUDY_TYPE_ES = {
    "Meta-analysis": "Metaanálisis", "Systematic Review": "Revisión sistemática",
    "Randomized Controlled Trial": "Ensayo controlado aleatorizado",
    "Cohort Study": "Estudio de cohortes", "Case-Control Study": "Estudio de casos y controles",
    "Case Series": "Serie de casos", "Clinical Guideline": "Guía clínica",
    "Expert Opinion": "Opinión de expertos", "Other": "Otro tipo de estudio",
}

INTERVENTION_TYPE_ES = {
    "(DRUG)": "(fármaco)", "(BIOLOGICAL)": "(biológico)", "(DEVICE)": "(dispositivo)",
    "(PROCEDURE)": "(procedimiento)", "(BEHAVIORAL)": "(conductual)", "(OTHER)": "(otro)",
    "(DIETARY_SUPPLEMENT)": "(suplemento)", "(COMBINATION_PRODUCT)": "(producto combinado)",
    "(RADIATION)": "(radiación)", "(DIAGNOSTIC_TEST)": "(prueba diagnóstica)", "(GENETIC)": "(genético)",
}

COUNTRY_ES = {
    "United States": "Estados Unidos", "Spain": "España", "France": "Francia", "Germany": "Alemania",
    "Italy": "Italia", "United Kingdom": "Reino Unido", "Netherlands": "Países Bajos",
    "Belgium": "Bélgica", "Switzerland": "Suiza", "Sweden": "Suecia", "Norway": "Noruega",
    "Denmark": "Dinamarca", "Finland": "Finlandia", "Poland": "Polonia", "Greece": "Grecia",
    "Turkey": "Turquía", "Türkiye": "Turquía", "Egypt": "Egipto", "Japan": "Japón",
    "Korea, Republic of": "Corea del Sur", "Pakistan": "Pakistán", "Iran, Islamic Republic of": "Irán",
    "Brazil": "Brasil", "Canada": "Canadá", "Mexico": "México", "Saudi Arabia": "Arabia Saudí",
    "Thailand": "Tailandia", "Ireland": "Irlanda", "Austria": "Austria", "Czechia": "Chequia",
    "Hungary": "Hungría", "Russian Federation": "Rusia", "Tunisia": "Túnez", "Morocco": "Marruecos",
    "South Africa": "Sudáfrica", "New Zealand": "Nueva Zelanda", "Singapore": "Singapur",
    "Hong Kong": "Hong Kong", "Lebanon": "Líbano", "Jordan": "Jordania", "Iraq": "Irak",
    "Syrian Arab Republic": "Siria", "Malaysia": "Malasia", "Indonesia": "Indonesia",
    "Philippines": "Filipinas", "Viet Nam": "Vietnam", "Taiwan": "Taiwán", "Israel": "Israel",
    "Portugal": "Portugal", "Australia": "Australia", "China": "China", "India": "India",
    "Argentina": "Argentina", "Chile": "Chile", "Colombia": "Colombia",
}


def _area(a: str) -> str:
    return AREA_ES.get(a, a)


def _es(translations: Dict[str, dict], key: str, field: str) -> str:
    return ((translations.get(key) or {}).get(f"{field}_es") or "").strip()


def _is_new(t: ClinicalTrial, start: str) -> bool:
    return bool(t.first_posted and start and t.first_posted >= start)


def _countries(cs: List[str], limit: int = 6) -> str:
    if not cs:
        return "sin centros publicados aún"
    names = [COUNTRY_ES.get(c, c) for c in cs]
    return ", ".join(names[:limit]) + (f" (+{len(names) - limit} más)" if len(names) > limit else "")


def _interventions(xs: List[str]) -> str:
    out = []
    for x in xs:
        for en, es in INTERVENTION_TYPE_ES.items():
            x = x.replace(en, es)
        out.append(x)
    return "; ".join(out) or "—"


def _paper_rank(p: Paper) -> tuple:
    order = {"★★★★★": 0, "★★★★": 1, "Consensus": 2, "★★★": 3, "★★": 4, "★": 5}
    return (order.get(str(classify_evidence(p.study_type)), 9), -(p.year or 0), p.title)


def _render_trial(t: ClinicalTrial, tr: Dict[str, dict], start: str, home_area: str) -> List[str]:
    title_es = _es(tr, t.nct_id, "title")
    new = " 🆕" if _is_new(t, start) else ""
    lines = [f"#### {title_es or t.title}{new}"]
    if title_es:
        lines.append(f"_Título original: {t.title}_")
    else:
        lines.append("_(título original en inglés, pendiente de traducir)_")
    lines.append("")
    phase = ", ".join(PHASE_ES.get(p, p) for p in t.phases) or "—"
    lines.append(f"- **Estado:** {STATUS_ES.get(t.status, t.status)} · **Fase:** {phase} · "
                 f"**Tipo:** {TYPE_ES.get(t.study_type, t.study_type or '—')}")
    lines.append(f"- **Intervención:** {_interventions(t.interventions)}")
    lines.append(f"- **Países:** {_countries(t.countries)}")
    enroll = f"{t.enrollment}" if t.enrollment else "—"
    lines.append(f"- **Participantes previstos:** {enroll} · **Inicio:** {t.start_date or '—'} · "
                 f"**Resultado principal estimado:** {t.primary_completion_date or '—'}")
    lines.append(f"- **Promotor:** {t.sponsor or '—'} · **Publicado en el registro:** {t.first_posted or '—'}")
    others = [_area(a) for a in t.topics if a != home_area]
    if others:
        lines.append(f"- **También relevante para:** {', '.join(others)}")
    lines.append(f"- **Ficha oficial:** [{t.nct_id}]({t.url})")
    summary_es = _es(tr, t.nct_id, "summary")
    if summary_es or t.brief_summary:
        label = "Descripción del registro" if summary_es else "Descripción del registro (original en inglés, pendiente de traducir)"
        lines.append("")
        lines.append(f"> [!abstract]- {label}")
        lines.append(f"> {summary_es or t.brief_summary}")
    lines.append("")
    return lines


def _render_paper(p: Paper, tr: Dict[str, dict]) -> List[str]:
    title_es = _es(tr, p.paper_id, "title")
    stars = classify_evidence(p.study_type)
    kind = STUDY_TYPE_ES.get(p.study_type or "", p.study_type or "—")
    ev = {"Unclassified": "", "Consensus": " (consenso)", "Exploratory": " (exploratorio)"}.get(
        str(stars), f" {stars}")
    head = f"- **{title_es or p.title}**"
    lines = [head]
    lines.append(f"  _Título original: {p.title}_" if title_es else "  _(título original en inglés, pendiente de traducir)_")
    meta = [f"{kind}{ev}"]
    if p.journal:
        meta.append(f"{p.journal}" + (f" ({p.year})" if p.year else ""))
    meta.append(f"[PMID {p.pmid}](https://pubmed.ncbi.nlm.nih.gov/{p.pmid}/)")
    if p.doi:
        meta.append(f"[DOI](https://doi.org/{p.doi})")
    lines.append("  " + " · ".join(meta))
    return lines


def render_discovery_es(batch: DiscoveryBatch, translations: Optional[Dict[str, dict]] = None) -> str:
    tr = translations or {}
    start = batch.window_start
    n_new = sum(1 for t in batch.trials if _is_new(t, start))
    filled = sum(1 for v in tr.values() for k in ("title_es", "summary_es") if (v.get(k) or "").strip())
    slots = sum(1 for v in tr.values() for k in ("title_es", "summary_es") if k in v)

    L: List[str] = [
        f"# Novedades de la investigación — {batch.month}",
        "",
        "> **Esto son candidatos, no conocimiento.** Son publicaciones y ensayos recién "
        "aparecidos en las fuentes. Ninguno cambia tus temas hasta que se revisa, pasa los "
        "Quality Gates y se consolida. KRA no diagnostica ni prescribe: cualquier decisión, "
        "con tu especialista.",
        "",
        f"_Ventana: {batch.window_start} → {batch.window_end} · Fuentes: "
        f"{', '.join(batch.sources)} · Generado: {batch.generated}_",
        "",
        "## Resumen",
        "",
        f"- **{len(batch.trials)} ensayos clínicos** reclutando o a punto de reclutar, en todo el "
        f"mundo ({n_new} registrados en esta ventana, marcados 🆕).",
        f"- **{len(batch.papers)} publicaciones nuevas** candidatas a revisión"
        + (f" ({len(batch.already_known)} ya conocidas por KRA, omitidas)." if batch.already_known else "."),
    ]
    if slots:
        L.append(f"- Traducción al español: {filled} de {slots} textos.")
    L += ["", "| Tema | Publicaciones | Ensayos |", "|---|---:|---:|"]
    for area in batch.queries:
        np_ = sum(1 for p in batch.papers if p.topics and p.topics[0] == area)
        nt = sum(1 for t in batch.trials if t.topics and t.topics[0] == area)
        L.append(f"| {_area(area)} | {np_} | {nt} |")
    L.append("")

    # Clinical Trials, grouped by the first area that found them.
    L += ["## Ensayos clínicos que reclutan", "",
          "_Sin filtro de país. La participación la decide el equipo investigador según sus "
          "criterios de inclusión; si alguno te interesa, coméntalo con tu especialista._", ""]
    if not batch.trials:
        L += ["_No se encontraron ensayos en esta ventana._", ""]
    for area in batch.queries:
        ts = [t for t in batch.trials if t.topics and t.topics[0] == area]
        if not ts:
            continue
        ts.sort(key=lambda t: (_is_new(t, start), t.first_posted), reverse=True)
        L += [f"### {_area(area)}", ""]
        for t in ts:
            L += _render_trial(t, tr, start, area)

    # Candidate Papers, grouped by area, strongest evidence design first.
    L += ["## Publicaciones nuevas", "",
          "_Ordenadas por diseño del estudio (metaanálisis y revisiones primero). Las estrellas "
          "indican el tipo de estudio, no si el resultado es favorable._", ""]
    if not batch.papers:
        L += ["_No hay publicaciones nuevas en esta ventana._", ""]
    for area in batch.queries:
        ps = sorted((p for p in batch.papers if p.topics and p.topics[0] == area), key=_paper_rank)
        if not ps:
            continue
        L += [f"### {_area(area)}", ""]
        for p in ps:
            L += _render_paper(p, tr)
        L.append("")

    L += ["## Qué hacer con esto", "",
          "- Las publicaciones son **candidatas**: el siguiente paso es revisarlas (Paper Review) "
          "para que, si pasan los Quality Gates, actualicen tus temas.",
          "- Los ensayos muestran **qué se está investigando ahora**; no son evidencia hasta que "
          "publiquen resultados.",
          "- Posibles preguntas para tu especialista: *¿alguno de estos ensayos encaja con mi "
          "caso?* · *¿hay algún centro cercano que participe?*",
          ""]
    if batch.errors:
        L += ["## Incidencias de las fuentes", ""] + [f"- {e}" for e in batch.errors] + [""]
    L += ["---", "",
          "> KRA mejora tu comprensión de la evidencia; no diagnostica, no prescribe y no sustituye "
          "el criterio de un profesional sanitario.", ""]
    return "\n".join(L)
